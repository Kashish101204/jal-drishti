"""Alert rules: severity, confirmation, cooldown, escalation, hysteresis, recovery (F10, §9.3).

Written before the code (project rules §5: alert cooldown and hysteresis are deterministic modules).
Uses the real config/thresholds.yaml values: CRITICAL needs 2 consecutive readings or a
corroborating parameter, WARNING needs 30 min of PERMISSIBLE_ONLY, cooldown 6 h, clearing needs
30 min back inside the limit with a margin (pH 6.6-8.4, TDS <= 475).
"""

import pytest

from backend import store
from backend.alerts.log import log_alert
from backend.alerts.rules import Severity, evaluate
from backend.alerts.settings import load_alert_settings
from backend.qc.thresholds import load_thresholds
from backend.structured_result import QualityFlag
from tests.alert_helpers import DEVICE, LIMITS, STEP, T0, add, run

THRESHOLDS = load_thresholds()
SETTINGS = load_alert_settings(THRESHOLDS)


@pytest.fixture
def conn():
    connection = store.connect(":memory:")
    yield connection
    connection.close()


def decide(conn, now_ts):
    return evaluate(conn, DEVICE, now_ts, settings=SETTINGS, thresholds=THRESHOLDS, limits=LIMITS)


def rules(decisions):
    return {(d.rule_id, d.severity) for d in decisions}


def sent(conn, decision, ts):
    """Record a decision as sent, as the engine does after delivery."""
    log_alert(
        conn,
        device_id=DEVICE,
        ts=ts,
        severity=decision.severity,
        rule_id=decision.rule_id,
        message_hash="x",
        recipients=1,
        delivered=1,
        failed=0,
    )


def test_settings_come_from_the_config_file():
    assert SETTINGS.test_mode is True  # project rules §7: test group only until the team decides
    assert SETTINGS.confirm_readings == 2  # §9.3
    assert SETTINGS.cooldown_s == 6 * 3600  # §9.3 "for example 6 hours"
    assert set(SETTINGS.clear_margin) == {"ph", "tds", "turbidity"}


def test_normal_water_raises_nothing(conn):
    last = run(conn, 40)
    assert decide(conn, last + 30) == []


def test_no_data_at_all_raises_nothing(conn):
    assert decide(conn, T0) == []


# --- CRITICAL: confirmation (§9.3) ---------------------------------------------------------------


def test_one_exceeded_reading_is_not_enough(conn):
    last = run(conn, 10)
    add(conn, last + STEP, ph=5.9)
    assert decide(conn, last + STEP + 30) == []


def test_two_consecutive_exceeded_readings_are_critical(conn):
    last = run(conn, 10)
    add(conn, last + STEP, ph=5.9)
    add(conn, last + 2 * STEP, ph=5.8)
    (d,) = decide(conn, last + 2 * STEP + 30)
    assert (d.rule_id, d.severity, d.audience) == (
        "exceeded:ph",
        Severity.CRITICAL,
        Severity.CRITICAL,
    )
    assert d.parameter == "ph" and d.reading_ts == last + 2 * STEP
    assert d.detail["readings_in_a_row"] == 2


def test_a_corroborating_parameter_confirms_at_once(conn):
    last = run(conn, 10)
    add(conn, last + STEP, ph=5.9, tds=900)  # TDS above the acceptable limit at the same time
    (d,) = decide(conn, last + STEP + 30)
    assert d.rule_id == "exceeded:ph" and d.detail["corroborated_by"] == "tds"


def test_fault_flagged_reading_cannot_trigger_on_its_own(conn):
    last = run(conn, 10)
    add(conn, last + STEP, ph=5.9)
    add(conn, last + 2 * STEP, ph=5.8, flag=int(QualityFlag.PH_SPIKE))  # §5.2: flagged
    assert decide(conn, last + 2 * STEP + 30) == []


def test_readings_across_a_gap_are_not_consecutive(conn):
    last = run(conn, 10)
    add(conn, last + STEP, ph=5.9)
    add(conn, last + STEP + 600, ph=5.8)  # ten minutes later: not "two readings in a row"
    assert decide(conn, last + STEP + 630) == []


def test_tds_uncorrected_is_a_calibration_status_not_a_fault(conn):
    last = run(conn, 10, flag=int(QualityFlag.TDS_UNCORRECTED))
    add(conn, last + STEP, tds=2500, flag=int(QualityFlag.TDS_UNCORRECTED))
    add(conn, last + 2 * STEP, tds=2600, flag=int(QualityFlag.TDS_UNCORRECTED))
    assert rules(decide(conn, last + 2 * STEP + 30)) == {("exceeded:tds", Severity.CRITICAL)}


# --- WARNING: permissible-only for N minutes ---------------------------------------------------


def test_permissible_only_for_30_minutes_is_a_warning(conn):
    last = run(conn, 32, tds=900)  # 31 minutes above 500 but within 2000
    (d,) = decide(conn, last + 30)
    assert (d.rule_id, d.severity) == ("permissible:tds", Severity.WARNING)


def test_permissible_only_for_20_minutes_is_not_yet_a_warning(conn):
    last = run(conn, 21, tds=900)
    assert decide(conn, last + 30) == []


# --- cooldown and escalation ---------------------------------------------------------------------


def test_cooldown_stops_repeats_then_reminds(conn):
    last = run(conn, 32, tds=900)
    (d,) = decide(conn, last + 30)
    sent(conn, d, last + 30)
    end = run(conn, 10, start=last + STEP, tds=900)
    assert decide(conn, end + 30) == []  # same rule, same severity, within 6 h
    # Still above the limit, with readings every minute, until the 6 h cooldown has passed.
    end = run(conn, SETTINGS.cooldown_s // STEP, start=end + STEP, tds=900)
    assert rules(decide(conn, end + 30)) == {("permissible:tds", Severity.WARNING)}


def test_escalation_to_critical_is_always_sent(conn):
    last = run(conn, 32, tds=900)
    (d,) = decide(conn, last + 30)
    sent(conn, d, last + 30)  # WARNING active and in cooldown
    add(conn, last + STEP, tds=2500)
    add(conn, last + 2 * STEP, tds=2600)
    assert rules(decide(conn, last + 2 * STEP + 30)) == {("exceeded:tds", Severity.CRITICAL)}


def test_no_warning_while_the_same_parameter_is_critical(conn):
    last = run(conn, 3, tds=2500)
    (d,) = decide(conn, last + 30)
    sent(conn, d, last + 30)
    last = run(conn, 40, start=last + STEP, tds=900)  # down to permissible-only, still not clear
    assert decide(conn, last + 30) == []


# --- hysteresis and recovery ---------------------------------------------------------------------


def critical_ph(conn) -> int:
    last = run(conn, 3, ph=5.8)
    (d,) = decide(conn, last + 30)
    sent(conn, d, last + 30)
    return last


def test_inside_the_limit_but_within_the_margin_does_not_clear(conn):
    last = critical_ph(conn)
    last = run(conn, 40, start=last + STEP, ph=6.55)  # ACCEPTABLE, but within 0.1 of 6.5
    assert decide(conn, last + 30) == []


def test_recovery_needs_the_full_clear_time(conn):
    last = critical_ph(conn)
    end = run(conn, 20, start=last + STEP, ph=7.0)
    assert decide(conn, end + 30) == []  # 19 minutes clear: not yet
    end = run(conn, 12, start=end + STEP, ph=7.0)  # now 31 minutes clear
    (d,) = decide(conn, end + 30)
    assert (d.rule_id, d.severity, d.audience) == ("recovered:ph", Severity.INFO, Severity.CRITICAL)
    assert d.kind == "recovery"


def test_a_new_episode_after_recovery_is_sent_even_within_the_cooldown(conn):
    last = critical_ph(conn)
    end = run(conn, 32, start=last + STEP, ph=7.0)
    (d,) = decide(conn, end + 30)
    sent(conn, d, end + 30)
    end = run(conn, 2, start=end + STEP, ph=5.8)  # bad again, 35 minutes after the first alert
    assert rules(decide(conn, end + 30)) == {("exceeded:ph", Severity.CRITICAL)}


def test_recovery_is_sent_once(conn):
    last = critical_ph(conn)
    end = run(conn, 32, start=last + STEP, ph=7.0)
    (d,) = decide(conn, end + 30)
    sent(conn, d, end + 30)
    add(conn, end + STEP, ph=7.0)
    assert decide(conn, end + STEP + 30) == []


# --- MAINTENANCE: data gap and sensor fault (admins only) ---------------------------------------


def test_data_gap_is_maintenance_and_stale_water_rules_are_skipped(conn):
    last = run(conn, 3, ph=5.8)  # would be CRITICAL, but the data is 20 minutes old
    (d,) = decide(conn, last + 20 * 60)
    assert (d.rule_id, d.severity, d.audience) == (
        "data_gap",
        Severity.MAINTENANCE,
        Severity.MAINTENANCE,
    )


def test_data_returning_clears_the_gap(conn):
    last = run(conn, 3)
    (d,) = decide(conn, last + 20 * 60)
    sent(conn, d, last + 20 * 60)
    add(conn, last + 21 * 60)
    assert rules(decide(conn, last + 21 * 60 + 30)) == {("recovered:data_gap", Severity.INFO)}


def test_nothing_assessable_for_15_minutes_is_maintenance(conn):
    last = run(conn, 17, flag=int(QualityFlag.ADC_SATURATED))  # verdict NOT_ASSESSABLE
    assert rules(decide(conn, last + 30)) == {("not_assessable", Severity.MAINTENANCE)}


# --- WARNING: sensor health degraded (§9.3) ------------------------------------------------------


def test_degraded_sensor_health_warns_once_a_day(conn):
    flat = int(QualityFlag.PH_FLATLINE)
    last = run(conn, 50)
    last = run(conn, 20, start=last + STEP, flag=flat)  # 20 of 70 readings today: 29 % flagged
    (d,) = decide(conn, last + 30)
    assert d.severity == Severity.WARNING and d.rule_id.startswith("sensor_health:ph:2026-10-31")
    sent(conn, d, last + 30)
    add(conn, last + STEP, flag=flat)
    assert decide(conn, last + STEP + 30) == []  # at most once per sensor per day


def test_too_few_readings_for_a_health_warning(conn):
    last = run(conn, 30, flag=int(QualityFlag.PH_FLATLINE))  # 100 % but only 30 readings
    assert all(not d.rule_id.startswith("sensor_health") for d in decide(conn, last + 30))


# --- §9.3 WARNING "moderate anomaly" from F11 events ---------------------------------------------


def stored_event(
    conn,
    end_ts,
    *,
    kind="change-point",
    severity="moderate",
    params=("tds_ppm",),
    category="Dissolved-salt input (saline or industrial discharge, groundwater mixing)",
):
    from backend.structured_result import Event

    store.replace_events(
        conn,
        DEVICE,
        end_ts - 86_400,
        [
            Event(
                type=kind,
                ts_start=end_ts - 1800,
                ts_end=end_ts,
                parameters=params,
                magnitude=5.0,
                severity=severity,
                cause_category=category,
                cause_confidence="medium",
                explanation="test",
            )
        ],
    )
    conn.commit()


def test_a_fresh_moderate_anomaly_is_a_warning_once(conn):
    last = run(conn, 10)
    stored_event(conn, last)
    (d,) = decide(conn, last + 30)
    assert (d.rule_id, d.severity) == ("anomaly", Severity.WARNING)
    assert d.detail["parameters"] == ["tds_ppm"] and d.detail["confidence"] == "medium"
    sent(conn, d, last + 30)
    add(conn, last + STEP)
    assert decide(conn, last + STEP + 30) == []  # cooldown


@pytest.mark.parametrize("kind, severity", [("fault", "low"), ("change-point", "low")])
def test_faults_and_small_changes_raise_no_anomaly_warning(conn, kind, severity):
    last = run(conn, 10)
    stored_event(conn, last, kind=kind, severity=severity)
    assert decide(conn, last + 30) == []


def test_no_anomaly_warning_on_top_of_a_water_alert(conn):
    last = run(conn, 3, ph=5.8)
    stored_event(conn, last, params=("ph",), category=None)
    assert rules(decide(conn, last + 30)) == {("exceeded:ph", Severity.CRITICAL)}


def test_drift_tells_the_admins_to_check_the_calibration(conn):
    last = run(conn, 10)
    stored_event(
        conn,
        last,
        kind="drift",
        params=("ph",),
        category="Possible sensor drift (check the calibration)",
    )
    (d,) = decide(conn, last + 30)
    assert (d.rule_id, d.severity, d.audience) == (
        "drift",
        Severity.MAINTENANCE,
        Severity.MAINTENANCE,
    )
