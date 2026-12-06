"""G5: sensor-health assistant (F20, blueprint §8.6; maintenance log P-25).

    readings_clean QC flags (F05), today's health score, calibration age (F04), drift events (F11)
        -> diagnose()    deterministic: one Case per sensor that shows a symptom
        -> candidates()  the team's knowledge-base entries that explain those symptoms
                         (most matching symptoms first, then the entry's priority)
        -> LLM           orders the candidates and gives one short reason each (optional)
        -> validator     only candidate ids, no repeats, no number that is not in the input
                         --fail twice, API error or no LLM--> the knowledge-base order
        -> maintenance_log row and the admins' MAINTENANCE message (§9.3, alerts/engine.py)

The checklist is drawn ONLY from config/maintenance_kb.yaml: the model may reorder and explain the
team's checks, never add one. Nothing here changes a reading, a flag or a verdict.

Command line (prints the current cases and their checklists):

    python -m backend.genai.sensor_health --device jd-node-01 --template-only     # no API call
    python -m backend.genai.sensor_health --db data/synthetic/demo.sqlite --template-only
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import time
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal, get_args

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from backend import store
from backend.genai.client import LLMClient, LLMConfig, LLMError, client_from_env, load_llm_config
from backend.genai.llm_log import log_llm_call
from backend.genai.prompts import READING_DP, ist_text, shown
from backend.genai.validator import extract_numbers
from backend.qc.flags import fault_flagged
from backend.qc.health import daily_flagged_fraction
from backend.qc.thresholds import Thresholds, load_thresholds
from backend.structured_result import QualityFlag as Q
from backend.structured_result import Verdict

REPO_ROOT = Path(__file__).resolve().parents[2]
KB_PATH = REPO_ROOT / "config" / "maintenance_kb.yaml"
SECONDS_PER_DAY = 86_400
TASK = "G5"

Sensor = Literal["ph", "tds", "turbidity", "temperature", "node"]
Symptom = Literal[
    "flatline",
    "spike",
    "rate_jump",
    "out_of_range",
    "adc_saturated",
    "reads_zero",
    "low_health",
    "calibration_old",
    "uncorrected",
    "sensor_error",
    "implausible",
    "drift",
    "no_data",
    "not_assessable",
]
SENSORS: tuple[str, ...] = get_args(Sensor)
SYMPTOMS: tuple[str, ...] = get_args(Symptom)

# What each symptom means, for the admins' message and the model's input.
SYMPTOM_TEXT: dict[str, str] = {
    "flatline": "the value has stopped changing",
    "spike": "isolated jumps (Hampel filter)",
    "rate_jump": "changes faster than water can change",
    "out_of_range": "values outside the sensor's physical range",
    "adc_saturated": "the analog input is at its limit",
    "reads_zero": "the latest value is at or near zero",
    "low_health": "many of today's readings were flagged",
    "calibration_old": "calibration missing or older than the set age",
    "uncorrected": "TDS has no correction against reference solutions yet",
    "sensor_error": "the DS18B20 could not be read",
    "implausible": "temperature outside the plausible water range",
    "drift": "a slow drift was detected (F11)",
    "no_data": "no readings are arriving",
    "not_assessable": "no parameter could be assessed",
}

# The reading column of each sensor, and the unit shown with its value.
FIELD = {"ph": "ph", "tds": "tds_ppm", "turbidity": "turb_rel", "temperature": "temp_c"}
SENSOR_OF_FIELD = {f: s for s, f in FIELD.items()}  # events.parameters hold field names
UNIT = {"ph": "", "tds": "ppm", "turbidity": "% (relative)", "temperature": "degrees C"}
SENSOR_NAME = {
    "ph": "pH",
    "tds": "TDS",
    "turbidity": "Turbidity",
    "temperature": "Temperature (DS18B20)",
    "node": "Node",
}

# Which QC bits (F05, P-8) show which symptom, per sensor. Calibration status counts too
# ("uncorrected"); TURBIDITY_NTU_EXTRAPOLATED does not, as it says nothing about the sensor.
SYMPTOM_BITS: dict[str, dict[str, int]] = {
    "ph": {
        "out_of_range": Q.PH_OUT_OF_RANGE,
        "adc_saturated": Q.ADC_SATURATED,
        "spike": Q.PH_SPIKE,
        "flatline": Q.PH_FLATLINE,
        "rate_jump": Q.PH_RATE,
    },
    "tds": {
        "out_of_range": Q.TDS_OUT_OF_RANGE,
        "adc_saturated": Q.ADC_SATURATED,
        "uncorrected": Q.TDS_UNCORRECTED,
        "spike": Q.TDS_SPIKE,
        "flatline": Q.TDS_FLATLINE,
        "rate_jump": Q.TDS_RATE,
    },
    "turbidity": {
        "out_of_range": Q.TURBIDITY_OUT_OF_RANGE,
        "adc_saturated": Q.ADC_SATURATED,
        "spike": Q.TURBIDITY_SPIKE,
        "flatline": Q.TURBIDITY_FLATLINE,
        "rate_jump": Q.TURBIDITY_RATE,
    },
    "temperature": {
        "sensor_error": Q.TEMP_SENSOR_ERROR,
        "out_of_range": Q.TEMP_OUT_OF_RANGE,
        "spike": Q.TEMP_SPIKE,
        "rate_jump": Q.TEMP_RATE,
        "implausible": Q.TEMP_IMPLAUSIBLE,
    },
}


# ---------------------------------------------------------------------------
# The knowledge base (written by the team, HT-29)
# ---------------------------------------------------------------------------


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class KBEntry(_Strict):
    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    sensor: Sensor
    symptoms: tuple[Symptom, ...] = Field(min_length=1)
    priority: int = Field(ge=1)  # 1 = try first: quick, cheap, most likely
    title: str = Field(min_length=1)
    steps: tuple[str, ...] = Field(min_length=1)


class DiagnosisSettings(_Strict):
    recent_s: int = Field(gt=0)
    min_readings: int = Field(gt=0)
    low_health_score: float = Field(ge=0, le=100)
    no_data_s: int = Field(gt=0)
    drift_lookback_s: int = Field(gt=0)
    calibration_max_age_days: dict[Literal["ph", "tds"], int]
    reads_zero_max: dict[Literal["ph", "tds_ppm"], float]


class KnowledgeBase(_Strict):
    version: str
    draft: bool  # true until the team has reviewed every entry (HT-29)
    diagnosis: DiagnosisSettings
    entries: tuple[KBEntry, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_ids(self) -> KnowledgeBase:
        ids = [e.id for e in self.entries]
        repeated = sorted({i for i in ids if ids.count(i) > 1})
        if repeated:
            raise ValueError(f"knowledge-base ids must be unique: {repeated}")
        return self


def load_kb(path: Path = KB_PATH) -> KnowledgeBase:
    with open(path, encoding="utf-8") as f:
        return KnowledgeBase.model_validate(yaml.safe_load(f))


# ---------------------------------------------------------------------------
# Diagnosis (deterministic)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Case:
    """One sensor (or the node as a whole) that needs a check."""

    device_id: str
    sensor: str
    symptoms: tuple[str, ...]  # in SYMPTOMS order
    facts: dict[str, Any]  # display-rounded; the only numbers the model may repeat


def _ordered(found: set[str]) -> tuple[str, ...]:
    return tuple(s for s in SYMPTOMS if s in found)


def diagnose(
    conn: sqlite3.Connection,
    device_id: str,
    now_ts: int,
    kb: KnowledgeBase,
    thresholds: Thresholds,
) -> list[Case]:
    """The sensors that show a symptom now. Empty when every sensor looks healthy.

    While no readings arrive, only the node is checked: sensor symptoms need fresh readings.
    """
    d = kb.diagnosis
    latest = conn.execute(
        "SELECT * FROM readings_clean WHERE device_id = ? AND ts <= ? ORDER BY ts DESC LIMIT 1",
        (device_id, now_ts),
    ).fetchone()
    if latest is None:
        return [Case(device_id, "node", ("no_data",), {"last_reading": "never"})]
    latest_ts = latest["ts"]
    if now_ts - latest_ts >= d.no_data_s:
        facts = {
            "last_reading": ist_text(latest_ts),
            "minutes_without_data": (now_ts - latest_ts) // 60,
        }
        return [Case(device_id, "node", ("no_data",), facts)]

    recent = [
        r[0]
        for r in conn.execute(
            "SELECT quality_flag FROM readings_clean WHERE device_id = ? AND ts > ? AND ts <= ?",
            (device_id, latest_ts - d.recent_s, latest_ts),
        )
    ]
    offset = thresholds.health_day_utc_offset_s
    day_start = (latest_ts + offset) // SECONDS_PER_DAY * SECONDS_PER_DAY - offset
    today = conn.execute(
        "SELECT ts, quality_flag FROM readings_clean WHERE device_id = ? AND ts >= ? AND ts <= ?",
        (device_id, day_start, latest_ts),
    ).fetchall()
    health = {
        h.parameter: h
        for h in daily_flagged_fraction([r[0] for r in today], [r[1] for r in today], offset)
    }
    calibrated = dict(
        conn.execute(
            "SELECT parameter, MAX(ts) FROM calibration_history WHERE device_id = ? AND ts <= ? "
            "GROUP BY parameter",
            (device_id, now_ts),
        ).fetchall()
    )
    drifting = set()
    for (parameters,) in conn.execute(
        "SELECT parameters FROM events WHERE device_id = ? AND type = 'drift' AND ts_end >= ?",
        (device_id, now_ts - d.drift_lookback_s),
    ):
        drifting |= {SENSOR_OF_FIELD.get(p, p) for p in json.loads(parameters or "[]")}

    cases = []
    for sensor, column in FIELD.items():
        found = {s for flag in recent for s, bit in SYMPTOM_BITS[sensor].items() if flag & bit}
        value = latest[column]
        facts: dict[str, Any] = {
            "latest_value": shown(value, READING_DP[column]),
            "unit": UNIT[sensor],
            "readings_last_hour": len(recent),
            "fault_flagged_last_hour": sum(fault_flagged(f, sensor) for f in recent),
        }
        if column in d.reads_zero_max and value is not None and value <= d.reads_zero_max[column]:
            found.add("reads_zero")
        h = health.get(sensor)
        if h is not None and h.samples >= d.min_readings:
            score = 100 * (1 - h.flagged_fraction)
            facts["health_score_today"] = round(score)
            if score < d.low_health_score:
                found.add("low_health")
        if sensor in d.calibration_max_age_days:
            cal_ts = calibrated.get(sensor)
            max_age_s = d.calibration_max_age_days[sensor] * SECONDS_PER_DAY
            facts["last_calibration"] = ist_text(cal_ts) if cal_ts is not None else "never"
            if cal_ts is None or now_ts - cal_ts > max_age_s:
                found.add("calibration_old")
        if sensor in drifting:
            found.add("drift")
        if found:
            cases.append(Case(device_id, sensor, _ordered(found), facts))

    # All analog channels failing together points at their shared power, not one sensor.
    verdict = conn.execute(
        "SELECT overall_verdict FROM compliance WHERE device_id = ? AND ts = ? LIMIT 1",
        (device_id, latest_ts),
    ).fetchone()
    if verdict is not None and verdict[0] == Verdict.NOT_ASSESSABLE.value:
        found = {"not_assessable"}
        if any(flag & Q.ADC_SATURATED for flag in recent):
            found.add("adc_saturated")
        facts = {"latest_verdict": verdict[0], "last_reading": ist_text(latest_ts)}
        cases.append(Case(device_id, "node", _ordered(found), facts))
    return cases


def candidates(case: Case, kb: KnowledgeBase) -> list[KBEntry]:
    """Knowledge-base entries for this sensor that explain at least one symptom: most matching
    symptoms first, then priority, then the order in the file."""
    scored = [
        (len(set(e.symptoms) & set(case.symptoms)), e)
        for e in kb.entries
        if e.sensor == case.sensor
    ]
    ranked = sorted((x for x in scored if x[0] > 0), key=lambda x: (-x[0], x[1].priority))
    return [e for _, e in ranked]


# ---------------------------------------------------------------------------
# The checklist (LLM ordering, validated; knowledge-base order as fallback)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Checklist:
    case: Case
    items: tuple[KBEntry, ...]
    source: Literal["llm", "template"]
    kb_version: str
    kb_draft: bool
    reasons: dict[str, str] = field(default_factory=dict)  # id -> the model's reason
    model: str | None = None
    errors: tuple[str, ...] = ()


SYSTEM_PROMPT = """You help a student team look after a water-quality sensor node (pH, TDS and
relative-turbidity probes and a DS18B20 temperature probe on an ESP32). You get one sensor problem:
the symptoms the backend's quality checks found, some facts, and the candidate checks from the
team's knowledge base. Rules:
1. Use ONLY the candidate checks, by their "id". Never invent a check, a step or a cause.
2. Order them: the most likely cause first; when the evidence is equal, quick and cheap checks
   first. Leave a check out only if the facts clearly rule it out.
3. Give each check one short reason (at most {chars} characters) based only on the symptoms and
   facts. Do not write any number that is not in the input.
4. The hardware is fixed: never suggest new parts, rewiring or other sensors.
5. Answer with JSON only: {{"checklist": [{{"id": "...", "reason": "..."}}]}}"""


def case_json(case: Case, options: list[KBEntry]) -> str:
    """What the model sees: the case and its candidate checks."""
    payload = {
        "device_id": case.device_id,
        "sensor": SENSOR_NAME[case.sensor],
        "symptoms": [{"code": s, "meaning": SYMPTOM_TEXT[s]} for s in case.symptoms],
        "facts": case.facts,
        "candidate_checks": [
            {"id": e.id, "title": e.title, "explains": list(e.symptoms), "steps": list(e.steps)}
            for e in options
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=1)


def user_prompt(source_json: str, problems: list[str]) -> str:
    text = "Sensor problem (JSON):\n" + source_json
    if problems:
        listed = "\n".join(f"- {p}" for p in problems)
        text += f"\n\nYour previous answer was rejected:\n{listed}\nAnswer again, fixing these."
    return text


class _Item(_Strict):
    id: str
    reason: str = Field(min_length=1)


class _Answer(_Strict):
    checklist: tuple[_Item, ...] = Field(min_length=1)


def check_answer(
    text: str, options: list[KBEntry], allowed: set[Decimal], max_reason_chars: int
) -> tuple[list[_Item], list[str]]:
    """The model's checklist and the problems found (empty = accepted)."""
    start, end = text.find("{"), text.rfind("}")
    try:
        answer = _Answer.model_validate(json.loads(text[start : end + 1]) if start >= 0 else None)
    except (json.JSONDecodeError, ValidationError):
        return [], ['The answer is not the JSON object {"checklist": [{"id", "reason"}]}.']
    ids = {e.id for e in options}
    problems, seen = [], set()
    for item in answer.checklist:
        if item.id not in ids:
            problems.append(f"{item.id!r} is not one of the candidate checks; use only their ids.")
        if item.id in seen:
            problems.append(f"{item.id!r} appears twice.")
        seen.add(item.id)
        if len(item.reason) > max_reason_chars:
            problems.append(f"The reason for {item.id!r} is longer than {max_reason_chars} chars.")
        invented = extract_numbers(item.reason) - allowed
        if invented:
            listed = ", ".join(sorted(format(n.normalize(), "f") for n in invented))
            problems.append(f"The reason for {item.id!r} has numbers not in the input: {listed}.")
    return list(answer.checklist), problems


def make_checklist(
    case: Case,
    kb: KnowledgeBase,
    *,
    client: LLMClient | None,
    conn: sqlite3.Connection,
    now_ts: int | None = None,
    config: LLMConfig | None = None,
) -> Checklist:
    """The ordered checklist for one case: the model's order if it passes, else the KB order."""
    options = candidates(case, kb)
    template = Checklist(case, tuple(options), "template", kb.version, kb.draft)
    if client is None or len(options) < 2:  # nothing to order
        return template
    s = (config or load_llm_config()).sensor_health
    system = SYSTEM_PROMPT.format(chars=s.max_reason_chars)
    source_json = case_json(case, options)
    allowed = extract_numbers(source_json)
    by_id = {e.id: e for e in options}
    errors: list[str] = []
    problems: list[str] = []
    for _attempt in range(1 + s.retries_after_validation_failure):
        user = user_prompt(source_json, problems)
        ts = now_ts if now_ts is not None else int(time.time())
        try:
            answer = client.generate(system, user, json_mode=True)
        except LLMError as exc:
            log_llm_call(
                conn,
                ts=ts,
                task=TASK,
                system=system,
                user=user,
                output=None,
                validation_passed=None,
                latency_ms=exc.latency_ms,
                model=exc.model,
            )
            errors.append(f"LLM call failed ({exc})")
            break
        items, problems = check_answer(answer.text, options, allowed, s.max_reason_chars)
        log_llm_call(
            conn,
            ts=ts,
            task=TASK,
            system=system,
            user=user,
            output=answer.text,
            validation_passed=not problems,
            latency_ms=answer.latency_ms,
            model=answer.model,
        )
        if not problems:
            return Checklist(
                case,
                tuple(by_id[i.id] for i in items),
                "llm",
                kb.version,
                kb.draft,
                {i.id: i.reason for i in items},
                answer.model,
                tuple(errors),
            )
        errors.extend(problems)
    return Checklist(case, tuple(options), "template", kb.version, kb.draft, errors=tuple(errors))


def render_checklist(checklist: Checklist, entry_id: int | None = None) -> str:
    """The admins' message (English, §9.3 MAINTENANCE): every step is the knowledge base's text."""
    case = checklist.case
    shown_facts = {k: v for k, v in case.facts.items() if k != "unit" and v is not None}
    if "latest_value" in shown_facts and case.facts.get("unit"):
        shown_facts["latest_value"] = f"{shown_facts['latest_value']} {case.facts['unit']}"
    facts = "; ".join(f"{k.replace('_', ' ')}: {v}" for k, v in shown_facts.items())
    order = "the AI assistant (G5)" if checklist.source == "llm" else "the knowledge base"
    draft = ", DRAFT until the team reviews it" if checklist.kb_draft else ""
    lines = [
        f"[MAINTENANCE] Sensor check: {SENSOR_NAME[case.sensor]} on {case.device_id}",
        "Symptoms: " + "; ".join(f"{s} ({SYMPTOM_TEXT[s]})" for s in case.symptoms),
        f"Facts: {facts}",
        "",
        f"Try in this order (knowledge base {checklist.kb_version}{draft}; order by {order}):",
    ]
    if not checklist.items:
        lines.append("No knowledge-base entry covers these symptoms yet: add one (HT-29).")
    for n, entry in enumerate(checklist.items, 1):
        lines.append(f"{n}. {entry.title}")
        if entry.id in checklist.reasons:
            lines.append(f"   Why: {checklist.reasons[entry.id]}")
        lines += [f"   - {step}" for step in entry.steps]
    lines += ["", "Checks and maintenance only: the hardware is frozen."]
    if entry_id is not None:
        lines.append(
            f"Record what you did and found in maintenance log entry #{entry_id} "
            "(dashboard, Admin page)."
        )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# The maintenance log (P-25)
# ---------------------------------------------------------------------------


def log_checklist(conn: sqlite3.Connection, checklist: Checklist, *, ts: int) -> int:
    """Open a maintenance_log entry for this checklist; returns its id."""
    cursor = conn.execute(
        "INSERT INTO maintenance_log (ts, device_id, sensor, symptoms, checklist, source) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (
            ts,
            checklist.case.device_id,
            checklist.case.sensor,
            json.dumps(list(checklist.case.symptoms)),
            json.dumps([e.id for e in checklist.items]),
            checklist.source,
        ),
    )
    conn.commit()
    return int(cursor.lastrowid)


def mark_done(conn: sqlite3.Connection, entry_id: int, *, note: str, done_by: str, ts: int) -> bool:
    """Close an entry with what the team did and found. False if there is no such entry."""
    cursor = conn.execute(
        "UPDATE maintenance_log SET status = 'done', note = ?, done_by = ?, done_ts = ? "
        "WHERE id = ?",
        (note, done_by, ts, entry_id),
    )
    conn.commit()
    return cursor.rowcount == 1


def list_entries(
    conn: sqlite3.Connection, device_id: str | None = None, *, limit: int = 50
) -> list[dict[str, Any]]:
    """The newest entries first, with symptoms and checklist decoded."""
    where, args = ("WHERE device_id = ?", [device_id]) if device_id else ("", [])
    rows = conn.execute(
        f"SELECT * FROM maintenance_log {where} ORDER BY id DESC LIMIT ?", (*args, limit)
    ).fetchall()
    return [
        {**dict(r), "symptoms": json.loads(r["symptoms"]), "checklist": json.loads(r["checklist"])}
        for r in rows
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Print sensor-health checklists (F20).")
    parser.add_argument("--device", default="jd-node-01")
    parser.add_argument("--db", help="SQLite file (default: DATABASE_URL from .env)")
    parser.add_argument(
        "--template-only", action="store_true", help="do not call the LLM (no cost)"
    )
    args = parser.parse_args(argv)
    if args.db is None or not args.template_only:
        from dotenv import load_dotenv

        load_dotenv(REPO_ROOT / ".env")  # LLM_PROVIDER, the API key, DATABASE_URL
    db_path = Path(args.db) if args.db else store.sqlite_path_from_url(os.environ["DATABASE_URL"])
    synthetic = "synthetic" in Path(db_path).parts  # project rules §8
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    conn = store.connect(db_path)
    try:
        now_ts = int(time.time())
        if synthetic:  # the demo ends in the past: judge it at its last reading
            now_ts = conn.execute("SELECT MAX(ts) FROM readings_clean").fetchone()[0] or now_ts
            print("SYNTHETIC DEMO DATA (not a real measurement)\n")
        kb = load_kb()
        client = None if args.template_only else client_from_env()
        cases = diagnose(conn, args.device, now_ts, kb, load_thresholds())
        if not cases:
            print(f"No sensor problems found on {args.device}.")
        for case in cases:
            print(render_checklist(make_checklist(case, kb, client=client, conn=conn)))
            print("-" * 60)
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
