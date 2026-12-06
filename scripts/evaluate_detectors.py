"""Measure the F11 detectors on a device's REAL logs with injected events (blueprint §11).

    python -m scripts.evaluate_detectors --device jd-node-01 [--db PATH] [--seed 7] [--write]
    python -m scripts.evaluate_detectors --window-hours 4 --baseline-hours 2 --repeats 10

Every 24 h window that has a 24 h baseline before it is analysed once as it is (anything found
there is a real event or a false alarm) and once per kind (spike, step, drift) with one injected
event of a random size sign, field and time (fixed by --seed, so runs repeat exactly).
--write appends the table to docs/evaluation.md, and only for real data (project rules §8).

One logging session (S-37, D-139): the team cannot log for days, so --window-hours and
--baseline-hours shorten the windows for this evaluation only (the detectors in production keep
24 h against 24 h), and --repeats injects again at other random times on the same readings. The
output and the written table state the windows used.
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any

import numpy as np

from backend import store
from backend.ml.anomaly.events import HOUR, load_frame
from backend.ml.anomaly.inject import KINDS, evaluate_frame, write_results
from backend.ml.anomaly.settings import load_anomaly_settings
from backend.ml.attribution.rules import load_attribution_settings
from backend.qc.thresholds import load_thresholds

REPO_ROOT = Path(__file__).resolve().parent.parent
EVALUATION_PATH = REPO_ROOT / "docs" / "evaluation.md"


# An injected event starts at least 1 h after a window opens and 2 h before it ends (inject.py).
INJECTION_MARGIN_H = 3


def evaluation_settings(thresholds, window_hours: float | None, baseline_hours: float | None):
    """The anomaly settings, with shorter windows for this evaluation if asked. Raises ValueError
    when a window leaves no room for an injection or a baseline cannot hold enough readings."""
    settings = load_anomaly_settings(thresholds)
    update = {}
    if window_hours is not None:
        update["window_hours"] = window_hours
    if baseline_hours is not None:
        update["baseline_hours"] = baseline_hours
    settings = settings.model_copy(update=update)
    if settings.window_hours <= INJECTION_MARGIN_H:
        raise ValueError(
            f"a window must be longer than {INJECTION_MARGIN_H} h: an injected event starts 1 h "
            "after it opens and 2 h before it ends"
        )
    readings = settings.baseline_hours * HOUR / thresholds.gaps.expected_interval_s
    if readings < settings.min_baseline_readings:
        raise ValueError(
            f"a {settings.baseline_hours:g} h baseline holds about {readings:.0f} readings; the "
            f"detectors need {settings.min_baseline_readings}"
        )
    return settings


def evaluate_device(
    conn: sqlite3.Connection,
    device_id: str,
    seed: int = 7,
    window_hours: float | None = None,
    baseline_hours: float | None = None,
    repeats: int = 1,
) -> dict[str, Any] | None:
    """Totals over all usable windows, or None when there is less than window + baseline of data.
    With `repeats`, each window gets that many injections of each kind; the run without
    injections is counted once."""
    thresholds = load_thresholds()
    settings = evaluation_settings(thresholds, window_hours, baseline_hours)
    attribution = load_attribution_settings(thresholds)
    first, last = conn.execute(
        "SELECT MIN(ts), MAX(ts) FROM readings_clean WHERE device_id = ?", (device_id,)
    ).fetchone()
    need = int((settings.window_hours + settings.baseline_hours) * HOUR)
    if first is None or last - first < need - HOUR:
        return None
    step = int(settings.window_hours * HOUR)
    span = int(
        max(settings.window_hours + settings.baseline_hours, settings.drift.window_hours) * HOUR
    )
    rng = np.random.default_rng(seed)
    totals: dict[str, Any] = {"windows": 0, "clean_events": 0, "hours": 0.0}
    delays: dict[str, list[float]] = {k: [] for k in KINDS}
    end = last
    while end - first >= need - HOUR:
        frame = load_frame(conn, device_id, end - span, end)
        for repeat in range(repeats):
            r = evaluate_frame(frame, settings, attribution, thresholds, rng)
            if repeat == 0:  # the data without injections is the same each time
                totals["windows"] += 1
                totals["clean_events"] += r["clean_events"]
                totals["hours"] += r["hours"]
            for kind in KINDS:
                entry = totals.setdefault(kind, {"injected": 0, "detected": 0})
                entry["injected"] += r[kind]["injected"]
                entry["detected"] += r[kind]["detected"]
                if r[kind]["mean_delay_s"] is not None:
                    delays[kind].append(r[kind]["mean_delay_s"])
        end -= step
    for kind in KINDS:
        entry = totals[kind]
        entry["detection_rate"] = entry["detected"] / entry["injected"]
        entry["mean_delay_s"] = float(np.mean(delays[kind])) if delays[kind] else None
    totals["false_alarms_per_day"] = totals["clean_events"] / (totals["hours"] / 24)
    return totals


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="F11 detector evaluation on real logs (§11).")
    parser.add_argument("--device", default="jd-node-01")
    parser.add_argument("--db", help="SQLite file (default: DATABASE_URL from .env)")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--write", action="store_true", help="append to docs/evaluation.md")
    parser.add_argument("--window-hours", type=float, help="shorter windows for one session")
    parser.add_argument("--baseline-hours", type=float, help="shorter baseline for one session")
    parser.add_argument("--repeats", type=int, default=1, help="injections of each kind per window")
    parser.add_argument("--out", default=str(EVALUATION_PATH), help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if args.db is None:
        from dotenv import load_dotenv

        load_dotenv(REPO_ROOT / ".env")
    db_path = Path(args.db) if args.db else store.sqlite_path_from_url(os.environ["DATABASE_URL"])
    source = "synthetic" if "synthetic" in db_path.parts else "real"
    if args.write and source != "real":
        print("Refusing to write: docs/evaluation.md holds results on real logs only.")
        return 2

    thresholds = load_thresholds()
    try:
        settings = evaluation_settings(thresholds, args.window_hours, args.baseline_hours)
    except ValueError as exc:
        print(f"Cannot use these windows: {exc}.")
        return 2
    production = load_anomaly_settings(thresholds)
    shortened = (settings.window_hours, settings.baseline_hours) != (
        production.window_hours,
        production.baseline_hours,
    )
    windows = (
        f"{settings.window_hours:g} h windows against {settings.baseline_hours:g} h baselines "
        f"(the production setting, {production.window_hours:g} h against "
        f"{production.baseline_hours:g} h, needs more data)"
        if shortened
        else f"{settings.window_hours:g} h windows against {settings.baseline_hours:g} h baselines"
    )
    conn = store.connect(db_path)
    try:
        result = evaluate_device(
            conn,
            args.device,
            args.seed,
            settings.window_hours,
            settings.baseline_hours,
            args.repeats,
        )
    finally:
        conn.close()
    if result is None:
        print(
            f"Not enough data: the evaluation needs at least "
            f"{settings.window_hours + settings.baseline_hours:g} h of logs "
            f"({settings.window_hours:g} h window + {settings.baseline_hours:g} h baseline)."
        )
        return 1

    if source != "real":
        print("SYNTHETIC DATA: a pipeline check only, not a result.\n")
    print(f"{result['windows']} window(s), {result['hours']:g} h analysed, seed {args.seed}")
    print(f"{windows}; {args.repeats} repeats of the injections per window")
    print("kind    injected  detected  rate   mean delay")
    for kind in KINDS:
        r = result[kind]
        delay = "-" if r["mean_delay_s"] is None else f"{r['mean_delay_s'] / 60:.1f} min"
        print(
            f"{kind:7} {r['injected']:8} {r['detected']:9}  {100 * r['detection_rate']:4.0f} %  "
            f"{delay}"
        )
    print(
        f"without injections: {result['clean_events']} event(s), "
        f"{result['false_alarms_per_day']:.2f} per day (real events or false alarms)"
    )
    if args.write:
        description = (
            f"{args.device}, {result['hours']:g} h of real logs, seed {args.seed}; {windows}; "
            f"{args.repeats} repeats"
        )
        write_results(Path(args.out), result, source=source, description=description)
        print(f"appended to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
