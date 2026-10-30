"""Parsing of Firebase /readings records (F02).

Firebase keeps the exact field names of blueprint §4.1, because that is the interface with the
firmware. Everything after ingestion uses CLAUDE.md §6 names with units (P-4, decisions.md D-021).
This module is the ONE place where the two naming schemes meet:

    Firebase (§4.1)   ->  SQLite / Python (P-4)
    pH                ->  ph            (pH units)
    pH_mV             ->  ph_mv         (millivolts)
    TDS_ppm           ->  tds_ppm       (ppm)
    tds_mV            ->  tds_mv        (millivolts)
    temp_C            ->  temp_c        (degrees Celsius)
    turb_pct          ->  turb_rel      (relative turbidity, percent; NOT NTU)
    turb_mV           ->  turb_mv       (millivolts)
    q                 ->  quality_flag  (bit field, §3.2)

No value is scaled or rounded here; only the names change.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field, field_validator

# Keys under /readings/{device_id} are UTC epoch seconds written with exactly 10 digits, so that
# Firebase's string ordering of keys equals time ordering (true until the year 2286).
TS_KEY_DIGITS = 10
_TS_KEY = re.compile(rf"^[0-9]{{{TS_KEY_DIGITS}}}$")


@dataclass(frozen=True)
class RawReading:
    """One ingested reading with unit-named fields, as stored in readings_raw (P-3)."""

    device_id: str
    ts: int
    ph: float
    ph_mv: float
    tds_ppm: float
    tds_mv: float
    temp_c: float
    turb_rel: float
    turb_mv: float
    quality_flag: int


class FirebaseRecord(BaseModel):
    """The body of one /readings/{device_id}/{ts} node, exactly as blueprint §4.1 names it."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    pH: float
    pH_mV: float
    TDS_ppm: float
    tds_mV: float
    temp_C: float
    turb_pct: float
    turb_mV: float
    q: int = Field(ge=0)

    @field_validator("*", mode="before")
    @classmethod
    def _numbers_only(cls, value: object) -> object:
        # Pydantic would otherwise turn "6.4" or True into a number. A sensor value must
        # already be a number; anything else is a firmware bug and is rejected.
        if isinstance(value, str | bool):
            raise ValueError("must be a number")
        return value


def parse_ts_key(key: str) -> int:
    """Turn a /readings key into epoch seconds. Raises ValueError for anything but 10 digits."""
    if not _TS_KEY.match(key):
        raise ValueError(f"reading key {key!r} is not a {TS_KEY_DIGITS}-digit epoch timestamp")
    return int(key)


def format_ts_key(ts: int) -> str:
    """Epoch seconds as a /readings key (zero-padded to 10 digits)."""
    return f"{ts:0{TS_KEY_DIGITS}d}"


def parse_record(device_id: str, ts_key: str, data: dict) -> RawReading:
    """Validate one Firebase record and rename its fields (values unchanged)."""
    ts = parse_ts_key(ts_key)
    rec = FirebaseRecord.model_validate(data)
    return RawReading(
        device_id=device_id,
        ts=ts,
        ph=rec.pH,
        ph_mv=rec.pH_mV,
        tds_ppm=rec.TDS_ppm,
        tds_mv=rec.tds_mV,
        temp_c=rec.temp_C,
        turb_rel=rec.turb_pct,
        turb_mv=rec.turb_mV,
        quality_flag=rec.q,
    )
