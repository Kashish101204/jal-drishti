"""Synthetic event injection and detector scoring (F11; blueprint §7.6, §11 "Detector tests").

    real log  ->  inject a spike / step / drift  ->  QC again (the real F05 code)  ->  detect
              ->  compare with what was injected: detection rate, delay, false alarms

§7.6 allows synthetic events injected into REAL logs to test detectors, never for claimed
accuracy on their own. `write_results` therefore refuses anything but real data
(Project rules §8: docs/evaluation.md holds real results only).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from backend.calibration.apply import CalibratedReading
from backend.genai.prompts import IST
from backend.ml.anomaly.events import LEVEL_FIELDS, clean_values, detect
from backend.ml.anomaly.settings import AnomalySettings
from backend.ml.attribution.rules import AttributionSettings
from backend.qc.run import run_qc
from backend.qc.thresholds import Thresholds
from backend.structured_result import Event
from backend.structured_result import QualityFlag as Q

KINDS = ("spike", "step", "drift")
FIRMWARE_BITS = 0b111111  # bits 1-32 come from the firmware (§3.2); QC recomputes the rest
# Default injected sizes in baseline standard deviations (PROVISIONAL test design).
SIZES_SD = {"spike": 15.0, "step": 5.0, "drift": 10.0}
HOUR = 3600


@dataclass(frozen=True)
class Injected:
    kind: str
    field: str
    start_ts: int
    end_ts: int
    size: float  # field units: the spike height, the step, or the total drift


def inject(frame: pd.DataFrame, kind: str, field: str, start_ts: int, size: float):
    """A copy of `frame` with one event added, and the record of what was added."""
    df = frame.copy()
    ts = df["ts"].to_numpy()
    after = ts >= start_ts
    if not after.any():
        raise ValueError("start_ts is after the last reading")
    first = int(np.argmax(after))
    end_ts = int(ts[-1])
    if kind == "spike":
        df.loc[df.index[first], field] += size
        end_ts = int(ts[first])
    elif kind == "step":
        df.loc[after, field] += size
    elif kind == "drift":
        span = max(end_ts - start_ts, 1)
        df.loc[after, field] += size * (ts[after] - start_ts) / span
    else:
        raise ValueError(f"kind must be one of {KINDS}")
    return df, Injected(kind, field, int(ts[first]), end_ts, size)


def requalify(frame: pd.DataFrame, thresholds: Thresholds) -> pd.DataFrame:
    """Recompute the quality flags with the real QC code (F05), keeping the firmware bits."""
    readings = [
        CalibratedReading(
            device_id="injection",
            ts=int(r.ts),
            ph=float(r.ph),
            ph_mv=0.0,
            tds_ppm=float(r.tds_ppm),
            tds_mv=0.0,
            temp_c=float(r.temp_c),
            turb_rel=float(r.turb_rel),
            turb_mv=0.0,
            turb_ntu_est=None,
            turb_ntu_in_range=None,
            quality_flag=int(r.quality_flag) & FIRMWARE_BITS,
            ph_calibrated=True,
            ph_temp_compensated=True,
            tds_corrected=not int(r.quality_flag) & Q.TDS_UNCORRECTED,
            tds_temp_compensated=True,
            notes=(),
        )
        for r in frame.itertuples()
    ]
    df = frame.copy()
    df["quality_flag"] = run_qc(readings, thresholds)
    return df


def score(
    events: list[Event], injected: list[Injected], *, tolerance_s: int, hours_analysed: float
) -> dict[str, Any]:
    """Per kind: injected, detected, detection rate, mean delay (event start minus injection start,
    at least 0). Events matching no injection count as false alarms per day."""
    result: dict[str, Any] = {}
    matched: set[int] = set()
    delays: dict[str, list[float]] = {}
    for inj in injected:
        entry = result.setdefault(inj.kind, {"injected": 0, "detected": 0})
        entry["injected"] += 1
        hits = [
            i
            for i, e in enumerate(events)
            if inj.field in e.parameters
            and e.ts_end >= inj.start_ts - tolerance_s
            and e.ts_start <= inj.end_ts + tolerance_s
        ]
        if hits:
            entry["detected"] += 1
            first = min(hits, key=lambda i: events[i].ts_start)
            delays.setdefault(inj.kind, []).append(max(0, events[first].ts_start - inj.start_ts))
            matched |= set(hits)
    for kind, entry in result.items():
        entry["detection_rate"] = entry["detected"] / entry["injected"]
        entry["mean_delay_s"] = float(np.mean(delays[kind])) if kind in delays else None
    result["false_alarms_per_day"] = (len(events) - len(matched)) / (hours_analysed / 24)
    return result


def evaluate_frame(
    frame: pd.DataFrame,
    settings: AnomalySettings,
    attribution: AttributionSettings,
    thresholds: Thresholds,
    rng: np.random.Generator,
    *,
    kinds: tuple[str, ...] = KINDS,
    sizes_sd: dict[str, float] | None = None,
) -> dict[str, Any]:
    """One window: detect on the data as it is, then once per kind with one injected event."""
    sizes = sizes_sd or SIZES_SD
    end = int(frame["ts"].iloc[-1])
    window_h = settings.window_hours
    window_start = end - int(window_h * HOUR)
    base = frame[frame["ts"] <= window_start]
    clean_events = detect(requalify(frame, thresholds), end, settings, attribution)
    result: dict[str, Any] = {
        "clean_events": len(clean_events),
        "hours": window_h,
        "false_alarms_per_day": len(clean_events) / (window_h / 24),
    }
    candidates = frame["ts"][(frame["ts"] > window_start + HOUR) & (frame["ts"] < end - 2 * HOUR)]
    for kind in kinds:
        field = str(rng.choice(LEVEL_FIELDS))
        sd = max(float(np.nanstd(clean_values(base, field))), settings.min_sd[field])
        size = float(rng.choice([-1.0, 1.0])) * sizes[kind] * sd
        start = int(rng.choice(candidates.to_numpy()))
        injected_frame, record = inject(frame, kind, field, start, size)
        events = detect(requalify(injected_frame, thresholds), end, settings, attribution)
        kind_score = score(
            events, [record], tolerance_s=settings.merge_gap_s, hours_analysed=window_h
        )
        result[kind] = kind_score[kind]
    return result


def write_results(path: Path, results: dict[str, Any], *, source: str, description: str) -> None:
    """Append a results table to docs/evaluation.md. Real data only (project rules §8)."""
    if source != "real":
        raise ValueError("only results on real logs may be written to docs/evaluation.md")
    today = datetime.now(IST).strftime("%Y-%m-%d")
    lines = [
        "",
        f"### Detector evaluation, {today} ({description})",
        "",
        "| Injected event | Injected | Detected | Detection rate | Mean delay |",
        "|---|---|---|---|---|",
    ]
    for kind in KINDS:
        if kind in results and results[kind].get("injected"):
            r = results[kind]
            delay = "-" if r["mean_delay_s"] is None else f"{r['mean_delay_s'] / 60:.1f} min"
            lines.append(
                f"| {kind} | {r['injected']} | {r['detected']} | "
                f"{100 * r['detection_rate']:.0f} % | {delay} |"
            )
    lines.append("")
    lines.append(
        f"On the same data without injections the detectors reported {results['clean_events']} "
        f"event(s) in {results['hours']:g} h ({results['false_alarms_per_day']:.2f} per day). "
        "These are real events or false alarms; the team checks them against the field notes."
    )
    with open(path, "a", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
