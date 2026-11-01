"""Whitelisted tools of the conversational assistant (F17, blueprint §8.3).

    get_latest(device_id)              most recent reading, verdict, WQI, flags
    get_trend(parameter, hours)        summary stats and slope over a window
    check_compliance(device_id)        per-parameter IS 10500 table and not-assessed list
    get_events(hours)                  recent anomaly and change-point events (F11/F12)
    get_forecast(parameter, horizon)   the newest forecast with its band and model quality (F14)
    get_sensor_health()                per-sensor health score and flags
    search_guidelines(query)           passages with source and clause, or "not covered" (F19)

"The model does not read the database." It can only ask for these functions; the backend checks
every argument (unknown tools, devices, parameters, extra arguments and out-of-range numbers are
refused with an error result) and returns JSON. Numbers are rounded as everywhere else (D-075).
"""

from __future__ import annotations

import json
import logging
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from backend import store
from backend.genai.client import ToolCall, ToolResult, ToolSpec
from backend.genai.prompts import READING_DP, ist_text, prompt_payload, shown
from backend.ml.forecast.models import meta_for_version, model_dir_for, skill_horizon
from backend.ml.forecast.settings import load_forecast_settings
from backend.qc.flags import fault_flagged
from backend.qc.health import daily_flagged_fraction
from backend.qc.thresholds import Thresholds
from backend.results import Area, NoDataError, build_structured_result

HOUR = 3600
SECONDS_PER_DAY = 86_400
FIELDS = ("ph", "tds_ppm", "turb_rel", "temp_c")
SENSOR = {"ph": "ph", "tds_ppm": "tds", "turb_rel": "turbidity", "temp_c": "temperature"}
UNIT = {"ph": "", "tds_ppm": "mg/L", "turb_rel": "% (relative)", "temp_c": "°C"}
MAX_TREND_HOURS = 168  # one week
MAX_EVENT_HOURS = 720  # thirty days
MAX_HORIZON_HOURS = 48
log = logging.getLogger(__name__)


@dataclass
class ToolContext:
    conn: sqlite3.Connection
    device_id: str  # the device of the person's area
    devices: tuple[str, ...]  # the only device_id values the model may use
    area: Area
    source: str
    thresholds: Thresholds
    model_dir: Path | None = None  # forecast models (F14); default by source
    guidance: Any = None  # GuidanceSearch (F19); None when the index has not been built


# --- argument models: anything else is refused ----------------------------------------------


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DeviceArgs(_Args):
    device_id: str


class TrendArgs(_Args):
    parameter: Literal["ph", "tds_ppm", "turb_rel", "temp_c"]
    hours: int = Field(ge=1, le=MAX_TREND_HOURS)


class EventArgs(_Args):
    hours: int = Field(ge=1, le=MAX_EVENT_HOURS)


class ForecastArgs(_Args):
    parameter: Literal["ph", "tds_ppm", "turb_rel", "temp_c"]
    horizon_hours: int = Field(ge=1, le=MAX_HORIZON_HOURS)


class NoArgs(_Args):
    pass


class QueryArgs(_Args):
    query: str = Field(min_length=1, max_length=300)


def _schema(properties: dict[str, Any]) -> dict[str, Any]:
    """Strict tool schema: every property required, nothing else allowed."""
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def tool_specs(devices: tuple[str, ...]) -> list[ToolSpec]:
    device = {"type": "string", "enum": list(devices), "description": "the sensor node"}
    parameter = {
        "type": "string",
        "enum": list(FIELDS),
        "description": "ph, tds_ppm (mg/L), turb_rel (relative turbidity %), temp_c (deg C)",
    }
    return [
        ToolSpec(
            "get_latest",
            "Most recent cleaned reading, IS 10500 verdict, WQI and quality "
            "flags. Use for 'is the water okay right now?'.",
            _schema({"device_id": device}),
        ),
        ToolSpec(
            "get_trend",
            f"Minimum, mean, maximum and slope of one parameter over the last "
            f"1-{MAX_TREND_HOURS} hours (clean readings only).",
            _schema({"parameter": parameter, "hours": {"type": "integer"}}),
        ),
        ToolSpec(
            "check_compliance",
            "Per-parameter IS 10500:2012 table (value, status, limits) "
            "and the parameters that need laboratory testing.",
            _schema({"device_id": device}),
        ),
        ToolSpec(
            "get_events",
            f"Anomaly and change-point events of the last 1-{MAX_EVENT_HOURS} "
            "hours with their likely cause (never a certain diagnosis).",
            _schema({"hours": {"type": "integer"}}),
        ),
        ToolSpec(
            "get_forecast",
            f"Forecast of one parameter 1-{MAX_HORIZON_HOURS} hours ahead.",
            _schema({"parameter": parameter, "horizon_hours": {"type": "integer"}}),
        ),
        ToolSpec(
            "get_sensor_health",
            "Today's health score and quality flags of each sensor, and "
            "when each sensor was last calibrated.",
            _schema({}),
        ),
        ToolSpec(
            "search_guidelines",
            "Passages from water-quality guidelines (with source and clause) about a question. "
            "The documents are in English: write the query in English, whatever language the "
            "question is in.",
            _schema({"query": {"type": "string"}}),
        ),
    ]


TOOL_NAMES = tuple(s.name for s in tool_specs(("x",)))


# --- the tools ---------------------------------------------------------------------------------


def _result(ctx: ToolContext, device_id: str):
    return build_structured_result(ctx.conn, device_id, source=ctx.source, area_id=ctx.area.area_id)


def _not_available(reason: str) -> dict[str, Any]:
    return {"available": False, "reason": reason}


def _latest_ts(ctx: ToolContext) -> int | None:
    return ctx.conn.execute(
        "SELECT MAX(ts) FROM readings_clean WHERE device_id = ?", (ctx.device_id,)
    ).fetchone()[0]


def get_latest(ctx: ToolContext, a: DeviceArgs) -> dict[str, Any]:
    p = prompt_payload(_result(ctx, a.device_id), ctx.area.name)
    rows = {r["parameter"]: r for r in p["compliance"]}
    readings = {"ph": rows["pH"]["value"], "tds_mg_l": rows["TDS"]["value"]}
    if rows["turbidity"]["value"] is not None:
        readings["turbidity_ntu"] = rows["turbidity"]["value"]
    elif "turbidity_relative_percent" in p:
        readings["turbidity_relative_percent"] = p["turbidity_relative_percent"]
    readings["temperature_c"] = p["temperature_c"]
    return {
        "device_id": a.device_id,
        "location": p["location"],
        "reading_time": p["reading_time"],
        "data_source": p["data_source"],
        "verdict": p["verdict"],
        "verdict_meaning": p["verdict_meaning"],
        "readings": readings,
        "sensor_flags": p["sensor_flags"],
        "wqi": p["wqi"],
    }


def check_compliance(ctx: ToolContext, a: DeviceArgs) -> dict[str, Any]:
    result = _result(ctx, a.device_id)
    p = prompt_payload(result, ctx.area.name)
    return {
        "reading_time": p["reading_time"],
        "verdict": p["verdict"],
        "verdict_meaning": p["verdict_meaning"],
        "compliance": p["compliance"],
        "limits_version": result.limits_version,
        "not_assessed": p["not_assessed"],
    }


def get_trend(ctx: ToolContext, a: TrendArgs) -> dict[str, Any]:
    latest = _latest_ts(ctx)
    if latest is None:
        return _not_available("no readings yet")
    rows = ctx.conn.execute(
        f"SELECT ts, {a.parameter}, quality_flag FROM readings_clean "  # field from the whitelist
        "WHERE device_id = ? AND ts > ? AND ts <= ? ORDER BY ts",
        (ctx.device_id, latest - a.hours * HOUR, latest),
    ).fetchall()
    clean = [
        (t, v) for t, v, f in rows if v is not None and not fault_flagged(f, SENSOR[a.parameter])
    ]
    if not clean:
        return _not_available("no clean readings in this period")
    ts = np.array([t for t, _ in clean], dtype=float)
    values = np.array([v for _, v in clean], dtype=float)
    dp = READING_DP[a.parameter]
    slope = float(np.polyfit(ts, values, 1)[0]) * HOUR if len(clean) > 1 else None
    return {
        "parameter": a.parameter,
        "unit": UNIT[a.parameter],
        "from": ist_text(int(ts[0])),
        "to": ist_text(int(ts[-1])),
        "readings": len(clean),
        "first": shown(values[0], dp),
        "last": shown(values[-1], dp),
        "min": shown(values.min(), dp),
        "mean": shown(values.mean(), dp),
        "max": shown(values.max(), dp),
        "slope_per_hour": None if slope is None else shown(slope, dp + 1),
    }


def get_events(ctx: ToolContext, a: EventArgs) -> dict[str, Any]:
    latest = _latest_ts(ctx)
    if latest is None:
        return _not_available("no readings yet")
    events = store.events_between(ctx.conn, ctx.device_id, latest - a.hours * HOUR, latest)
    return {
        "hours": a.hours,
        "events": [
            {
                "from": ist_text(e.ts_start),
                "to": ist_text(e.ts_end),
                "type": e.type.value,
                "parameters": list(e.parameters),
                "severity": e.severity,
                "likely_cause": e.cause_category,
                "confidence": e.cause_confidence.value if e.cause_confidence else None,
                "explanation": e.explanation,
            }
            for e in events
        ],
    }


FORECAST_TARGET = {"ph": "ph", "tds_ppm": "tds", "turb_rel": "turbidity"}  # field -> forecast
FORECAST_UNIT = {"ph": "", "tds": "mg/L", "turbidity": "% (relative)"}


def get_forecast(ctx: ToolContext, a: ForecastArgs) -> dict[str, Any]:
    """F14 (§8.3 "model forecast with error bar and model version")."""
    target = FORECAST_TARGET.get(a.parameter)
    if target is None:
        return _not_available("temperature is not forecast (only pH, TDS and turbidity are)")
    latest = _latest_ts(ctx)
    f = load_forecast_settings(ctx.thresholds)
    sets = (
        store.latest_forecasts(
            ctx.conn, ctx.device_id, made_from=latest - f.fresh_s, made_to=latest + f.step_s
        )
        if latest is not None
        else []
    )
    rows = [fc for fc in sets if fc.parameter.value == target]
    if not rows:
        return _not_available(
            "no recent forecast: forecasts are not available until forecasting (F14) has "
            "several weeks of logged data to learn from"
        )
    made_at = rows[0].made_at
    longest = (rows[-1].target_ts - made_at) // 3600
    if a.horizon_hours > longest:
        return _not_available(f"forecasts go up to {longest} hours ahead")
    row = next(fc for fc in rows if fc.target_ts - made_at == a.horizon_hours * 3600)
    meta = meta_for_version(ctx.model_dir or model_dir_for(ctx.source), row.model_version)
    h = skill_horizon(a.horizon_hours, f.horizons_h)
    dp = READING_DP[a.parameter]
    return {
        "available": True,
        "parameter": a.parameter,
        "unit": FORECAST_UNIT[target],
        "made_at": ist_text(made_at),
        "hours_ahead": a.horizon_hours,
        "for_time": ist_text(row.target_ts),
        "forecast": shown(row.yhat, dp),
        "band_low": shown(row.yhat_lower, dp),
        "band_high": shown(row.yhat_upper, dp),
        "model_version": row.model_version,
        "days_of_training_data": meta["days"] if meta else None,
        "preliminary": meta["preliminary"] if meta else None,
        "beats_persistence_at_this_horizon": (
            meta["beats_persistence"].get(str(h)) if meta and h is not None else None
        ),
        "note": "A model prediction, not a measurement; it never changes the IS 10500 verdict.",
    }


def get_sensor_health(ctx: ToolContext, a: NoArgs) -> dict[str, Any]:
    latest = _latest_ts(ctx)
    if latest is None:
        return _not_available("no readings yet")
    offset = ctx.thresholds.health_day_utc_offset_s
    day_start = (latest + offset) // SECONDS_PER_DAY * SECONDS_PER_DAY - offset
    rows = ctx.conn.execute(
        "SELECT ts, quality_flag FROM readings_clean WHERE device_id = ? AND ts >= ? AND ts <= ?",
        (ctx.device_id, day_start, latest),
    ).fetchall()
    health = daily_flagged_fraction([r[0] for r in rows], [r[1] for r in rows], offset)
    latest_flag = rows[-1][1] if rows else 0
    calibrations = ctx.conn.execute(
        "SELECT parameter, MAX(ts) FROM calibration_history WHERE device_id = ? GROUP BY parameter",
        (ctx.device_id,),
    ).fetchall()
    return {
        "day": health[-1].day if health else None,
        "sensors": [
            {
                "sensor": h.parameter,
                "readings": h.samples,
                "flagged_percent": round(100 * h.flagged_fraction),
                "health_score": round(100 * (1 - h.flagged_fraction)),
                "flagged_now": fault_flagged(latest_flag, h.parameter),
            }
            for h in health
        ],
        "last_calibration": {p: ist_text(t) for p, t in calibrations},
        "note": "Health score = share of today's readings without a fault flag (0-100).",
    }


def search_guidelines(ctx: ToolContext, a: QueryArgs) -> dict[str, Any]:
    """F19 (§8.5): the model may answer only from these passages, citing source and clause. Low
    confidence gives found=False, and the assistant then answers with the fixed refusal."""
    if ctx.guidance is None:
        return _not_available(
            "guideline search is not available: the document index has not been built"
        )
    try:
        result = ctx.guidance.search(a.query)
    except Exception as exc:  # a broken index or model must not stop the assistant
        log.exception("guideline search failed")
        return _not_available(f"guideline search is not available: {type(exc).__name__}")
    if not result.found:
        return {"found": False, "reason": "not covered in the guidelines I have"}
    return {
        "found": True,
        "instruction": "Answer only from these passages. Name the source and clause, written "
        "exactly as given. If they do not answer the question, say it is not covered in the "
        "guidelines you have.",
        "passages": [
            {"source": p.short_name, "clause": p.clause, "page": p.page_from, "text": p.text}
            for p in result.passages
        ],
    }


_TOOLS = {
    "get_latest": (DeviceArgs, get_latest),
    "get_trend": (TrendArgs, get_trend),
    "check_compliance": (DeviceArgs, check_compliance),
    "get_events": (EventArgs, get_events),
    "get_forecast": (ForecastArgs, get_forecast),
    "get_sensor_health": (NoArgs, get_sensor_health),
    "search_guidelines": (QueryArgs, search_guidelines),
}


def run_tool(call: ToolCall, ctx: ToolContext) -> ToolResult:
    """Validate the arguments and run one whitelisted tool (§8.3 "argument validation")."""

    def error(message: str) -> ToolResult:
        return ToolResult(call.id, call.name, json.dumps({"error": message}), True)

    if call.name not in _TOOLS:
        return error(f"unknown tool {call.name!r}; use only the listed tools")
    model, function = _TOOLS[call.name]
    try:
        args = model.model_validate(call.arguments)
    except ValidationError as exc:
        problems = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
        return error(f"invalid arguments ({problems})")
    if isinstance(args, DeviceArgs) and args.device_id not in ctx.devices:
        return error(f"unknown device {args.device_id!r}; use one of {list(ctx.devices)}")
    try:
        data = function(ctx, args)
    except NoDataError:
        data = _not_available("no readings yet for this device")
    return ToolResult(call.id, call.name, json.dumps(data, ensure_ascii=False), False)
