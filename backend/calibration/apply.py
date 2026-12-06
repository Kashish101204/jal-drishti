"""Apply a device's calibration to one raw reading (F04, blueprint §2 pipeline step 2).

The firmware's own converted pH and TDS are ignored: the backend recomputes them from the raw
millivolts with the current calibration ("calibration lives in software", §1.2). Every output
says honestly what was and was not applied (flags + plain-language notes), so later stages (QC,
compliance, reports) can label values correctly (project rules §8).
"""

from __future__ import annotations

from dataclasses import dataclass

from backend.calibration.ph import PhCalibration, ph_from_mv
from backend.calibration.tds import TdsCalibration, tds_from_mv
from backend.calibration.turbidity import TurbidityCalibration, ntu_from_mv
from backend.ingest.records import RawReading
from backend.structured_result import QualityFlag

# DS18B20 measuring range (datasheet: -55 to +125 C). The library reports -127 C when the sensor is
# disconnected; such values are outside this range and never used for compensation.
DS18B20_MIN_C, DS18B20_MAX_C = -55.0, 125.0


@dataclass(frozen=True)
class CalibrationSet:
    """The calibrations that apply to one reading. turbidity=None means no NTU curve exists."""

    ph: PhCalibration
    tds: TdsCalibration
    turbidity: TurbidityCalibration | None


@dataclass(frozen=True)
class CalibratedReading:
    device_id: str
    ts: int
    ph: float
    ph_mv: float
    tds_ppm: float
    tds_mv: float
    temp_c: float
    turb_rel: float
    turb_mv: float
    turb_ntu_est: float | None  # None until a turbidity curve exists
    turb_ntu_in_range: bool | None  # None when there is no NTU value
    quality_flag: int
    ph_calibrated: bool  # False = blueprint initial equation
    ph_temp_compensated: bool
    tds_corrected: bool  # False = no reference fit yet; TDS indicative only (§3.3)
    tds_temp_compensated: bool
    notes: tuple[str, ...]


def usable_temp_c(temp_c: float, quality_flag: int) -> float | None:
    """The water temperature, if it can be trusted for compensation; otherwise None."""
    if quality_flag & QualityFlag.TEMP_SENSOR_ERROR:
        return None
    if not DS18B20_MIN_C <= temp_c <= DS18B20_MAX_C:
        return None
    return temp_c


def calibrate_reading(raw: RawReading, cals: CalibrationSet) -> CalibratedReading:
    notes: list[str] = []
    temp = usable_temp_c(raw.temp_c, raw.quality_flag)

    ph, ph_comp = ph_from_mv(cals.ph, raw.ph_mv, temp)
    if not cals.ph.fitted:
        notes.append("pH from the initial equation (not yet calibrated with buffers)")

    tds, tds_comp = tds_from_mv(cals.tds, raw.tds_mv, temp)
    if not cals.tds.fitted:
        notes.append("TDS correction not fitted to reference solutions: TDS is indicative only")

    if temp is None:
        notes.append("temperature unusable: pH and TDS are not temperature-compensated")

    ntu, in_range = None, None
    if cals.turbidity is not None:
        ntu, in_range = ntu_from_mv(cals.turbidity, raw.turb_mv)
        if not in_range:
            notes.append(
                f"turbidity outside the calibrated range "
                f"{cals.turbidity.valid_min_ntu:g}-{cals.turbidity.valid_max_ntu:g} NTU"
            )

    return CalibratedReading(
        device_id=raw.device_id,
        ts=raw.ts,
        ph=ph,
        ph_mv=raw.ph_mv,
        tds_ppm=tds,
        tds_mv=raw.tds_mv,
        temp_c=raw.temp_c,
        turb_rel=raw.turb_rel,
        turb_mv=raw.turb_mv,
        turb_ntu_est=ntu,
        turb_ntu_in_range=in_range,
        quality_flag=raw.quality_flag,
        ph_calibrated=cals.ph.fitted,
        ph_temp_compensated=ph_comp,
        tds_corrected=cals.tds.fitted,
        tds_temp_compensated=tds_comp,
        notes=tuple(notes),
    )
