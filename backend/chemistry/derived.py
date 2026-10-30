"""Derived chemistry (F06, blueprint §5.3). Every value is CALCULATED, never measured.

    EC (uS/cm)          = TDS / k                       k = single factor from config (P-11)
    Salinity (ppt)      = TDS / 1000                    coarse estimate
    DO saturation (mg/L): ln DO = -139.34411 + 1.575701e5/T - 6.642308e7/T^2
                                  + 1.243800e10/T^3 - 8.621949e11/T^4      (T in kelvin)

The DO formula is the Benson & Krause freshwater equation at 1 atm, in the form printed in §5.3
(the same form as APHA Standard Methods 4500-O). It gives the MAXIMUM oxygen water can hold at that
temperature, not the oxygen actually in it. There is no DO sensor (§1.3).

A value is only computed when its input is usable (decisions.md D-043):
* no EC or salinity when TDS is out of its physical range;
* no DO saturation when the temperature sensor failed or is out of range.
Missing values are left out, never filled in. Temperature-compensated pH is NOT derived here; it
is applied once, in calibration (P-5, D-027).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from backend.structured_result import DerivedName, DerivedValue
from backend.structured_result import QualityFlag as Q

# Benson & Krause, freshwater, 1 atm, blueprint §5.3: ln DO = sum(c_i / T^i), i = 0..4.
BENSON_KRAUSE = (-139.34411, 1.575701e5, -6.642308e7, 1.243800e10, -8.621949e11)
KELVIN_OFFSET = 273.15
# §5.3: salinity (ppt) = TDS (ppm) / 1000.
PPM_PER_PPT = 1000.0

TDS_UNUSABLE = Q.TDS_OUT_OF_RANGE
TEMP_UNUSABLE = Q.TEMP_SENSOR_ERROR | Q.TEMP_OUT_OF_RANGE


def ec_us_cm(tds_ppm: float, k: float) -> float:
    return tds_ppm / k


def salinity_ppt(tds_ppm: float) -> float:
    return tds_ppm / PPM_PER_PPT


def do_saturation_mg_l(temp_c: float) -> float:
    t = temp_c + KELVIN_OFFSET
    return math.exp(sum(c / t**i for i, c in enumerate(BENSON_KRAUSE)))


@dataclass(frozen=True)
class Chemistry:
    ec_us_cm: float | None
    salinity_ppt: float | None
    do_sat_mg_l: float | None


def derive_chemistry(tds_ppm: float, temp_c: float, quality_flag: int, k: float) -> Chemistry:
    """Derived values for one quality-checked reading (None where the input is unusable)."""
    tds_ok = not quality_flag & TDS_UNUSABLE
    temp_ok = not quality_flag & TEMP_UNUSABLE
    return Chemistry(
        ec_us_cm=ec_us_cm(tds_ppm, k) if tds_ok else None,
        salinity_ppt=salinity_ppt(tds_ppm) if tds_ok else None,
        do_sat_mg_l=do_saturation_mg_l(temp_c) if temp_ok else None,
    )


def derived_values(
    chem: Chemistry, temp_c: float, quality_flag: int, k: float
) -> list[DerivedValue]:
    """The structured-result entries (§8.2 input), each with its basis and limitation (§5.3)."""
    tds_note = ""
    if quality_flag & Q.TDS_UNCORRECTED:
        tds_note = " TDS is not yet calibrated against reference solutions: indicative only."
    out: list[DerivedValue] = []
    if chem.ec_us_cm is not None:
        out.append(
            DerivedValue(
                name=DerivedName.EC,
                value=chem.ec_us_cm,
                unit="uS/cm",
                basis=f"EC = TDS / k with k = {k:g} (blueprint §5.3; one shared factor, P-11)",
                limitation=(
                    "Derived, not measured: k depends on the mix of dissolved ions (natural waters "
                    "are often 0.55-0.75), and EC inherits every uncertainty of the TDS reading."
                    + tds_note
                ),
            )
        )
    if chem.salinity_ppt is not None:
        out.append(
            DerivedValue(
                name=DerivedName.SALINITY,
                value=chem.salinity_ppt,
                unit="ppt",
                basis="Salinity = TDS / 1000 (blueprint §5.3)",
                limitation="Rough estimate only, not a practical-salinity-scale value." + tds_note,
            )
        )
    if chem.do_sat_mg_l is not None:
        out.append(
            DerivedValue(
                name=DerivedName.DO_SATURATION,
                value=chem.do_sat_mg_l,
                unit="mg/L",
                basis=(
                    f"Benson-Krause equation, freshwater, 1 atm, at the measured {temp_c:g} C "
                    "(blueprint §5.3)"
                ),
                limitation=(
                    "Theoretical maximum (saturation) dissolved oxygen at this temperature, NOT a "
                    "measurement of the oxygen in the water. Altitude and dissolved salts lower it "
                    "slightly."
                ),
            )
        )
    return out
