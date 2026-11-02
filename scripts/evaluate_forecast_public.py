"""Evaluating the forecaster on public Indian river data (F14, blueprint §7.4, §7.6).

This project's node has too little data for §7.4's "several weeks", so the same pipeline is run on
hourly public readings from Indian river stations (decisions.md D-128). This shows how the pipeline
behaves on real water. It says NOTHING about this project's sensors or water, and no model trained
here is saved or used for forecasts.

    python -m scripts.fetch_public_sources                 # gets the dataset
    python -m scripts.evaluate_forecast_public             # prints the results
    python -m scripts.evaluate_forecast_public --write     # + docs/evaluation.md

Stations are chosen by the fixed rule in `select_stations`, written before any model was run, and
every chosen station is reported. Forecast targets: pH, and TDS estimated from conductivity. The
dataset has no turbidity (its notes describe `wtb` as a temperature baseline), so turbidity
forecasting is not tested here.
"""

from __future__ import annotations

import argparse
import sys
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from backend.chemistry.settings import chemistry_settings
from backend.ml.forecast.settings import ForecastSettings, load_forecast_settings
from backend.ml.forecast.train import (
    Evaluation,
    NotEnoughData,
    evaluate,
    evaluation_markdown,
    prepare_series,
)
from backend.qc.thresholds import Thresholds, load_thresholds

REPO_ROOT = Path(__file__).resolve().parents[1]
DATASET = REPO_ROOT / "data" / "public" / "datasets" / "kaggle_india_hourly" / "source.zip"
EVALUATION = REPO_ROOT / "docs" / "evaluation.md"
TIME_COLUMN = "cpcb_time"
IST_OFFSET_S = 19_800  # the dataset's times are taken to be Indian time (not documented)
STEP_S = 3600  # the dataset is hourly
STUCK_HOURS = 6  # PROVISIONAL: the same value this long is a stuck sensor (§5.2 flatline)
# PROVISIONAL selection rule, fixed before any model was run (D-128).
MIN_ROWS = 3000  # about 4 months of the 6
MAX_REPEAT = 0.10  # at most this share of hours equal to the hour before
N_STATIONS = 5
MAX_PER_STATE = 2  # so one region does not decide the result
LABELS = {"ph": "pH", "tds": "TDS estimated from conductivity (mg/L)"}
TARGET_COLUMN = {"ph": "ph", "tds": "ec"}
RANGE_KEY = {"ph": "ph", "tds": "tds_ppm"}


def read_stations(zip_path: Path) -> list[str]:
    """The station files in the zip (`STATE/ID.csv`), without the index file."""
    with zipfile.ZipFile(zip_path) as z:
        return sorted(n for n in z.namelist() if n.endswith(".csv") and "/" in n)


def load_station(zip_path: Path, member: str) -> pd.DataFrame:
    """pH and conductivity of one station, by UTC epoch seconds. Read as data only."""
    with zipfile.ZipFile(zip_path) as z, z.open(member) as f:
        frame = pd.read_csv(f, usecols=[TIME_COLUMN, "ph", "ec"])
    times = pd.to_datetime(frame[TIME_COLUMN], errors="coerce")
    frame = frame[times.notna()]
    epoch = (times[times.notna()] - pd.Timestamp("1970-01-01")).dt.total_seconds().astype("int64")
    out = frame[["ph", "ec"]].apply(pd.to_numeric, errors="coerce")
    out.index = (epoch - IST_OFFSET_S).to_numpy()
    return out.sort_index()


def _remove_stuck(values: pd.Series) -> pd.Series:
    run = (values != values.shift()).cumsum()
    length = values.groupby(run).transform("size")
    return values.mask(length >= STUCK_HOURS)


def series_for(frame: pd.DataFrame, target: str, thresholds: Thresholds) -> pd.Series:
    """One target, in project units, without impossible or stuck values (§5.2's range and flatline
    ideas; the Hampel and rate checks are set for one-minute data, so they are not applied)."""
    values = frame[TARGET_COLUMN[target]].astype(float)
    if target == "tds":
        values = values * chemistry_settings().ec_tds_factor
    limits = thresholds.physical_range[RANGE_KEY[target]]
    values = values.where((values >= limits.min) & (values <= limits.max))
    return _remove_stuck(values)


def select_stations(table: list[dict]) -> list[str]:
    """Longest records first; enough rows; no stuck pH or conductivity; a few per state."""
    usable = [
        r
        for r in table
        if r["rows"] >= MIN_ROWS and r["ph_repeat"] <= MAX_REPEAT and r["ec_repeat"] <= MAX_REPEAT
    ]
    chosen: list[str] = []
    per_state: dict[str, int] = {}
    for r in sorted(usable, key=lambda x: (-x["rows"], x["path"])):
        if per_state.get(r["state"], 0) < MAX_PER_STATE and len(chosen) < N_STATIONS:
            chosen.append(r["path"])
            per_state[r["state"]] = per_state.get(r["state"], 0) + 1
    return chosen


def station_table(zip_path: Path) -> list[dict]:
    rows = []
    for member in read_stations(zip_path):
        frame = load_station(zip_path, member)
        rows.append(
            {
                "path": member,
                "state": member.split("/")[0],
                "rows": len(frame),
                "ph_repeat": float((frame["ph"].diff() == 0).mean()),
                "ec_repeat": float((frame["ec"].diff() == 0).mean()),
            }
        )
    return rows


def station_names(zip_path: Path) -> dict[str, str]:
    with zipfile.ZipFile(zip_path) as z, z.open("stations.csv") as f:
        frame = pd.read_csv(f)
    return {str(r.station_id): str(r.station_name) for r in frame.itertuples()}


def hourly_settings(s: ForecastSettings) -> ForecastSettings:
    """The same pipeline and LSTM, with steps of one hour: 48 in and 6 out, §7.4's own example."""
    return s.model_copy(
        update={
            "step_s": STEP_S,
            "eval_stride_steps": 1,  # a test forecast every hour
            "holt_winters": s.holt_winters.model_copy(
                update={"season_steps": 24, "history_steps": 24 * 7}
            ),
        }
    )


def beats_summary(results: dict[str, dict[str, Evaluation | str]]) -> str:
    """Per target and horizon, at how many stations the LSTM beat each baseline's RMSE."""
    lines = [
        "| target | horizon | LSTM beat persistence | beat moving average | beat Holt-Winters |",
        "|---|---|---|---|---|",
    ]
    for target in LABELS:
        evals = [r[target] for r in results.values() if isinstance(r.get(target), Evaluation)]
        for h in sorted({x.horizon_h for e in evals for x in e.scores}):
            cells = []
            for base in ("persistence", "moving_average", "holt_winters"):
                wins = sum(e.score("lstm", h).rmse < e.score(base, h).rmse for e in evals)
                cells.append(f"{wins} of {len(evals)}")
            lines.append(f"| {LABELS[target]} | {h} h | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="F14 on public Indian river data.")
    parser.add_argument("--write", action="store_true", help="append to docs/evaluation.md")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if not DATASET.exists():
        print("Dataset missing: run python -m scripts.fetch_public_sources")
        return 1
    thresholds = load_thresholds()
    s = hourly_settings(load_forecast_settings(thresholds))
    names = station_names(DATASET)
    chosen = select_stations(station_table(DATASET))
    results: dict[str, dict[str, Evaluation | str]] = {}
    blocks = []
    for member in chosen:
        station = Path(member).stem
        title = f"{member[:-4]} ({names.get(station, 'name not listed')})"
        frame = load_station(DATASET, member)
        results[member] = {}
        for target in LABELS:
            raw = series_for(frame, target, thresholds)
            try:
                p = prepare_series(raw, station, target, s, thresholds.health_day_utc_offset_s)
                results[member][target] = evaluate(p, s)[0]
            except NotEnoughData as exc:
                results[member][target] = str(exc)
        blocks.append(evaluation_markdown(results[member], title, source="public", labels=LABELS))
    summary = beats_summary(results)
    notes = (
        "Public hourly data from Indian river stations (Kaggle `durvadongre/water-quality-india`, "
        "CC BY-SA 4.0, with CPCB-style station codes; not checked against CPCB). Prototyping only: "
        "it says nothing about this project's sensors or water. Stations were chosen by a rule "
        f"fixed before any model ran: at least {MIN_ROWS} rows, at most {MAX_REPEAT:.0%} repeated "
        f"hours, the {N_STATIONS} longest, at most {MAX_PER_STATE} per state. All are reported."
    )
    text = "\n\n".join([notes, summary, *blocks])
    print(text)
    if args.write:
        day = datetime.now(UTC).date()
        with open(EVALUATION, "a", encoding="utf-8", newline="\n") as f:
            f.write(f"\n## F14 forecasting on public Indian river data ({day})\n\n{text}\n")
        print(f"\nAppended to {EVALUATION}")
    return (
        0
        if np.any([isinstance(v, Evaluation) for r in results.values() for v in r.values()])
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
