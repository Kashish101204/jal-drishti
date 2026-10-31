"""From detections to events (F11 output, blueprint §7.1; attribution F12, §7.3).

One detection run looks at the last `window_hours` (24 h) of a device and compares it with the
device's own previous `baseline_hours` (24 h):

1. Readings with a QC fault flag on a sensor are removed (NaN) for that sensor, so a faulty sensor
   is never reported as pollution.
2. EWMA, CUSUM and PELT run on pH, TDS and relative turbidity; the Isolation Forest runs on all four
   fields (temperature only here: its daily cycle would look like a level change every day).
3. Detections smaller than `min_event_z` baseline SDs are dropped; the rest, closer than
   `merge_gap_s`, form one event. Its size is the largest change in baseline
   standard deviations; its severity is low / moderate / high by `severity_z`.
4. An event is "drift" when every field in it changes gradually (§7.1 "gradual sensor drift vs real
   change"): significant long-window slope and no hour holding most of the change.
5. QC quality flags give the sensor-fault events (§7.3 last row): flatline, out-of-range and
   saturation always, and spike or rate-of-change jumps when they are not the start of a real
   change in the same field.
6. Every event gets a likely cause from the §7.3 signature table, never a certain diagnosis.

The events are stored in the events table, replacing that window's previous run.
"""

from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from backend import store
from backend.ml.anomaly.detectors import (
    cusum_alarms,
    drift_per_day,
    ewma_alarms,
    isolation_runs,
    pelt_changes,
)
from backend.ml.anomaly.settings import AnomalySettings, load_anomaly_settings
from backend.ml.attribution.rules import (
    DRIFT,
    AttributionSettings,
    attribute,
    baseline_change,
    load_attribution_settings,
)
from backend.qc.flags import fault_flagged
from backend.qc.run import FLATLINE_BIT, RANGE_BIT, RATE_BIT, SPIKE_BIT
from backend.structured_result import CauseConfidence, Event, EventType
from backend.structured_result import QualityFlag as Q

HOUR = 3600
LEVEL_FIELDS = ("ph", "tds_ppm", "turb_rel")  # EWMA, CUSUM, PELT, drift
ALL_FIELDS = (*LEVEL_FIELDS, "temp_c")  # Isolation Forest
SENSOR = {"ph": "ph", "tds_ppm": "tds", "turb_rel": "turbidity", "temp_c": "temperature"}
# A gradual change has no single hour holding more than this share of the total change.
GRADUAL_MAX_HOUR_SHARE = 0.5

# QC bits that always mean a sensor fault, and the "jump" bits that may be a real change.
ALWAYS_FAULT: dict[str, int] = {
    "ph": RANGE_BIT["ph"] | FLATLINE_BIT["ph"] | Q.ADC_SATURATED,
    "tds_ppm": RANGE_BIT["tds_ppm"] | FLATLINE_BIT["tds_ppm"] | Q.ADC_SATURATED,
    "turb_rel": RANGE_BIT["turb_rel"] | FLATLINE_BIT["turb_rel"] | Q.ADC_SATURATED,
    "temp_c": RANGE_BIT["temp_c"] | Q.TEMP_SENSOR_ERROR | Q.TEMP_IMPLAUSIBLE,
}
JUMP: dict[str, int] = {f: SPIKE_BIT[f] | RATE_BIT[f] for f in ALL_FIELDS}


@dataclass
class _Group:
    start: int
    end: int
    fields: set[str] = field(default_factory=set)
    detectors: set[str] = field(default_factory=set)
    z: float = 0.0
    pelt_at: list[int] = field(default_factory=list)  # PELT change-point times in the group


def load_frame(
    conn: sqlite3.Connection, device_id: str, start_ts: int, end_ts: int
) -> pd.DataFrame:
    return pd.read_sql_query(
        "SELECT ts, ph, tds_ppm, turb_rel, temp_c, quality_flag FROM readings_clean "
        "WHERE device_id = ? AND ts > ? AND ts <= ? ORDER BY ts",
        conn,
        params=(device_id, start_ts, end_ts),
    )


def clean_values(df: pd.DataFrame, f: str) -> np.ndarray:
    """The field's values with fault-flagged readings set to NaN."""
    values = df[f].to_numpy(dtype=float)
    bad = [fault_flagged(int(q), SENSOR[f]) for q in df["quality_flag"]]
    values[np.asarray(bad, dtype=bool)] = np.nan
    return values


def _merge(groups: list[_Group], gap_s: int) -> list[_Group]:
    merged: list[_Group] = []
    for g in sorted(groups, key=lambda g: g.start):
        if merged and g.start <= merged[-1].end + gap_s:
            last = merged[-1]
            last.end = max(last.end, g.end)
            last.fields |= g.fields
            last.detectors |= g.detectors
            last.z = max(last.z, g.z)
            last.pelt_at += g.pelt_at
        else:
            merged.append(
                _Group(g.start, g.end, set(g.fields), set(g.detectors), g.z, list(g.pelt_at))
            )
    return merged


def _runs(ts: np.ndarray, mask: np.ndarray) -> list[tuple[int, int]]:
    runs, start = [], None
    for i, flag in enumerate(mask):
        if flag and start is None:
            start = i
        if not flag and start is not None:
            runs.append((int(ts[start]), int(ts[i - 1])))
            start = None
    if start is not None:
        runs.append((int(ts[start]), int(ts[-1])))
    return runs


def _severity(z: float, s: AnomalySettings) -> str:
    if z >= s.severity_z.high:
        return "high"
    return "moderate" if z >= s.severity_z.moderate else "low"


def _gradual(win: pd.DataFrame, f: str, slope: float | None, s: AnomalySettings) -> bool:
    """Significant long-window slope, and no single hour holds most of the change."""
    if slope is None or abs(slope) <= s.drift.max_per_day[f]:
        return False
    hourly = (
        pd.Series(clean_values(win, f), index=win["ts"] // HOUR).groupby(level=0).median().dropna()
    )
    if len(hourly) < 3:
        return False
    total = abs(hourly.iloc[-1] - hourly.iloc[0])
    return total > 0 and hourly.diff().abs().max() <= GRADUAL_MAX_HOUR_SHARE * total


def detect(
    frame: pd.DataFrame, end_ts: int, settings: AnomalySettings, attribution: AttributionSettings
) -> list[Event]:
    """Events in (end_ts - window, end_ts] of one device's readings (`frame`, oldest first)."""
    s = settings
    window_start = end_ts - int(s.window_hours * HOUR)
    base = frame[
        (frame["ts"] > window_start - s.baseline_hours * HOUR) & (frame["ts"] <= window_start)
    ]
    win = frame[(frame["ts"] > window_start) & (frame["ts"] <= end_ts)].reset_index(drop=True)
    if win.empty:
        return []
    ts = win["ts"].to_numpy()
    baseline_s = attribution.baseline_hours * HOUR
    groups: list[_Group] = []
    stats: dict[str, tuple[float, float]] = {}

    usable_base = base[
        [
            not any(fault_flagged(int(q), SENSOR[f]) for f in ALL_FIELDS)
            for q in base["quality_flag"]
        ]
    ]
    gradual: dict[str, bool] = {}
    if len(usable_base) >= s.min_baseline_readings:
        for f in ALL_FIELDS:
            b = clean_values(base, f)
            stats[f] = (float(np.nanmean(b)), max(float(np.nanstd(b)), s.min_sd[f]))
        for f in LEVEL_FIELDS:
            mu0, sd0 = stats[f]
            values = clean_values(win, f)
            found = ewma_alarms(values, mu0, sd0, lam=s.ewma.lam, L=s.ewma.L, field=f)
            found += cusum_alarms(values, mu0, sd0, k=s.cusum.k, h=s.cusum.h, field=f)
            for d in found:
                groups.append(
                    _Group(int(ts[d.start]), int(ts[d.end]), {f}, {d.detector}, abs(d.shift) / sd0)
                )
            buckets = pd.Series(values, index=ts // s.pelt.resample_s).groupby(level=0).mean()
            for d in pelt_changes(
                buckets.to_numpy(),
                sd0,
                penalty=s.pelt.penalty,
                min_size=s.pelt.min_size,
                min_z=s.pelt.min_z,
                field=f,
            ):
                at = int(buckets.index[d.start] * s.pelt.resample_s)
                groups.append(_Group(at, at, {f}, {"pelt"}, abs(d.shift) / sd0, [at]))
            long = frame[frame["ts"] > end_ts - s.drift.window_hours * HOUR]
            slope = drift_per_day(long["ts"].to_numpy(), clean_values(long, f))
            gradual[f] = _gradual(win, f, slope, s)
            if gradual[f]:
                z = abs(slope) * s.window_hours / 24 / sd0
                groups.append(_Group(int(ts[0]), int(ts[-1]), {f}, {"drift"}, z))

        window = np.column_stack([clean_values(win, f) for f in ALL_FIELDS])
        baseline = np.column_stack([clean_values(base, f) for f in ALL_FIELDS])
        for d in isolation_runs(
            window,
            baseline,
            ALL_FIELDS,
            contamination=s.isolation_forest.contamination,
            min_run=s.isolation_forest.min_run,
        ):
            seg = window[d.start : d.end + 1]
            z = max(
                abs(np.nanmean(seg[:, ALL_FIELDS.index(f)]) - stats[f][0]) / stats[f][1]
                for f in d.fields
            )
            groups.append(
                _Group(
                    int(ts[d.start]), int(ts[d.end]), set(d.fields), {"isolation_forest"}, float(z)
                )
            )

    events: list[Event] = []
    # Tiny detections are dropped first, so they can neither be reported nor stretch an event.
    changes = _merge([g for g in groups if g.z >= s.min_event_z], s.merge_gap_s)
    for g in changes:
        # §7.1: PELT gives the change-point location; EWMA/CUSUM only notice that a change
        # happened (an EWMA alarm can start early when the level was already slightly off).
        if g.pelt_at:
            g.start = min(g.pelt_at)
        drift = all(gradual.get(f, False) for f in g.fields if f in LEVEL_FIELDS) and (
            g.fields & set(LEVEL_FIELDS)
        )
        if drift:
            kind, cause = EventType.DRIFT, None
        else:
            kind = EventType.CHANGE_POINT
            cause = attribute(
                baseline_change(frame, g.start, g.end, baseline_s),
                sensor_fault=False,
                settings=attribution,
            )
        events.append(
            Event(
                type=kind,
                ts_start=g.start,
                ts_end=g.end,
                parameters=tuple(f for f in ALL_FIELDS if f in g.fields),
                magnitude=round(g.z, 1),
                severity=_severity(g.z, s),
                cause_category=DRIFT if drift else cause.category,
                cause_confidence=CauseConfidence.LOW if drift else cause.confidence,
                explanation=(
                    "A slow, steady change over several days, typical of sensor drift rather than "
                    "a real change in the water; check the calibration. This is a likely category, "
                    "not a certain diagnosis."
                    if drift
                    else cause.explanation
                ),
            )
        )

    # Sensor-fault events from the QC flags (§7.3: "flatline or impossible jumps in one channel").
    flags = win["quality_flag"].to_numpy(dtype=int)
    fault_groups: list[_Group] = []
    for f in ALL_FIELDS:
        for start, end in _runs(ts, (flags & ALWAYS_FAULT[f]) != 0):
            fault_groups.append(_Group(start, end, {f}))
        for start, end in _runs(ts, (flags & JUMP[f]) != 0):
            real = any(
                f in g.fields and start <= g.end + s.merge_gap_s and end >= g.start - s.merge_gap_s
                for g in changes
            )
            if not real:
                fault_groups.append(_Group(start, end, {f}))
    for g in _merge(fault_groups, s.merge_gap_s):
        cause = attribute(
            baseline_change(frame, g.start, g.end, baseline_s),
            sensor_fault=True,
            settings=attribution,
        )
        events.append(
            Event(
                type=EventType.FAULT,
                ts_start=g.start,
                ts_end=g.end,
                parameters=tuple(f for f in ALL_FIELDS if f in g.fields),
                severity="low",
                cause_category=cause.category,
                cause_confidence=cause.confidence,
                explanation=cause.explanation,
            )
        )
    return sorted(events, key=lambda e: e.ts_start)


def run_detection(
    conn: sqlite3.Connection,
    device_id: str,
    end_ts: int | None = None,
    *,
    settings: AnomalySettings | None = None,
    attribution: AttributionSettings | None = None,
) -> list[Event]:
    """Detect events for the window ending at `end_ts` (default: the latest reading) and store
    them, replacing what the previous run stored for the same window."""
    s = settings or load_anomaly_settings()
    a = attribution or load_attribution_settings()
    if end_ts is None:
        end_ts = conn.execute(
            "SELECT MAX(ts) FROM readings_clean WHERE device_id = ?", (device_id,)
        ).fetchone()[0]
        if end_ts is None:
            return []
    span_h = max(s.window_hours + s.baseline_hours, s.drift.window_hours, a.baseline_hours)
    frame = load_frame(conn, device_id, end_ts - int(span_h * HOUR), end_ts)
    events = detect(frame, end_ts, s, a)
    store.replace_events(conn, device_id, end_ts - int(s.window_hours * HOUR), events)
    conn.commit()
    return events


def main(argv: list[str] | None = None) -> None:
    """python -m backend.ml.anomaly.events --device jd-node-01 [--db PATH]"""
    import argparse
    import os

    from dotenv import load_dotenv

    from backend.genai.prompts import ist_text

    parser = argparse.ArgumentParser(description="Detect anomaly events (F11) for one device.")
    parser.add_argument("--device", default="jd-node-01")
    parser.add_argument("--db", help="SQLite file (default: DATABASE_URL from .env)")
    args = parser.parse_args(argv)
    if args.db is None:
        load_dotenv()
    conn = store.connect(args.db or store.sqlite_path_from_url(os.environ["DATABASE_URL"]))
    started = time.perf_counter()
    events = run_detection(conn, args.device)
    print(f"{len(events)} event(s) in the last window ({time.perf_counter() - started:.1f} s)")
    for e in events:
        print(
            f"- {ist_text(e.ts_start)} to {ist_text(e.ts_end)}  {e.type.value}  "
            f"{','.join(e.parameters)}  {e.severity}  {e.cause_category or '-'}"
        )
    conn.close()


if __name__ == "__main__":
    main()
