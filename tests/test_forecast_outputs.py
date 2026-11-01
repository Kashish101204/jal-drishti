"""Using the forecasts (F14 part 2, blueprint §7.4, §9.3, §8.3, §10.1, §10.2). Written before the
code.

Forecasts here are SYNTHETIC rows written straight into the forecasts table, with model
metadata files written by hand: this tests how forecasts are used, not how good they are.
"""

import asyncio
import json

import pytest

from backend import store
from backend.alerts import subscribers as subs
from backend.alerts.engine import process_device
from backend.alerts.messages import compose_alert
from backend.alerts.rules import Severity, evaluate
from backend.alerts.settings import load_alert_settings
from backend.genai.client import ToolCall
from backend.genai.prompts import payload_json, prompt_payload
from backend.genai.tools import ToolContext, run_tool
from backend.genai.validator import extract_numbers
from backend.ml.forecast.models import meta_for_version
from backend.qc.thresholds import load_thresholds
from backend.reports.pdf import report_content
from backend.results import Area, build_structured_result
from backend.structured_result import Forecast
from tests.alert_helpers import AREA, DEVICE, LIMITS, T0, FakeChannel, no_sleep, run

TH = load_thresholds()
LIVE = load_alert_settings(TH).model_copy(update={"test_mode": False})
PILOT = Area(AREA, "Test tank", (DEVICE,))
VERSION = "lstm-tds-jd-node-01-20261031T0300"


def write_meta(
    model_dir,
    *,
    beats=(True, True, True),
    preliminary=False,
    source="synthetic",
    version=VERSION,
    target="tds",
):
    model_dir.mkdir(parents=True, exist_ok=True)
    meta = {
        "model_version": version,
        "device_id": DEVICE,
        "target": target,
        "source": source,
        "trained_at": T0,
        "days": 25.0 if not preliminary else 5.0,
        "preliminary": preliminary,
        "beats_persistence": {"1": beats[0], "3": beats[1], "6": beats[2]},
    }
    (model_dir / f"{version}.json").write_text(json.dumps(meta), encoding="utf-8")


def save(conn, made_at, values, parameter="tds", version=VERSION):
    """SYNTHETIC forecast rows, one per 10-minute step after made_at."""
    store.save_forecasts(
        conn,
        DEVICE,
        [
            Forecast(
                parameter=parameter,
                made_at=made_at,
                target_ts=made_at + 600 * k,
                yhat=v,
                yhat_lower=v - 10,
                yhat_upper=v + 10,
                model_version=version,
            )
            for k, v in enumerate(values, start=1)
        ],
    )
    conn.commit()


def rising_tds():
    """TDS forecast from 310 to 660 mg/L over 6 h: first above 500 at step 21 (3.5 h ahead);
    480 at 3 h."""
    return [310.0 + 10 * k for k in range(36)]


@pytest.fixture
def conn():
    connection = store.connect(":memory:")
    yield connection
    connection.close()


@pytest.fixture
def models(tmp_path):
    return tmp_path / "models"


def decide(conn, now, model_dir):
    return evaluate(
        conn,
        DEVICE,
        now,
        settings=LIVE,
        thresholds=TH,
        limits=LIMITS,
        source="synthetic",
        model_dir=model_dir,
    )


# --- the early WARNING (§7.4 "raises a WARNING-level early alert, never a CRITICAL one") --------


def test_a_forecast_crossing_the_limit_is_an_early_warning(conn, models):
    last = run(conn, 10, tds=300.0)
    write_meta(models)
    save(conn, last, rising_tds())
    (d,) = decide(conn, last + 30, models)
    assert (d.rule_id, d.severity, d.audience, d.parameter) == (
        "forecast:tds",
        Severity.WARNING,
        Severity.WARNING,
        "tds",
    )
    assert d.detail["hours"] == 3.5 and d.detail["value"] == 510
    assert d.detail["model_version"] == VERSION


def test_no_warning_from_a_model_that_does_not_beat_persistence(conn, models):
    last = run(conn, 10, tds=300.0)
    write_meta(models, beats=(True, False, True))  # the crossing is 3.5 h ahead: the 6 h score
    save(conn, last, rising_tds())
    assert [d.rule_id for d in decide(conn, last + 30, models)] == ["forecast:tds"]
    write_meta(models, beats=(True, True, False))
    assert decide(conn, last + 30, models) == []


@pytest.mark.parametrize(
    "meta",
    [
        dict(preliminary=True),  # under min_days of data
        dict(source="real"),  # a model of other data
    ],
)
def test_no_warning_from_preliminary_or_mismatched_models(conn, models, meta):
    last = run(conn, 10, tds=300.0)
    write_meta(models, **meta)
    save(conn, last, rising_tds())
    assert decide(conn, last + 30, models) == []


def test_no_warning_from_old_forecasts_or_without_a_crossing(conn, models):
    last = run(conn, 10, tds=300.0)
    write_meta(models)
    save(conn, last - 3 * 3600, rising_tds())  # made 3 h before the latest reading
    assert decide(conn, last + 30, models) == []
    save(conn, last, [300.0] * 36)  # newer, flat
    assert decide(conn, last + 30, models) == []


def test_a_measured_exceedance_wins_over_the_forecast(conn, models):
    last = run(conn, 40, tds=600.0)  # already above 500 for 40 minutes
    write_meta(models)
    save(conn, last, [650.0] * 36)
    rules = [d.rule_id for d in decide(conn, last + 30, models)]
    assert "forecast:tds" not in rules and "permissible:tds" in rules


def test_ph_forecasts_use_both_ends_of_the_range(conn, models):
    version = "lstm-ph-jd-node-01-20261031T0300"
    last = run(conn, 10)
    write_meta(models, version=version, target="ph")
    save(conn, last, [7.5 - 0.05 * k for k in range(36)], parameter="ph", version=version)
    (d,) = decide(conn, last + 30, models)
    assert d.rule_id == "forecast:ph" and d.detail["value"] == 6.45


def test_the_warning_is_sent_once_with_its_text(conn, models):
    last = run(conn, 10, tds=300.0)
    subs.upsert_subscriber(conn, "1", area_id=AREA, language="hi", consent_ts=T0)
    conn.commit()
    write_meta(models)
    save(conn, last, rising_tds())
    channel = FakeChannel()
    kwargs = dict(
        channel=channel,
        settings=LIVE,
        thresholds=TH,
        limits=LIMITS,
        admins=("900",),
        test_group=None,
        source="synthetic",
        sleep=no_sleep,
        model_dir=models,
    )
    sent = asyncio.run(process_device(conn, DEVICE, PILOT, last + 30, **kwargs))
    assert [d.rule_id for d in sent] == ["forecast:tds"]
    english = next(text for chat, text, _ in channel.sent if chat == "900")
    assert english.startswith("[WARNING] Early warning (forecast)")
    assert "3.5 hours" in english and "510" in english and "not a measurement" in english
    hindi = next(text for chat, text, _ in channel.sent if chat == "1")
    assert "पूर्वानुमान" in hindi
    assert asyncio.run(process_device(conn, DEVICE, PILOT, last + 90, **kwargs)) == []


def test_turbidity_forecasts_never_alert(conn, models):
    version = "lstm-turbidity-jd-node-01-20261031T0300"
    last = run(conn, 10)
    write_meta(models, version=version, target="turbidity")
    save(conn, last, [50.0] * 36, parameter="turbidity", version=version)  # relative %, no limit
    assert decide(conn, last + 30, models) == []


# --- the assistant's get_forecast (§8.3) ---------------------------------------------------------


def ctx_for(conn, models):
    return ToolContext(
        conn=conn,
        device_id=DEVICE,
        devices=(DEVICE,),
        area=PILOT,
        source="synthetic",
        thresholds=TH,
        model_dir=models,
    )


def call(ctx, **arguments):
    result = run_tool(ToolCall("1", "get_forecast", arguments), ctx)
    return json.loads(result.content), result.is_error


def test_get_forecast_returns_the_forecast_with_its_band_and_quality(conn, models):
    last = run(conn, 10, tds=300.0)
    write_meta(models, beats=(True, False, True))
    save(conn, last, rising_tds())
    data, error = call(ctx_for(conn, models), parameter="tds_ppm", horizon_hours=3)
    assert not error and data["available"] is True
    assert (data["forecast"], data["band_low"], data["band_high"]) == (480, 470, 490)
    assert data["unit"] == "mg/L" and data["hours_ahead"] == 3
    assert data["beats_persistence_at_this_horizon"] is False and data["preliminary"] is False
    assert "not a measurement" in data["note"]


def test_get_forecast_says_what_it_cannot_do(conn, models):
    last = run(conn, 10, tds=300.0)
    ctx = ctx_for(conn, models)
    data, _ = call(ctx, parameter="tds_ppm", horizon_hours=3)
    assert data["available"] is False and "no recent forecast" in data["reason"]
    write_meta(models)
    save(conn, last, rising_tds())
    data, _ = call(ctx, parameter="tds_ppm", horizon_hours=12)
    assert data["available"] is False and "6 hours" in data["reason"]
    data, _ = call(ctx, parameter="temp_c", horizon_hours=1)
    assert data["available"] is False and "temperature" in data["reason"]


# --- the structured result, G1 input and the PDF (§10.2 "events and forecast summary") ----------


def test_the_structured_result_carries_the_latest_forecasts(conn, models):
    last = run(conn, 10, tds=300.0)
    save(conn, last, rising_tds())
    save(conn, last - 3600, [300.0] * 36)  # an older set is not used
    result = build_structured_result(conn, DEVICE, source="synthetic", area_id=AREA)
    assert [(f.target_ts - f.made_at) // 3600 for f in result.forecasts] == [1, 3, 6]
    assert {f.made_at for f in result.forecasts} == {last}
    payload = prompt_payload(result, "Test tank")
    assert [f["hours_ahead"] for f in payload["forecasts"]] == [1, 3, 6]
    assert payload["forecasts"][1]["forecast"] == 480


def test_old_forecasts_are_not_attached(conn):
    last = run(conn, 10, tds=300.0)
    save(conn, last - 3 * 3600, rising_tds())
    result = build_structured_result(conn, DEVICE, source="synthetic", area_id=AREA)
    assert result.forecasts == () and "forecasts" not in prompt_payload(result, "Test tank")


@pytest.mark.parametrize("lang", ["en", "hi", "pa"])
def test_pdf_lists_the_forecasts_and_every_number_traces_back(conn, lang):
    from backend.genai.g1_report import generate_g1_report

    last = run(conn, 10, tds=300.0)
    save(conn, last, rising_tds())
    result = build_structured_result(conn, DEVICE, source="synthetic", area_id=AREA, now_ts=last)
    summary = generate_g1_report(result, lang, client=None, conn=conn, area_name="Test tank")
    content = report_content(
        result, lang=lang, period="daily", area_name="Test tank", summary=summary
    )
    section = content.sections[4]
    text = " ".join(section.paragraphs + section.after)
    assert "480" in text and VERSION in text
    assert extract_numbers(text) <= extract_numbers(
        payload_json(prompt_payload(result, "Test tank"))
    )


def test_model_metadata_lookup(models):
    write_meta(models)
    assert meta_for_version(models, VERSION)["preliminary"] is False
    assert meta_for_version(models, "lstm-tds-jd-node-01-19990101T0000") is None


def test_compose_alert_without_forecast_detail_does_not_break(conn):
    last = run(conn, 3, tds=300.0)
    result = build_structured_result(conn, DEVICE, source="synthetic", area_id=AREA)
    from backend.alerts.rules import AlertDecision

    d = AlertDecision(
        DEVICE,
        "forecast:tds",
        Severity.WARNING,
        Severity.WARNING,
        "alert",
        "tds",
        last,
        {"hours": 2.0, "value": 520, "model_version": VERSION},
    )
    for lang in ("en", "hi", "pa"):
        assert "520" in compose_alert(d, result, lang, "Test tank")
