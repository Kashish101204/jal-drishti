"""Synthetic event injection and detector scoring (F11, blueprint §7.6, §11). Written before the
code. The harness adds spikes, steps and drifts to (real) logs and measures detection rate, false
alarms and delay. Only results on REAL logs may go into docs/evaluation.md (project rules §8).
"""

import numpy as np
import pytest

from backend.ml.anomaly.inject import (
    Injected,
    evaluate_frame,
    inject,
    requalify,
    score,
    write_results,
)
from backend.qc.thresholds import load_thresholds
from backend.structured_result import Event, EventType, QualityFlag
from tests.test_anomaly_events import ATTRIBUTION, SETTINGS, end_of, series

HOUR = 3600


def test_inject_spike_step_and_drift():
    df = series()
    at = end_of(df) - 2 * HOUR
    spiked, s = inject(df, "spike", "tds_ppm", at, 80.0)
    assert (spiked["tds_ppm"] - df["tds_ppm"]).abs().sum() == pytest.approx(80.0)
    assert s == Injected("spike", "tds_ppm", at, at, 80.0)

    stepped, s = inject(df, "step", "ph", at, -0.5)
    diff = stepped["ph"] - df["ph"]
    assert diff[df["ts"] >= at].eq(-0.5).all() and diff[df["ts"] < at].eq(0).all()
    assert s.end_ts == end_of(df)

    drifted, _ = inject(df, "drift", "turb_rel", at, 4.0)
    added = (drifted["turb_rel"] - df["turb_rel"]).to_numpy()
    assert added[-1] == pytest.approx(4.0) and added[df["ts"].to_numpy() < at].max() == 0
    assert np.all(np.diff(added) >= -1e-12)  # a steady ramp


def test_requalify_runs_the_real_qc_on_injected_data():
    df = series()
    spiked, _ = inject(df, "spike", "tds_ppm", end_of(df) - HOUR, 200.0)
    flagged = requalify(spiked, load_thresholds())
    assert (flagged["quality_flag"] & int(QualityFlag.TDS_SPIKE)).sum() >= 1
    assert (
        requalify(df, load_thresholds())["quality_flag"] & int(QualityFlag.TDS_SPIKE)
    ).sum() == 0


def event(start, end, params, kind=EventType.CHANGE_POINT):
    return Event(type=kind, ts_start=start, ts_end=end, parameters=params)


def test_score_counts_detections_false_alarms_and_delay():
    injected = [
        Injected("step", "tds_ppm", 1000, 5000, 50.0),
        Injected("step", "ph", 20_000, 30_000, -0.5),
    ]
    events = [
        event(1300, 5000, ("tds_ppm",)),  # finds the TDS step 300 s late
        event(40_000, 41_000, ("turb_rel",)),  # matches nothing: a false alarm
    ]
    result = score(events, injected, tolerance_s=900, hours_analysed=24)
    assert result["step"]["injected"] == 2 and result["step"]["detected"] == 1
    assert result["step"]["detection_rate"] == pytest.approx(0.5)
    assert result["step"]["mean_delay_s"] == pytest.approx(300)
    assert result["false_alarms_per_day"] == pytest.approx(1.0)


def test_a_detection_in_the_wrong_parameter_does_not_count():
    injected = [Injected("step", "ph", 1000, 5000, -0.5)]
    result = score([event(1000, 5000, ("tds_ppm",))], injected, tolerance_s=900, hours_analysed=24)
    assert result["step"]["detected"] == 0


def test_evaluate_frame_finds_an_injected_step_in_normal_data():
    rng = np.random.default_rng(1)
    result = evaluate_frame(
        series(), SETTINGS, ATTRIBUTION, load_thresholds(), rng, kinds=("step",)
    )
    assert result["step"]["injected"] == 1 and result["step"]["detected"] == 1
    assert result["clean_events"] == 0  # nothing found before injecting


def test_only_real_results_are_written(tmp_path):
    target = tmp_path / "evaluation.md"
    with pytest.raises(ValueError, match="real"):
        write_results(target, {"step": {}}, source="synthetic", description="demo")
    assert not target.exists()
    write_results(
        target,
        {
            "false_alarms_per_day": 0.5,
            "clean_events": 1,
            "hours": 48,
            "step": {"injected": 4, "detected": 3, "detection_rate": 0.75, "mean_delay_s": 420.0},
        },
        source="real",
        description="jd-node-01, 2 days",
    )
    text = target.read_text(encoding="utf-8")
    assert "jd-node-01, 2 days" in text and "| step | 4 | 3 | 75 % | 7.0 min |" in text


# --- the command-line evaluation over a device's logs ------------------------------------------


def test_evaluate_device_over_stored_logs_and_refuse_synthetic_writes(tmp_path, capsys):
    from backend import store
    from scripts.evaluate_detectors import evaluate_device, main
    from tests.test_anomaly_events import store_series

    folder = tmp_path / "synthetic"
    folder.mkdir()
    db = folder / "logs.sqlite"
    conn = store.connect(db)
    store_series(conn, series(hours=49))
    result = evaluate_device(conn, "jd-node-01", seed=3)
    assert result["windows"] == 1 and result["clean_events"] == 0
    assert all(result[k]["injected"] == 1 for k in ("spike", "step", "drift"))
    conn.close()

    target = tmp_path / "evaluation.md"
    code = main(["--db", str(db), "--device", "jd-node-01", "--write", "--out", str(target)])
    assert code == 2 and not target.exists()  # SYNTHETIC data is never written as a result
    assert "real" in capsys.readouterr().out


def test_too_little_data_is_reported(tmp_path, capsys):
    from backend import store
    from scripts.evaluate_detectors import main
    from tests.test_anomaly_events import store_series

    db = tmp_path / "short.sqlite"
    conn = store.connect(db)
    store_series(conn, series(hours=10))
    conn.close()
    assert main(["--db", str(db), "--device", "jd-node-01"]) == 1
    assert "at least" in capsys.readouterr().out


# --- one logging session (S-37, D-139: the team cannot log for days) ------------------------------


def _session_db(path, hours):
    from backend import store
    from tests.test_anomaly_events import store_series

    conn = store.connect(path)
    store_series(conn, series(hours=hours))
    return conn


def test_one_session_can_be_evaluated_with_shorter_windows(tmp_path):
    """Windows that fit one session; repeats inject again on the same readings, while the run
    without injections is counted once."""
    from backend.ml.anomaly.inject import KINDS
    from scripts.evaluate_detectors import evaluate_device

    conn = _session_db(tmp_path / "s.sqlite", hours=7)
    one = evaluate_device(conn, "jd-node-01", seed=3, window_hours=4, baseline_hours=2)
    five = evaluate_device(conn, "jd-node-01", seed=3, window_hours=4, baseline_hours=2, repeats=5)
    conn.close()
    assert one["windows"] == 1 and one["hours"] == 4
    assert all(one[k]["injected"] == 1 for k in KINDS)
    assert all(five[k]["injected"] == 5 for k in KINDS)
    assert five["hours"] == one["hours"] and five["clean_events"] == one["clean_events"]


@pytest.mark.parametrize("window,baseline", [(3, 2), (4, 1)])
def test_windows_too_short_for_injection_or_baseline_are_refused(tmp_path, window, baseline):
    """An injected event starts 1 h after a window opens and 2 h before it ends, so a window must
    be over 3 h; a baseline must hold `min_baseline_readings` readings (120 at one a minute)."""
    from scripts.evaluate_detectors import evaluate_device

    conn = _session_db(tmp_path / "s.sqlite", hours=7)
    with pytest.raises(ValueError):
        evaluate_device(conn, "jd-node-01", window_hours=window, baseline_hours=baseline)
    conn.close()


def test_results_with_shorter_windows_say_so(tmp_path, capsys):
    from scripts.evaluate_detectors import main

    db = tmp_path / "session.sqlite"
    _session_db(db, hours=7).close()
    target = tmp_path / "evaluation.md"
    args = ["--db", str(db), "--window-hours", "4", "--baseline-hours", "2", "--repeats", "3"]
    assert main([*args, "--write", "--out", str(target)]) == 0
    shown = capsys.readouterr().out + target.read_text(encoding="utf-8")
    assert "4 h windows against 2 h baselines" in shown
    assert "24 h against 24 h" in shown and "3 repeats" in shown


def test_too_short_windows_give_a_clear_message(tmp_path, capsys):
    from scripts.evaluate_detectors import main

    db = tmp_path / "session.sqlite"
    _session_db(db, hours=7).close()
    assert main(["--db", str(db), "--window-hours", "3", "--baseline-hours", "2"]) == 2
    assert "longer than 3 h" in capsys.readouterr().out
