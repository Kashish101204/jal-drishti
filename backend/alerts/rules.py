"""Alert rules (F10, blueprint §9.3): which alert, if any, the latest readings call for.

Deterministic, and it never changes a verdict: it reads the IS 10500 statuses the F07 engine
stored, the quality flags (F05) and the alerts_log. Settings: `alerts:` in config/thresholds.yaml.

    CRITICAL     a parameter EXCEEDED on 2 consecutive unflagged readings, or on one unflagged
                 reading together with another parameter above its acceptable limit
    WARNING      a parameter PERMISSIBLE_ONLY (or worse) for 30 min; a sensor fault-flagged in
                 >= 20 % of today's readings ("sensor health degraded"); a fresh moderate/high
                 F11 change event ("moderate anomaly"), unless a water-quality alert is active
    WARNING      (F14) a fresh forecast leaves the acceptable limit within 6 h ("early alert",
                 §7.4: never CRITICAL), from a model that beat persistence (D-120)
    MAINTENANCE  no reading for 15 min (data gap); nothing assessable for 15 min  (admins only)
                 ; an F11 drift event (check the calibration)
    INFO         recovery: back inside the acceptable limit, with a margin, for 30 min

Anti-spam (§9.3): a rule that is still active is not repeated at the same severity within the
cooldown (6 h); a higher severity is always sent; an alert clears only through the hysteresis
rule above, and then a recovery message is sent once. After a recovery, a new episode is a new
alert (residents must hear about it even within 6 h, decisions.md D-083).
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

from backend import store
from backend.alerts.log import last_sent_ts
from backend.alerts.settings import ALERT_PARAMETERS, AlertSettings
from backend.compliance.limits import Is10500Limits
from backend.genai.prompts import READING_DP, shown
from backend.ml.forecast.models import beats_persistence, meta_for_version, model_dir_for
from backend.ml.forecast.settings import load_forecast_settings
from backend.qc.flags import fault_flagged
from backend.qc.health import daily_flagged_fraction
from backend.qc.thresholds import Thresholds
from backend.structured_result import ParameterStatus as S
from backend.structured_result import Verdict

SECONDS_PER_DAY = 86_400
ABOVE_ACCEPTABLE = (S.PERMISSIBLE_ONLY.value, S.EXCEEDED.value)
# F14 early alerts: parameters with an IS 10500 limit that are forecast (relative turbidity has
# no limit), and the reading field that sets their display precision.
FORECAST_ALERT_FIELD = {"ph": "ph", "tds": "tds_ppm"}


class Severity(StrEnum):
    """§9.3 alert levels."""

    INFO = "INFO"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"
    MAINTENANCE = "MAINTENANCE"


@dataclass(frozen=True)
class AlertDecision:
    device_id: str | None
    rule_id: str  # e.g. "exceeded:ph", "permissible:tds", "recovered:ph", "data_gap"
    severity: Severity  # the level of this message
    audience: Severity  # who receives it (a recovery reaches those who got the alert)
    kind: Literal["alert", "recovery", "summary", "broadcast"]
    parameter: str | None
    reading_ts: int | None
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class _Point:
    """One processed reading as the rules see it."""

    ts: int
    flag: int
    verdict: str
    status: dict[str, str]
    value: dict[str, float | None]


def _history(conn: sqlite3.Connection, device_id: str, start_ts: int) -> list[_Point]:
    rows = conn.execute(
        "SELECT c.ts, c.parameter, c.status, c.value, c.overall_verdict, r.quality_flag "
        "FROM compliance c JOIN readings_clean r ON r.device_id = c.device_id AND r.ts = c.ts "
        "WHERE c.device_id = ? AND c.ts >= ? ORDER BY c.ts",
        (device_id, start_ts),
    ).fetchall()
    points: dict[int, _Point] = {}
    for ts, parameter, status, value, verdict, flag in rows:
        point = points.setdefault(ts, _Point(ts, flag, verdict, {}, {}))
        point.status[parameter] = status
        point.value[parameter] = value
    return list(points.values())


def _streak_start(history: list[_Point], ok, gap_limit_s: float) -> int | None:
    """Time of the first reading of the unbroken run of `ok` readings ending at the latest one."""
    if not history or not ok(history[-1]):
        return None
    start = history[-1].ts
    for point in reversed(history[:-1]):
        if start - point.ts > gap_limit_s or not ok(point):
            break
        start = point.ts
    return start


class _Rules:
    def __init__(
        self, conn, device_id, now_ts, settings, thresholds, limits, source="real", model_dir=None
    ):
        self.conn, self.device_id, self.now_ts = conn, device_id, now_ts
        self.s, self.limits = settings, limits
        self.source = source
        self.model_dir = Path(model_dir) if model_dir is not None else model_dir_for(source)
        self.forecast = load_forecast_settings(thresholds) if thresholds.forecast else None
        self.gap_limit_s = thresholds.gaps.expected_interval_s * thresholds.gaps.gap_factor
        self.day_offset_s = thresholds.health_day_utc_offset_s
        self.decisions: list[AlertDecision] = []

    # --- state from alerts_log ---

    def active(self, rule_id: str, key: str) -> bool:
        """An alert is active if it was sent after the last recovery of the same key."""
        sent = last_sent_ts(self.conn, self.device_id, rule_id)
        if sent is None:
            return False
        recovered = last_sent_ts(self.conn, self.device_id, f"recovered:{key}")
        return recovered is None or recovered < sent

    def in_cooldown(self, rule_id: str, key: str, severity: Severity) -> bool:
        if not self.active(rule_id, key):
            return False  # a new episode, or never sent
        sent = last_sent_ts(self.conn, self.device_id, rule_id, severity)
        return sent is not None and self.now_ts - sent < self.s.cooldown_s

    def emit(self, rule_id, severity, audience, kind, parameter, reading_ts, **detail) -> None:
        self.decisions.append(
            AlertDecision(
                self.device_id, rule_id, severity, audience, kind, parameter, reading_ts, detail
            )
        )

    def alert(self, rule_id, key, severity, parameter, reading_ts, **detail) -> None:
        if not self.in_cooldown(rule_id, key, severity):
            self.emit(rule_id, severity, severity, "alert", parameter, reading_ts, **detail)

    # --- water-quality rules ---

    def _exceeded_ok(self, point: _Point, p: str) -> bool:
        return point.status.get(p) == S.EXCEEDED.value and not fault_flagged(point.flag, p)

    def exceeded(self, history: list[_Point], p: str) -> dict | None:
        """§9.3 CRITICAL confirmation: N consecutive readings, or a corroborating parameter."""
        latest = history[-1]
        if not self._exceeded_ok(latest, p):
            return None
        run, previous = 1, latest.ts
        for point in reversed(history[:-1]):
            if run >= self.s.confirm_readings:
                break
            if previous - point.ts > self.gap_limit_s or not self._exceeded_ok(point, p):
                break
            run, previous = run + 1, point.ts
        if run >= self.s.confirm_readings:
            return {"readings_in_a_row": run}
        for q in ALERT_PARAMETERS:
            if (
                q != p
                and latest.status.get(q) in ABOVE_ACCEPTABLE
                and not fault_flagged(latest.flag, q)
            ):
                return {"corroborated_by": q}
        return None

    def permissible(self, history: list[_Point], p: str) -> bool:
        start = _streak_start(
            history,
            lambda pt: pt.status.get(p) in ABOVE_ACCEPTABLE and not fault_flagged(pt.flag, p),
            self.gap_limit_s,
        )
        return start is not None and history[-1].ts - start >= self.s.permissible_for_s

    def _clear(self, point: _Point, p: str) -> bool:
        """Back inside the acceptable limit with the hysteresis margin, on an unflagged reading."""
        value = point.value.get(p)
        if (
            point.status.get(p) != S.ACCEPTABLE.value
            or value is None
            or fault_flagged(point.flag, p)
        ):
            return False
        limit, margin = self.limits.parameters[p].acceptable, self.s.clear_margin[p]
        return (limit.min is None or value >= limit.min + margin) and (
            limit.max is None or value <= limit.max - margin
        )

    def cleared(self, history: list[_Point], p: str) -> bool:
        latest = history[-1]
        last_bad = next((pt.ts for pt in reversed(history) if not self._clear(pt, p)), None)
        since = last_bad if last_bad is not None else history[0].ts
        return latest.ts - since >= self.s.clear_after_s

    def water(self, history: list[_Point]) -> None:
        latest = history[-1]
        for p in ALERT_PARAMETERS:
            crit = self.exceeded(history, p)
            if crit:
                self.alert(f"exceeded:{p}", p, Severity.CRITICAL, p, latest.ts, **crit)
            elif self.permissible(history, p) and not self.active(f"exceeded:{p}", p):
                self.alert(
                    f"permissible:{p}",
                    p,
                    Severity.WARNING,
                    p,
                    latest.ts,
                    minutes=self.s.permissible_for_s // 60,
                )
            active = [
                sev
                for rule, sev in (
                    (f"exceeded:{p}", Severity.CRITICAL),
                    (f"permissible:{p}", Severity.WARNING),
                )
                if self.active(rule, p)
            ]
            if active and self.cleared(history, p):
                self.emit(
                    f"recovered:{p}",
                    Severity.INFO,
                    active[0],  # the higher level that was active
                    "recovery",
                    p,
                    latest.ts,
                    minutes=self.s.clear_after_s // 60,
                )

    def _water_alert_on(self, p: str) -> bool:
        rules = (f"exceeded:{p}", f"permissible:{p}")
        return any(d.rule_id in rules for d in self.decisions) or any(
            self.active(rule, p) for rule in rules
        )

    def forecasts(self, history: list[_Point]) -> None:
        """§7.4: "a forecast that crosses an IS 10500 limit within the horizon raises a
        WARNING-level early alert, never a CRITICAL one". Only while the measured value is still
        inside the acceptable limit and no water-quality alert covers it, and (D-120) only from a
        model of this data, with enough of it, that beat persistence at that horizon."""
        f = self.forecast
        if f is None:
            return
        latest = history[-1]
        sets = store.latest_forecasts(
            self.conn, self.device_id, made_from=latest.ts - f.fresh_s, made_to=latest.ts + f.step_s
        )
        for p, field_name in FORECAST_ALERT_FIELD.items():
            if (
                latest.status.get(p) != S.ACCEPTABLE.value
                or fault_flagged(latest.flag, p)
                or self._water_alert_on(p)
            ):
                continue
            limit = self.limits.parameters[p].acceptable
            crossing = next(
                (
                    fc
                    for fc in sets
                    if fc.parameter.value == p
                    and (
                        (limit.min is not None and fc.yhat < limit.min)
                        or (limit.max is not None and fc.yhat > limit.max)
                    )
                ),
                None,
            )
            if crossing is None:
                continue
            hours = (crossing.target_ts - crossing.made_at) / 3600
            if f.alert_requires_skill:
                meta = meta_for_version(self.model_dir, crossing.model_version)
                if not (
                    meta
                    and meta["source"] == self.source
                    and not meta["preliminary"]
                    and beats_persistence(meta, hours, f.horizons_h)
                ):
                    continue
            self.alert(
                f"forecast:{p}",
                f"forecast:{p}",
                Severity.WARNING,
                p,
                latest.ts,
                hours=round(hours, 1),
                value=shown(crossing.yhat, READING_DP[field_name]),
                model_version=crossing.model_version,
                target_ts=crossing.target_ts,
            )

    # --- sensor rules ---

    def not_assessable(self, history: list[_Point]) -> None:
        latest = history[-1]
        start = _streak_start(
            history, lambda pt: pt.verdict == Verdict.NOT_ASSESSABLE.value, self.gap_limit_s
        )
        if start is not None and latest.ts - start >= self.s.not_assessable_s:
            self.alert(
                "not_assessable",
                "not_assessable",
                Severity.MAINTENANCE,
                None,
                latest.ts,
                minutes=(latest.ts - start) // 60,
            )
        elif start is None and self.active("not_assessable", "not_assessable"):
            self.emit(
                "recovered:not_assessable",
                Severity.INFO,
                Severity.MAINTENANCE,
                "recovery",
                None,
                latest.ts,
            )

    def events(self, latest_ts: int) -> None:
        """F11 events: a fresh moderate/high change is a WARNING ("moderate anomaly", §9.3) unless
        a water-quality alert already covers it; a drift event asks admins to check calibration."""
        row = self.conn.execute(
            "SELECT id, type, parameters, cause_category, cause_confidence, ts_start FROM events "
            "WHERE device_id = ? AND type IN ('change-point', 'drift') "
            "AND severity IN ('moderate', 'high') AND ts_end >= ? ORDER BY ts_end DESC LIMIT 1",
            (self.device_id, latest_ts - self.s.anomaly_fresh_s),
        ).fetchone()
        if row is None:
            return
        detail = dict(
            event_id=row["id"],  # F18 explains this event
            parameters=json.loads(row["parameters"]),
            since_ts=row["ts_start"],
            cause=row["cause_category"],
            confidence=row["cause_confidence"],
        )
        if row["type"] == "drift":
            self.alert("drift", "drift", Severity.MAINTENANCE, None, latest_ts, **detail)
            return
        water_rules = [
            f"{rule}:{p}" for rule in ("exceeded", "permissible") for p in ALERT_PARAMETERS
        ]
        if any(d.rule_id in water_rules for d in self.decisions) or any(
            self.active(rule, rule.split(":")[1]) for rule in water_rules
        ):
            return  # residents already have the water-quality alert
        self.alert("anomaly", "anomaly", Severity.WARNING, None, latest_ts, **detail)

    def sensor_health(self, latest_ts: int) -> None:
        """§9.3 WARNING "sensor health degraded": once per sensor per (IST) day."""
        day_start = (
            latest_ts + self.day_offset_s
        ) // SECONDS_PER_DAY * SECONDS_PER_DAY - self.day_offset_s
        rows = self.conn.execute(
            "SELECT ts, quality_flag FROM readings_clean WHERE device_id = ? AND ts >= ? "
            "AND ts <= ?",
            (self.device_id, day_start, latest_ts),
        ).fetchall()
        health = daily_flagged_fraction(
            [r[0] for r in rows], [r[1] for r in rows], self.day_offset_s
        )
        for h in health:
            if h.samples < self.s.health_min_readings:
                continue
            if h.flagged_fraction < self.s.health_warning_fraction:
                continue
            rule_id = f"sensor_health:{h.parameter}:{h.day}"
            if last_sent_ts(self.conn, self.device_id, rule_id) is None:
                self.emit(
                    rule_id,
                    Severity.WARNING,
                    Severity.WARNING,
                    "alert",
                    h.parameter,
                    latest_ts,
                    percent=round(100 * h.flagged_fraction),
                )


def evaluate(
    conn: sqlite3.Connection,
    device_id: str,
    now_ts: int,
    *,
    settings: AlertSettings,
    thresholds: Thresholds,
    limits: Is10500Limits,
    source: str = "real",
    model_dir: Path | None = None,
) -> list[AlertDecision]:
    """The alerts to send now for one device (empty when there is nothing new). `source` and
    `model_dir` say which forecast models may raise early alerts (F14)."""
    latest_ts = conn.execute(
        "SELECT MAX(ts) FROM readings_clean WHERE device_id = ?", (device_id,)
    ).fetchone()[0]
    if latest_ts is None:
        return []
    rules = _Rules(conn, device_id, now_ts, settings, thresholds, limits, source, model_dir)

    # A data gap is reported to admins, and old readings must not raise fresh water alerts.
    if now_ts - latest_ts >= settings.data_gap_s:
        rules.alert(
            "data_gap",
            "data_gap",
            Severity.MAINTENANCE,
            None,
            latest_ts,
            minutes=(now_ts - latest_ts) // 60,
        )
        return rules.decisions
    if rules.active("data_gap", "data_gap"):
        rules.emit(
            "recovered:data_gap", Severity.INFO, Severity.MAINTENANCE, "recovery", None, latest_ts
        )

    window_s = max(settings.permissible_for_s, settings.clear_after_s, settings.not_assessable_s)
    history = _history(conn, device_id, latest_ts - window_s - 2 * rules.gap_limit_s)
    if history:
        rules.water(history)
        rules.forecasts(history)
        rules.not_assessable(history)
    rules.events(latest_ts)
    rules.sensor_health(latest_ts)
    return rules.decisions
