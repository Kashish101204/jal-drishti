"""Calibration history: storing calibrations and choosing the one that applies (F04, §4.2, §5.1).

Every fitted calibration is a row in calibration_history (device_id, parameter, ts, coefficients,
reference_values, operator). Nothing is ever overwritten, so the full history is kept.

Which calibration applies to a reading taken at time t (decisions.md D-029)?
1. the latest calibration made at or before t;
2. if there is none (the reading is older than the first calibration), the FIRST calibration,
   because a real fit is better than the rough initial equation, and this is exactly why raw
   millivolts are uploaded (§1.2);
3. if the device has never been calibrated: the initial values (pH equation of §5.1, TDS k=1,
   offset=0, no turbidity curve).
"""

from __future__ import annotations

import json
import sqlite3
from typing import Annotated

from pydantic import Field, TypeAdapter

from backend.calibration.apply import CalibrationSet
from backend.calibration.ph import PhCalibration, initial_ph_calibration
from backend.calibration.tds import TdsCalibration, initial_tds_calibration
from backend.calibration.turbidity import TurbidityCalibration

AnyCalibration = Annotated[
    PhCalibration | TdsCalibration | TurbidityCalibration, Field(discriminator="kind")
]
_ADAPTER: TypeAdapter[AnyCalibration] = TypeAdapter(AnyCalibration)

# Parameter names used in calibration_history.parameter (same as the structured result).
PARAMETERS = ("ph", "tds", "turbidity")


def save_calibration(
    conn: sqlite3.Connection,
    device_id: str,
    calibration: PhCalibration | TdsCalibration | TurbidityCalibration,
    ts: int,
    reference_values: list[dict],
    operator: str,
) -> None:
    """Append one fitted calibration to the history and commit."""
    if not calibration.fitted:
        raise ValueError("only fitted calibrations are saved; initial values are built in")
    conn.execute(
        "INSERT INTO calibration_history "
        "(device_id, parameter, ts, coefficients, reference_values, operator) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (
            device_id,
            calibration.kind,
            ts,
            calibration.model_dump_json(),
            json.dumps(reference_values),
            operator,
        ),
    )
    conn.commit()


def calibration_for(conn: sqlite3.Connection, device_id: str, parameter: str, at_ts: int):
    """The calibration that applies to a reading of `parameter` taken at `at_ts` (rules above)."""
    if parameter not in PARAMETERS:
        raise ValueError(f"unknown parameter {parameter!r}")
    row = conn.execute(
        "SELECT coefficients FROM calibration_history "
        "WHERE device_id = ? AND parameter = ? AND ts <= ? ORDER BY ts DESC LIMIT 1",
        (device_id, parameter, at_ts),
    ).fetchone()
    if row is None:  # rule 2: older than every calibration -> use the first one
        row = conn.execute(
            "SELECT coefficients FROM calibration_history "
            "WHERE device_id = ? AND parameter = ? ORDER BY ts ASC LIMIT 1",
            (device_id, parameter),
        ).fetchone()
    if row is not None:
        return _ADAPTER.validate_json(row[0])
    # rule 3: never calibrated
    return {"ph": initial_ph_calibration(), "tds": initial_tds_calibration(), "turbidity": None}[
        parameter
    ]


def calibration_set_for(conn: sqlite3.Connection, device_id: str, at_ts: int) -> CalibrationSet:
    return CalibrationSet(
        ph=calibration_for(conn, device_id, "ph", at_ts),
        tds=calibration_for(conn, device_id, "tds", at_ts),
        turbidity=calibration_for(conn, device_id, "turbidity", at_ts),
    )
