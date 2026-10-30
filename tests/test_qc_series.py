"""Gaps, short-gap interpolation and spike replacement (F05, §5.2; on demand only, P-10)."""

import numpy as np
import pytest

from backend.qc.series import Gap, fill_short_gaps, find_gaps, replace_spikes

TS = np.array([0, 60, 120, 300, 360, 2000])  # a 3-minute gap and a 27-minute gap
VALUES = np.array([7.0, 7.0, 7.0, 7.6, 7.6, 7.6])


def test_find_gaps_marks_short_and_long():
    gaps = find_gaps(TS, expected_interval_s=60, gap_factor=1.5, max_interpolate_s=300)
    assert gaps == [
        Gap(start_ts=120, end_ts=300, duration_s=180, short=True),
        Gap(start_ts=360, end_ts=2000, duration_s=1640, short=False),
    ]


def test_regular_series_has_no_gaps():
    assert find_gaps(np.arange(0, 600, 60), 60, 1.5, 300) == []


def test_only_short_gaps_are_filled_and_filled_points_are_marked():
    ts, values, filled = fill_short_gaps(
        TS, VALUES, expected_interval_s=60, gap_factor=1.5, max_interpolate_s=300
    )
    # 120 -> 300 is filled at 180 and 240 by a straight line from 7.0 to 7.6
    assert ts.tolist() == [0, 60, 120, 180, 240, 300, 360, 2000]
    assert values[3:5] == pytest.approx([7.2, 7.4])
    assert filled.tolist() == [False, False, False, True, True, False, False, False]
    # the 27-minute gap stays empty: never filled (§5.2)


def test_fill_does_not_change_measured_values():
    ts, values, filled = fill_short_gaps(TS, VALUES, 60, 1.5, 300)
    assert values[~filled].tolist() == VALUES.tolist()


def test_replace_spikes_uses_the_local_median_and_marks_it():
    values = np.array([7.0, 7.02, 6.98, 9.0, 7.01, 6.99, 7.0])
    spikes = np.array([False, False, False, True, False, False, False])
    out, replaced = replace_spikes(values, spikes, window=7)
    assert out[3] == pytest.approx(7.0)  # median of the window
    assert replaced.tolist() == spikes.tolist()
    assert out[~replaced].tolist() == values[~replaced].tolist()
