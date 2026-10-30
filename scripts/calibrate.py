"""Calibration command for the team (F04, blueprint §5.1: "recalibration done through a script").

Point format everywhere:  MV:REFERENCE  or  MV:REFERENCE:TEMP_C

Typical pH session (see HUMAN TASK HT-11 in architecture.md):
  1. Probe in buffer 4.01 for about 5 minutes; note the start and end time (epoch seconds).
  2. python -m scripts.calibrate window-stats --device jd-node-01 --column ph_mv --start S --end E
     -> mean millivolts (and SD = repeatability)
  3. Repeat for 6.86 and 9.18.
  4. python -m scripts.calibrate ph --device jd-node-01 --point MV1:4.01 --point MV2:6.86
         --point MV3:9.18 --temp-c 25 --operator "name"            (check the output)
  5. Run the same command again with --save.

Other commands: tds, turbidity (fits), validate (MAE/RMSE/R^2 on separate check samples).
The database comes from --db or DATABASE_URL in .env.
"""

from __future__ import annotations

import argparse
import json
import os
import time

from backend import store
from backend.calibration.history import calibration_for, save_calibration
from backend.calibration.metrics import mae, r_squared, repeatability_sd, rmse
from backend.calibration.ph import fit_ph, ph_from_mv
from backend.calibration.tds import fit_tds, tds_from_mv
from backend.calibration.turbidity import fit_turbidity, ntu_from_mv

# Columns of readings_raw that window-stats may summarise.
STATS_COLUMNS = ("ph_mv", "tds_mv", "turb_mv", "temp_c", "ph", "tds_ppm", "turb_rel")


def point(text: str) -> tuple[float, ...]:
    """argparse type for MV:REFERENCE[:TEMP_C]."""
    parts = text.split(":")
    try:
        values = tuple(float(p) for p in parts)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r}: every part must be a number") from None
    if len(values) not in (2, 3):
        raise argparse.ArgumentTypeError(f"{text!r}: use MV:REFERENCE or MV:REFERENCE:TEMP_C")
    return values


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="JAL-DRISHTI calibration (blueprint §5.1)")
    parser.add_argument("--db", help="SQLite file (default: DATABASE_URL from .env)")
    sub = parser.add_subparsers(dest="command", required=True)

    def fit_command(name: str, help_text: str) -> argparse.ArgumentParser:
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--device", required=True)
        p.add_argument("--point", type=point, action="append", required=True)
        p.add_argument("--operator", required=True, help="who did the measurement")
        p.add_argument("--save", action="store_true", help="store it in calibration_history")
        p.add_argument("--ts", type=int, help="calibration time, epoch s (default: now)")
        return p

    fit_command("ph", "fit pH from 2 or 3 buffers: --point MV:BUFFER_PH").add_argument(
        "--temp-c", type=float, required=True, help="buffer temperature during calibration"
    )
    fit_command("tds", "fit TDS correction: --point MV:REFERENCE_PPM:TEMP_C (2 or more)")
    fit_command("turbidity", "fit NTU curve: --point MV:REFERENCE_NTU (2 or more)")

    stats = sub.add_parser("window-stats", help="mean/SD of a raw column over a time window")
    stats.add_argument("--device", required=True)
    stats.add_argument("--column", choices=STATS_COLUMNS, required=True)
    stats.add_argument("--start", type=int, required=True)
    stats.add_argument("--end", type=int, required=True)

    val = sub.add_parser("validate", help="MAE / RMSE / R^2 of the current calibration")
    val.add_argument("--device", required=True)
    val.add_argument("--parameter", choices=("ph", "tds", "turbidity"), required=True)
    val.add_argument("--check", type=point, action="append", required=True)
    val.add_argument("--at", type=int, help="use the calibration in force at this time")
    return parser


def _print_fit(cal, predicted: list[float], reference: list[float]) -> None:
    print("coefficients:", json.dumps(cal.model_dump(), indent=2))
    for p, r in zip(predicted, reference, strict=True):
        print(f"  reference {r:g} -> calibrated {p:.4f} (error {p - r:+.4f})")
    print(
        f"fit on the calibration points: MAE={mae(predicted, reference):.4f} "
        f"RMSE={rmse(predicted, reference):.4f}"
    )
    print("for honest accuracy, run `validate` with separate check samples")


def main(argv: list[str] | None = None) -> None:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.db:
        db_path = args.db
    else:
        from dotenv import load_dotenv

        load_dotenv()
        db_path = store.sqlite_path_from_url(os.environ["DATABASE_URL"])
    conn = store.connect(db_path)

    if args.command in ("ph", "tds", "turbidity"):
        pts = args.point
        if args.command == "ph":
            if any(len(p) != 2 for p in pts):
                parser.error("pH points are MV:BUFFER_PH (temperature goes in --temp-c)")
            cal = fit_ph([(mv, ref) for mv, ref in pts], args.temp_c)
            predicted = [ph_from_mv(cal, mv, args.temp_c)[0] for mv, _ in pts]
            refs = [{"ph_mv": mv, "buffer_ph": ref, "temp_c": args.temp_c} for mv, ref in pts]
        elif args.command == "tds":
            if any(len(p) != 3 for p in pts):
                parser.error("TDS points are MV:REFERENCE_PPM:TEMP_C")
            cal = fit_tds([(mv, t, ref) for mv, ref, t in pts])
            predicted = [tds_from_mv(cal, mv, t)[0] for mv, _, t in pts]
            refs = [{"tds_mv": mv, "reference_ppm": ref, "temp_c": t} for mv, ref, t in pts]
        else:
            if any(len(p) != 2 for p in pts):
                parser.error("turbidity points are MV:REFERENCE_NTU")
            cal = fit_turbidity([(mv, ref) for mv, ref in pts])
            predicted = [ntu_from_mv(cal, mv)[0] for mv, _ in pts]
            refs = [{"turb_mv": mv, "reference_ntu": ref} for mv, ref in pts]
        _print_fit(cal, predicted, [p[1] for p in pts])
        if args.save:
            ts = args.ts if args.ts is not None else int(time.time())
            save_calibration(conn, args.device, cal, ts, refs, args.operator)
            print(f"saved: {args.command} calibration for {args.device} at ts={ts}")
        else:
            print("NOT saved (add --save to store it)")

    elif args.command == "window-stats":
        rows = conn.execute(
            f"SELECT {args.column} FROM readings_raw "  # column is from a fixed whitelist
            "WHERE device_id = ? AND ts BETWEEN ? AND ? ORDER BY ts",
            (args.device, args.start, args.end),
        ).fetchall()
        values = [r[0] for r in rows if r[0] is not None]
        if not values:
            print("no readings in that window")
            return
        mean = sum(values) / len(values)
        sd = f"{repeatability_sd(values):g}" if len(values) > 1 else "n/a"
        print(f"n={len(values)} mean={mean:g} sd={sd} min={min(values):g} max={max(values):g}")

    else:  # validate
        at = args.at if args.at is not None else int(time.time())
        cal = calibration_for(conn, args.device, args.parameter, at)
        if cal is None:
            parser.error("no turbidity curve exists for this device")
        predicted, reference = [], []
        for chk in args.check:
            mv, ref, temp = chk[0], chk[1], (chk[2] if len(chk) == 3 else None)
            if args.parameter == "ph":
                value = ph_from_mv(cal, mv, temp)[0]
            elif args.parameter == "tds":
                value = tds_from_mv(cal, mv, temp)[0]
            else:
                value = ntu_from_mv(cal, mv)[0]
            predicted.append(value)
            reference.append(ref)
            print(f"  reference {ref:g} -> calibrated {value:.4f} (error {value - ref:+.4f})")
        r2 = r_squared(predicted, reference)
        print(
            f"n={len(reference)} MAE={mae(predicted, reference):.4f} "
            f"RMSE={rmse(predicted, reference):.4f} "
            f"R^2={'undefined' if r2 is None else f'{r2:.4f}'} "
            f"(calibration fitted={cal.fitted})"
        )


if __name__ == "__main__":
    main()
