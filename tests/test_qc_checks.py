"""Individual QC checks on crafted series (F05, blueprint §5.2). Each series is synthetic."""

import numpy as np
import pytest

from backend.qc.checks import flatline, hampel_spikes, out_of_range, rate_jumps
from backend.qc.thresholds import DEFAULT_PATH, load_thresholds

TH = load_thresholds()


def test_repository_thresholds_load_and_keep_blueprint_values():
    assert (TH.physical_range["ph"].min, TH.physical_range["ph"].max) == (0, 14)  # §5.2
    assert TH.physical_range["tds_ppm"].max == 5000  # §5.2
    assert (TH.physical_range["temp_c"].min, TH.physical_range["temp_c"].max) == (0, 50)  # §5.2
    assert 7 <= TH.hampel.window <= 11 and TH.hampel.n_sigma == 3.0  # §5.2
    assert TH.gaps.max_interpolate_s == 300  # §5.2 "under 5 minutes"


# --- physical range ---------------------------------------------------------


def test_out_of_range_boundaries_are_inside():
    flags = out_of_range(np.array([-0.1, 0.0, 7.0, 14.0, 14.1]), 0.0, 14.0)
    assert flags.tolist() == [True, False, False, False, True]


# --- Hampel spikes ----------------------------------------------------------


def _steady(n: int = 21, level: float = 7.0, noise: float = 0.02) -> np.ndarray:
    # deterministic small wiggle, like ADC noise: +noise, -noise, 0, ...
    pattern = np.array([noise, -noise, 0.0])
    return level + np.resize(pattern, n)


def test_single_spike_is_flagged_and_nothing_else():
    values = _steady()
    values[10] = 9.0
    flags = hampel_spikes(values, window=7, n_sigma=3.0, min_deviation=0.1)
    assert np.flatnonzero(flags).tolist() == [10]


def test_small_noise_is_not_a_spike():
    flags = hampel_spikes(_steady(), window=7, n_sigma=3.0, min_deviation=0.1)
    assert not flags.any()


def test_a_lasting_step_change_is_not_a_spike():
    """A real change in the water (e.g. salt added) must not be filtered away as a spike."""
    values = np.concatenate([np.full(15, 7.0), np.full(15, 8.0)])
    assert not hampel_spikes(values, window=7, n_sigma=3.0, min_deviation=0.1).any()


def test_perfectly_constant_series_has_no_spikes():
    assert not hampel_spikes(np.full(12, 300.0), window=7, n_sigma=3.0, min_deviation=10).any()


def test_spike_at_the_newest_reading_is_flagged():
    values = _steady(12)
    values[-1] = 9.0
    assert hampel_spikes(values, window=7, n_sigma=3.0, min_deviation=0.1)[-1]


# --- flatline ---------------------------------------------------------------


def test_flatline_flags_from_the_nth_identical_sample():
    values = np.concatenate([np.full(15, 0.0), _steady(5, level=50.0, noise=1.0)])
    flags = flatline(values, samples=10, max_sd=0.01)
    assert np.flatnonzero(flags).tolist() == list(range(9, 15))


def test_noisy_signal_is_not_a_flatline():
    assert not flatline(_steady(30), samples=10, max_sd=0.001).any()


def test_fewer_samples_than_the_window_is_not_a_flatline():
    assert not flatline(np.full(9, 0.0), samples=10, max_sd=0.01).any()


# --- rate of change ---------------------------------------------------------


def test_rate_of_change_flags_the_later_sample():
    ts = np.array([0, 60, 120])
    flags = rate_jumps(ts, np.array([7.0, 7.1, 7.9]), max_per_min=0.5)  # +0.8 in one minute
    assert flags.tolist() == [False, False, True]


def test_rate_uses_the_real_time_between_samples():
    ts = np.array([0, 120])  # same +0.8 over two minutes = 0.4 per minute
    assert not rate_jumps(ts, np.array([7.1, 7.9]), max_per_min=0.5).any()


@pytest.mark.parametrize("bad_window", [5, 8, 13])
def test_hampel_window_must_be_odd_and_within_blueprint_range(tmp_path, bad_window):
    text = DEFAULT_PATH.read_text(encoding="utf-8")
    path = tmp_path / "t.yaml"
    path.write_text(text.replace("window: 7", f"window: {bad_window}"), encoding="utf-8")
    with pytest.raises(ValueError):
        load_thresholds(path)
