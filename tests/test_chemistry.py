"""Derived chemistry tests (F06, blueprint §5.3; one EC<->TDS factor per P-11, D-041)."""

import pytest

from backend.calibration.tds import tds_polynomial_ppm
from backend.chemistry.derived import (
    derive_chemistry,
    derived_values,
    do_saturation_mg_l,
    ec_us_cm,
    salinity_ppt,
)
from backend.chemistry.settings import DEFAULT_PATH, chemistry_settings, load_chemistry_settings
from backend.structured_result import DerivedName
from backend.structured_result import QualityFlag as Q

approx = pytest.approx
K = chemistry_settings().ec_tds_factor


# --- the single factor (P-11) ------------------------------------------------


def test_factor_is_defined_once_and_used_by_the_tds_polynomial_too():
    assert K == 0.5  # P-11: NaCl scale
    # §3.3 polynomial at 1.000 V, 25 C, times the SAME factor
    assert tds_polynomial_ppm(1000.0, 25.0)[0] == approx((133.42 - 255.86 + 857.39) * K)


@pytest.mark.parametrize("bad", ["0", "1.5", "-0.5"])
def test_factor_must_be_between_0_and_1(tmp_path, bad):
    text = DEFAULT_PATH.read_text(encoding="utf-8").replace(
        "ec_tds_factor: 0.5", f"ec_tds_factor: {bad}"
    )
    path = tmp_path / "chem.yaml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ValueError):
        load_chemistry_settings(path)


# --- EC and salinity (§5.3) -------------------------------------------------


def test_ec_and_salinity_known_values():
    assert ec_us_cm(920.0, K) == approx(1840.0)  # 920 / 0.5
    assert salinity_ppt(920.0) == approx(0.92)  # 920 / 1000


# --- DO saturation, Benson-Krause (§5.3) ------------------------------------

# Freshwater, 1 atm. Reference: APHA Standard Methods 4500-O, Table 4500-O:I (mg/L).
# Recalled values; the team checks them against the printed table (HT-17).
DO_TABLE = {
    0: 14.621,
    5: 12.770,
    10: 11.288,
    15: 10.084,
    20: 9.092,
    25: 8.263,
    30: 7.559,
    35: 6.950,
    40: 6.412,
}


@pytest.mark.parametrize("temp_c, expected", sorted(DO_TABLE.items()))
def test_do_saturation_matches_published_table(temp_c, expected):
    assert do_saturation_mg_l(float(temp_c)) == approx(expected, abs=0.002)


def test_do_saturation_at_29c_matches_blueprint_note():
    """§5.3 note: 'Benson-Krause at 29 C evaluates to about 7.69 mg/L with the form above'."""
    assert do_saturation_mg_l(29.0) == approx(7.69, abs=0.005)


def test_do_saturation_falls_as_water_warms():
    values = [do_saturation_mg_l(float(t)) for t in range(0, 41)]
    assert all(a > b for a, b in zip(values, values[1:], strict=False))


# --- only computed from usable inputs ---------------------------------------


def test_normal_reading_gives_all_three():
    chem = derive_chemistry(tds_ppm=920.0, temp_c=29.0, quality_flag=0, k=K)
    assert (chem.ec_us_cm, chem.salinity_ppt) == (approx(1840.0), approx(0.92))
    assert chem.do_sat_mg_l == approx(7.69, abs=0.005)


@pytest.mark.parametrize("flag", [Q.TEMP_SENSOR_ERROR, Q.TEMP_OUT_OF_RANGE])
def test_no_do_saturation_from_an_unusable_temperature(flag):
    chem = derive_chemistry(tds_ppm=300.0, temp_c=-127.0, quality_flag=int(flag), k=K)
    assert chem.do_sat_mg_l is None
    assert chem.ec_us_cm == approx(600.0)  # TDS is still fine


def test_no_ec_or_salinity_from_an_out_of_range_tds():
    chem = derive_chemistry(tds_ppm=-12.0, temp_c=25.0, quality_flag=int(Q.TDS_OUT_OF_RANGE), k=K)
    assert (chem.ec_us_cm, chem.salinity_ppt) == (None, None)
    assert chem.do_sat_mg_l is not None


def test_uncorrected_tds_still_gives_values():
    """Indicative, but shown: the limitation text carries the warning instead."""
    chem = derive_chemistry(tds_ppm=300.0, temp_c=25.0, quality_flag=int(Q.TDS_UNCORRECTED), k=K)
    assert chem.ec_us_cm == approx(600.0)


# --- basis and limitation travel with every value ---------------------------


def test_every_derived_value_has_basis_and_limitation():
    chem = derive_chemistry(tds_ppm=920.0, temp_c=29.0, quality_flag=0, k=K)
    values = derived_values(chem, temp_c=29.0, quality_flag=0, k=K)
    assert {v.name for v in values} == {
        DerivedName.EC,
        DerivedName.SALINITY,
        DerivedName.DO_SATURATION,
    }
    assert all(v.basis and v.limitation for v in values)
    do = next(v for v in values if v.name == DerivedName.DO_SATURATION)
    assert "NOT a measurement" in do.limitation  # §5.3: theoretical maximum, not measured DO
    ec = next(v for v in values if v.name == DerivedName.EC)
    assert "k = 0.5" in ec.basis and "not measured" in ec.limitation


def test_uncorrected_tds_warning_reaches_ec_and_salinity_text():
    flag = int(Q.TDS_UNCORRECTED)
    chem = derive_chemistry(tds_ppm=300.0, temp_c=25.0, quality_flag=flag, k=K)
    values = derived_values(chem, temp_c=25.0, quality_flag=flag, k=K)
    for v in values:
        if v.name in (DerivedName.EC, DerivedName.SALINITY):
            assert "indicative only" in v.limitation


def test_missing_values_are_left_out_not_invented():
    chem = derive_chemistry(
        tds_ppm=300.0, temp_c=-127.0, quality_flag=int(Q.TEMP_SENSOR_ERROR), k=K
    )
    names = {
        v.name
        for v in derived_values(chem, temp_c=-127.0, quality_flag=int(Q.TEMP_SENSOR_ERROR), k=K)
    }
    assert DerivedName.DO_SATURATION not in names


def test_no_temperature_compensated_ph_is_derived():
    """P-5 (D-027): pH is compensated once, in calibration; F06 does not add a second pH."""
    chem = derive_chemistry(tds_ppm=300.0, temp_c=25.0, quality_flag=0, k=K)
    names = {v.name for v in derived_values(chem, temp_c=25.0, quality_flag=0, k=K)}
    assert DerivedName.PH_TEMP_COMPENSATED not in names
