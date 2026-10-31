"""The F11 detectors on crafted series (blueprint §7.1). Written before the code.

Noise is bounded and deterministic (an alternating pattern of +-0.5 SD), so the "no alarm on normal
data" tests cannot fail by chance. The real false-alarm rate on real logs is measured with the
injection harness (scripts/evaluate_detectors.py), not here.
"""

import numpy as np
import pytest

from backend.ml.anomaly.detectors import (
    cusum_alarms,
    drift_per_day,
    ewma_alarms,
    isolation_runs,
    pelt_changes,
)

SD = 0.02  # pH noise level used throughout
N = 600


def noise(n: int, sd: float = SD) -> np.ndarray:
    """Bounded noise: 0.5 SD in a fixed +, +, -, - pattern (mean 0)."""
    return 0.5 * sd * np.resize([1.0, 1.0, -1.0, -1.0], n)


def flat(level: float = 7.0, n: int = N) -> np.ndarray:
    return level + noise(n)


def step(at: int, size: float, level: float = 7.0, n: int = N) -> np.ndarray:
    values = flat(level, n)
    values[at:] += size
    return values


# --- EWMA control chart (§7.1: lambda 0.1-0.3, alarm at 3 sigma limits) --------------------------


def test_ewma_is_quiet_on_normal_data():
    assert ewma_alarms(flat(), 7.0, SD, lam=0.2, L=3.0, field="ph") == []


def test_ewma_finds_a_slow_shift_of_the_mean():
    (d,) = ewma_alarms(step(300, 2 * SD), 7.0, SD, lam=0.2, L=3.0, field="ph")
    assert d.detector == "ewma" and d.fields == ("ph",)
    assert 300 <= d.start <= 320  # found within about 20 readings of a 2 SD shift
    assert d.shift == pytest.approx(2 * SD, abs=SD / 2)


def test_ewma_skips_missing_values():
    values = step(300, 2 * SD)
    values[310:315] = np.nan  # fault-flagged readings are removed before detection
    assert len(ewma_alarms(values, 7.0, SD, lam=0.2, L=3.0, field="ph")) == 1


# --- CUSUM (§7.1: small persistent level change) --------------------------------------------------


def test_cusum_is_quiet_on_normal_data():
    assert cusum_alarms(flat(), 7.0, SD, k=0.5, h=8.0, field="ph") == []


def test_cusum_finds_a_small_persistent_change():
    alarms = cusum_alarms(step(300, -1 * SD), 7.0, SD, k=0.5, h=8.0, field="ph")
    assert alarms and alarms[0].start >= 295 and alarms[0].end <= 330
    assert alarms[0].shift < 0  # a fall


def test_cusum_ignores_a_change_below_k():
    assert cusum_alarms(step(300, 0.3 * SD), 7.0, SD, k=0.5, h=8.0, field="ph") == []


# --- PELT (ruptures, §7.1: offline change-point locations) ----------------------------------------


def test_pelt_locates_a_step():
    (d,) = pelt_changes(
        step(150, 10 * SD, n=300), SD, penalty=10.0, min_size=3, min_z=3.0, field="ph"
    )
    assert d.detector == "pelt" and abs(d.start - 150) <= 2
    assert d.shift == pytest.approx(10 * SD, abs=SD)


def test_pelt_finds_nothing_in_normal_data():
    assert pelt_changes(flat(n=300), SD, penalty=10.0, min_size=3, min_z=3.0, field="ph") == []


def test_pelt_ignores_a_change_smaller_than_min_z():
    values = step(150, 1 * SD, n=300)
    assert pelt_changes(values, SD, penalty=10.0, min_size=3, min_z=3.0, field="ph") == []


# --- Isolation Forest (§7.1: unusual combinations, e.g. high TDS with low pH) -----------------


def wavy(n: int, sd: float, phase: float) -> np.ndarray:
    """Bounded noise with many distinct values (Isolation Forest needs varied data)."""
    return 0.5 * sd * np.sin(np.arange(n) * 1.3 + phase)


def combos(n: int, ph: float = 7.0, tds: float = 300.0) -> np.ndarray:
    return np.column_stack(
        [ph + wavy(n, SD, 0), tds + wavy(n, 5.0, 1), 1.0 + wavy(n, 0.2, 2), 25 + wavy(n, 0.1, 3)]
    )


FIELDS = ("ph", "tds_ppm", "turb_rel", "temp_c")


def test_isolation_forest_finds_an_unusual_combination():
    window = combos(200)
    window[100:106, 0] = 6.6  # low pH ...
    window[100:106, 1] = 420.0  # ... with high TDS
    runs = isolation_runs(window, combos(400), FIELDS, contamination=0.01, min_run=3)
    assert len(runs) == 1
    d = runs[0]
    assert d.detector == "isolation_forest" and 98 <= d.start <= 100 and 105 <= d.end <= 107
    assert set(d.fields) == {"ph", "tds_ppm"}  # the parameters that are far from the baseline


def test_isolation_forest_needs_a_run_not_a_single_point():
    window = combos(200)
    window[100, 0] = 6.6
    assert isolation_runs(window, combos(400), FIELDS, contamination=0.01, min_run=3) == []


# --- drift (§7.1: gradual sensor drift vs real change) ---------------------------------------


def test_drift_rate_per_day():
    ts = np.arange(0, 72 * 3600, 60)
    values = 7.0 + 0.3 * ts / 86_400 + noise(len(ts))
    assert drift_per_day(ts, values) == pytest.approx(0.3, abs=0.01)
    assert abs(drift_per_day(ts, flat(n=len(ts)))) < 0.01


def test_drift_rate_ignores_missing_values_and_needs_data():
    ts = np.arange(0, 3600 * 10, 60).astype(float)
    values = 7.0 + 0.5 * ts / 86_400
    values[::2] = np.nan
    assert drift_per_day(ts, values) == pytest.approx(0.5, abs=1e-6)
    assert drift_per_day(ts[:1], values[:1]) is None
