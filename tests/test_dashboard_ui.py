"""Tests of the redesigned dashboard (S-31, F09): the display functions behind it, its status
logic, the translation table, and the pages it adds. All data here is synthetic and labelled so
(CLAUDE.md §8). The honesty rules these guard: statuses come from timestamps, a demo database never
claims a connected device, no chart invents a point, and contributions add up to the real WQI.
"""

import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from backend import store
from backend.compliance.limits import load_limits
from backend.structured_result import Parameter
from backend.wqi.index import compute_wqi
from dashboard import data, i18n, ui
from scripts.make_demo_data import make_demo

DEVICE = "jd-node-01"
END_TS = 1_793_340_000
REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def demo_db(tmp_path_factory) -> Path:
    path = tmp_path_factory.mktemp("demo_ui") / "demo.sqlite"
    make_demo(path, days=2, end_ts=END_TS)
    return path


@pytest.fixture
def conn(demo_db):
    connection = store.connect(demo_db)
    yield connection
    connection.close()


def _page(db_path: str, source: str, page: str) -> None:
    from dashboard.app import render

    render(db_path=db_path, source=source, page=page)


def run_page(
    db, page: str, source: str = "synthetic", lang: str = "en", state: dict | None = None
) -> AppTest:
    at = AppTest.from_function(_page, kwargs={"db_path": str(db), "source": source, "page": page})
    at.session_state["ui_lang"] = lang
    for key, value in (state or {}).items():
        at.session_state[key] = value
    at.run(timeout=60)
    assert not at.exception, at.exception
    return at


def markdown(at: AppTest) -> str:
    return "\n".join(m.value for m in at.markdown)


# --- device status comes from timestamps, never from a guess ----------------------------------


def test_status_is_online_only_within_the_gap_limit():
    assert data.link_state(1000, now_ts=1100, gap_s=900, source="real") == "online"
    assert data.link_state(1000, now_ts=1900, gap_s=900, source="real") == "online"
    assert data.link_state(1000, now_ts=1901, gap_s=900, source="real") == "offline"


def test_status_without_any_data_says_so():
    assert data.link_state(None, now_ts=1100, gap_s=900, source="real") == "no_data"


def test_a_demo_database_never_claims_a_connected_device():
    assert data.link_state(1000, now_ts=1000, gap_s=900, source="synthetic") == "demo"


def test_device_link_reads_the_last_reading_and_the_last_ingest(conn):
    link = data.device_link(conn, DEVICE)
    assert link.last_reading_ts == END_TS
    assert link.last_ingested_ts == END_TS  # make_demo stores everything at end_ts
    assert link.readings == 2 * 1440


def test_device_link_on_an_empty_store(tmp_path):
    connection = store.connect(tmp_path / "empty.sqlite")
    link = data.device_link(connection, DEVICE)
    connection.close()
    assert link.last_reading_ts is None and link.last_ingested_ts is None and link.readings == 0


# --- charts show only real readings ------------------------------------------------------------


def _frame(values, step_s=60) -> pd.DataFrame:
    ts = np.arange(len(values)) * step_s + END_TS
    return pd.DataFrame(
        {"ts": ts, "time": pd.to_datetime(ts, unit="s", utc=True), "v": np.array(values, float)}
    )


def test_thinning_keeps_small_series_as_they_are():
    df = _frame(range(50))
    assert len(data.thin_series(df, "v", max_points=200)) == 50


def test_thinning_keeps_only_real_rows_and_the_extremes():
    values = np.sin(np.arange(5000) / 50.0)
    values[1234] = 99.0  # one spike must survive
    values[4321] = -99.0
    df = _frame(values)
    thin = data.thin_series(df, "v", max_points=400)
    assert len(thin) <= 400
    assert thin["v"].max() == 99.0 and thin["v"].min() == -99.0
    assert set(thin["ts"]) <= set(df["ts"])  # no averaged or invented points
    assert thin["ts"].is_monotonic_increasing


def test_a_gap_in_the_data_breaks_the_line_instead_of_joining_it():
    df = _frame(range(10))
    df.loc[5:, "ts"] += 3600
    df["time"] = pd.to_datetime(df["ts"], unit="s", utc=True)
    out = data.break_gaps(df, "v")
    assert out["v"].isna().sum() == 1
    assert list(out["v"].dropna()) == list(df["v"])  # every real value is still there


def test_no_gap_means_no_change():
    df = _frame(range(10))
    assert data.break_gaps(df, "v")["v"].isna().sum() == 0


def test_change_since_compares_with_the_earlier_reading():
    df = _frame([7.0] * 60 + [7.5])
    assert data.change_since(df, "v", 3600) == pytest.approx(0.5)


def test_change_since_needs_an_earlier_reading():
    assert data.change_since(_frame([7.0]), "v", 3600) is None
    assert data.change_since(_frame([7.0, 7.1]), "v", 3600) is None  # nothing 1 h old
    assert data.change_since(_frame([float("nan")] * 90), "v", 3600) is None


# --- WQI contributions: display only, and they must add up to the real calculation ---------------


@pytest.mark.parametrize(
    "values",
    [
        {Parameter.PH: 7.4, Parameter.TDS: 320.0, Parameter.TURBIDITY: 0.8},
        {Parameter.PH: 6.1, Parameter.TDS: 900.0, Parameter.TURBIDITY: None},
        {Parameter.PH: 8.9, Parameter.TDS: 40.0, Parameter.TURBIDITY: 6.0},
    ],
)
def test_contributions_add_up_to_compute_wqi(values):
    limits = load_limits()
    wqi = compute_wqi(values, 0, limits)
    rows = data.wqi_contributions(values, wqi.parameters_used, limits)
    assert {r.parameter for r in rows} == set(wqi.parameters_used)
    assert sum(r.points for r in rows) == pytest.approx(wqi.value)
    assert sum(r.weight for r in rows) == pytest.approx(1.0)


def test_no_contributions_when_no_parameter_was_used():
    assert data.wqi_contributions({}, (), load_limits()) == []


# --- analytics ------------------------------------------------------------------------------------


def test_summary_leaves_out_readings_flagged_by_qc(conn):
    df = data.load_series(conn, DEVICE, END_TS - 2 * 86_400, END_TS)
    summary = data.parameter_summary(df).set_index("parameter")
    spike_free = df.loc[~df["ph_flagged"], "ph"]
    assert summary.loc["ph", "readings"] == len(spike_free)
    assert summary.loc["ph", "flagged"] == int(df["ph_flagged"].sum()) > 0
    assert summary.loc["ph", "max"] == pytest.approx(spike_free.max())
    assert summary.loc["ph", "mean"] == pytest.approx(spike_free.mean())


def test_summary_of_an_empty_frame_is_empty(conn):
    df = data.load_series(conn, DEVICE, 0, 1)
    assert data.parameter_summary(df).empty


def test_correlation_needs_enough_readings():
    df = pd.DataFrame({"ph": [7.0, 7.1], "tds_ppm": [300.0, 310.0]})
    assert data.correlation_matrix(df, ["ph", "tds_ppm"], min_points=30).empty


def test_correlation_of_related_columns():
    x = np.arange(100.0)
    df = pd.DataFrame({"ph": x, "tds_ppm": 2 * x + 1, "temp_c": -x})
    matrix = data.correlation_matrix(df, ["ph", "tds_ppm", "temp_c"], min_points=30)
    assert matrix.loc["ph", "tds_ppm"] == pytest.approx(1.0)
    assert matrix.loc["ph", "temp_c"] == pytest.approx(-1.0)


def test_correlation_ignores_a_column_with_no_data():
    x = np.arange(100.0)
    df = pd.DataFrame({"ph": x, "temp_c": -x, "turb_ntu_est": [np.nan] * 100})
    matrix = data.correlation_matrix(df, ["ph", "temp_c", "turb_ntu_est"], min_points=30)
    assert list(matrix.columns) == ["ph", "temp_c"]


# --- recent activity ------------------------------------------------------------------------------


def test_recent_activity_lists_real_records_newest_first(conn):
    items = data.recent_activity(conn, DEVICE, END_TS, limit=50)
    kinds = {i.kind for i in items}
    assert {"reading", "verdict", "event", "stored", "calibration"} <= kinds
    assert [i.ts for i in items] == sorted((i.ts for i in items), reverse=True)
    assert len(items) <= 50


def test_recent_activity_of_an_empty_store(tmp_path):
    connection = store.connect(tmp_path / "empty.sqlite")
    assert data.recent_activity(connection, DEVICE, END_TS) == []
    connection.close()


# --- sparkline ------------------------------------------------------------------------------------


def test_sparkline_draws_the_values():
    svg = ui.sparkline([1.0, 2.0, 3.0], label="pH")
    assert svg.startswith("<svg") and "polyline" in svg and 'aria-label="pH"' in svg


def test_sparkline_with_too_few_points_draws_no_line():
    assert "polyline" not in ui.sparkline([1.0], label="pH")
    assert "polyline" not in ui.sparkline([], label="pH")


def test_sparkline_of_a_flat_series_stays_inside_the_box():
    svg = ui.sparkline([5.0] * 4, label="pH")
    assert "nan" not in svg.lower() and "inf" not in svg.lower()


def test_sparkline_splits_at_missing_values():
    svg = ui.sparkline([1.0, 2.0, float("nan"), 3.0, 4.0], label="pH")
    assert svg.count("<polyline") == 2


def test_markup_is_escaped_and_on_one_line():
    assert ui.esc("<b>&") == "&lt;b&gt;&amp;"
    assert "\n" not in ui.compact("<div>\n    <span>x</span>\n\n</div>")


# --- translations ---------------------------------------------------------------------------------


def _placeholders(text: str) -> set[str]:
    return set(re.findall(r"{(\w+)}", text))


def test_every_language_has_every_string_with_the_same_placeholders():
    english = i18n.STRINGS["en"]
    for lang in ("hi", "pa"):
        table = i18n.STRINGS[lang]
        assert set(table) == set(english), lang
        for key, text in english.items():
            assert _placeholders(table[key]) == _placeholders(text), (lang, key)


def test_hindi_and_punjabi_are_written_in_their_own_scripts():
    devanagari = re.compile("[ऀ-ॿ]")
    gurmukhi = re.compile("[਀-੿]")
    assert devanagari.search(i18n.STRINGS["hi"]["nav.Overview"])
    assert gurmukhi.search(i18n.STRINGS["pa"]["nav.Overview"])


def test_translations_contain_no_digit_that_english_does_not():
    """A wrong digit in a translated label would be a wrong fact (CLAUDE.md §2)."""
    for lang in ("hi", "pa"):
        for key, text in i18n.STRINGS[lang].items():
            assert set(re.findall(r"\d", text)) <= set(re.findall(r"\d", i18n.STRINGS["en"][key]))


def test_every_string_the_pages_ask_for_exists():
    used: set[str] = set()
    for name in ("views.py", "app.py", "ui.py", "charts.py"):
        source = (REPO_ROOT / "dashboard" / name).read_text(encoding="utf-8")
        used |= set(re.findall(r"""\bt\(\s*["']([\w.& -]+)["']""", source))
    assert used, "the pattern found nothing"
    assert used <= set(i18n.STRINGS["en"]), used - set(i18n.STRINGS["en"])


def test_every_engine_label_has_a_translation():
    from backend.structured_result import ParameterStatus, WQIClass

    english = i18n.STRINGS["en"]
    for status in ParameterStatus:
        assert f"status.{status.value}" in english
    for cls in WQIClass:
        assert f"wqi.{cls.value}" in english
    for label in ("acceptable min", "acceptable max", "permissible max"):
        assert f"limit.{label}" in english
    for sensor in ("ph", "tds", "turbidity", "temperature"):
        assert f"sensor.{sensor}" in english


def test_engine_text_loses_project_references_but_keeps_the_formula():
    from backend.reports.texts import public_text

    assert public_text("Salinity = TDS / 1000 (blueprint §5.3)") == "Salinity = TDS / 1000"
    assert (
        public_text("EC = TDS / k with k = 0.5 (blueprint §5.3; one shared factor, P-11)")
        == "EC = TDS / k with k = 0.5"
    )
    assert public_text("no reference here") == "no reference here"


def test_every_page_has_a_navigation_label():
    from dashboard.app import PAGES

    for page in PAGES:
        assert f"nav.{page}" in i18n.STRINGS["en"]


# --- the public site carries no internal notes (the brief, §9) --------------------------------


@pytest.mark.parametrize(
    "page",
    [
        "Overview",
        "Live",
        "Trends",
        "Compliance",
        "Analytics",
        "Forecasting",
        "Assistant",
        "Documents",
        "Reports",
        "Alerts",
        "Calibration",
        "Admin",
    ],
)
def test_pages_show_no_internal_references(demo_db, page):
    at = run_page(demo_db, page)
    shown = " ".join(
        [markdown(at)]
        + [c.value for c in at.caption]
        + [i.value for i in at.info]
        + [w.value for w in at.warning]
    )
    internal_words = ("HT-", "D-1", "P-1", "S-3", "python -m", "thresholds.yaml", ".env", "(F1")
    for internal in (*internal_words, "blueprint", "name to be set"):
        assert internal not in shown, (page, internal)


# --- the new pages ----------------------------------------------------------------------------


def test_overview_shows_the_verdict_before_the_wqi_with_its_note(demo_db):
    at = run_page(demo_db, "Overview")
    t = [m.value for m in at.markdown]
    i_verdict = next(i for i, s in enumerate(t) if "IS 10500 verdict" in s)
    i_wqi = next(i for i, s in enumerate(t) if "Water Quality Index" in s)
    assert i_verdict < i_wqi
    joined = "\n".join(t)
    assert "does not replace the IS 10500 verdict" in joined
    assert "requires laboratory testing" in joined.lower()
    assert any("SYNTHETIC DEMO DATA" in e.value for e in at.error)


def test_overview_never_claims_a_connected_device_on_the_demo(demo_db):
    joined = markdown(run_page(demo_db, "Overview"))
    assert "Demo dataset" in joined
    assert "Online" not in joined


def test_overview_turbidity_stays_relative_until_calibrated(demo_db):
    joined = markdown(run_page(demo_db, "Overview"))
    assert (
        "Relative turbidity" in joined and "NTU" not in joined.split("Relative turbidity")[1][:40]
    )


def test_overview_has_sensor_sparklines_and_charts(demo_db):
    at = run_page(demo_db, "Overview")
    assert markdown(at).count("<polyline") >= 4
    assert len(at.get("plotly_chart")) >= 2  # the WQI gauge and the trend chart


def test_overview_on_an_empty_store_invents_nothing(tmp_path):
    empty = tmp_path / "empty.sqlite"
    store.connect(empty).close()
    at = run_page(empty, "Overview", source="real")
    assert any("No processed readings" in i.value for i in at.info)
    assert len(at.get("plotly_chart")) == 0
    assert "<polyline" not in markdown(at)


def test_a_stale_real_device_is_shown_offline(demo_db):
    assert "Offline" in markdown(run_page(demo_db, "Overview", source="real"))


@pytest.mark.parametrize("lang,sample", [("hi", "अवलोकन"), ("pa", "ਝਲਕ")])
@pytest.mark.parametrize(
    "page", ["Overview", "Live", "Compliance", "Analytics", "Reports", "Admin"]
)
def test_pages_render_in_hindi_and_punjabi(demo_db, page, lang, sample):
    at = run_page(demo_db, page, lang=lang)
    assert markdown(at)
    if page == "Overview":
        assert sample in markdown(at)


def test_hindi_shows_the_verdict_in_hindi_words(demo_db):
    """S-41 (D-144, superseding the English verdict word of D-133 on the dashboard)."""
    from backend.terms import VERDICT

    joined = markdown(run_page(demo_db, "Overview", lang="hi"))
    assert "IS 10500" in joined and re.search("[ऀ-ॿ]", joined)
    assert any(word in joined for word in VERDICT["hi"].values())
    for keyword in ("PERMISSIBLE ONLY", "PERMISSIBLE_ONLY", "EXCEEDED", "ACCEPTABLE"):
        assert keyword not in joined


def test_documents_page_lists_the_cited_sources(demo_db):
    joined = markdown(run_page(demo_db, "Documents"))
    assert "IS 10500:2012" in joined and "WHO" in joined


def test_assistant_page_has_an_empty_state_and_suggested_questions(demo_db, monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)  # never a paid call
    at = run_page(demo_db, "Assistant")
    suggested = [b for b in at.button if b.key and b.key.startswith("suggest-")]
    assert len(suggested) >= 3
    suggested[0].click().run(timeout=60)
    assert not at.exception
    assert len(at.session_state["assistant_history"]) == 1


def test_reports_page_previews_before_download(demo_db):
    at = run_page(demo_db, "Reports")
    joined = markdown(at)
    assert "Daily water-quality report" in joined and "report-paper" in joined
    assert "SYNTHETIC" in joined
    at.selectbox(key="pdf_period").set_value("weekly").run(timeout=60)
    assert "Weekly water-quality report" in markdown(at)


def test_reports_page_drops_a_pdf_of_other_settings(demo_db):
    at = run_page(demo_db, "Reports")
    next(b for b in at.button if b.label == "Make PDF report").click().run(timeout=60)
    assert len(at.get("download_button")) == 3
    at.selectbox(key="pdf_lang").set_value("pa").run(timeout=60)
    assert len(at.get("download_button")) == 2  # the English PDF is not offered as Punjabi


def test_analytics_page_has_summary_download_and_correlation(demo_db):
    at = run_page(demo_db, "Analytics")
    assert len(at.get("download_button")) == 1
    specs = " ".join(c.proto.spec for c in at.get("plotly_chart"))
    assert "heatmap" in specs


def test_admin_page_shows_device_calibration_and_activity(demo_db):
    joined = markdown(run_page(demo_db, "Admin"))
    assert "ESP32" in joined and "Firebase" in joined and "Demo dataset" in joined
    assert "Calibration" in joined and "Recent activity" in joined


def test_forecasting_page_without_forecasts_invents_none(demo_db):
    at = run_page(demo_db, "Forecasting")
    assert any("No recent forecasts" in i.value for i in at.info)
    assert len(at.get("plotly_chart")) == 0


@pytest.fixture
def forecast_db(tmp_path) -> tuple[Path, int]:
    """SYNTHETIC readings and forecast rows, as in test_dashboard.py."""
    from backend.structured_result import Forecast
    from tests.alert_helpers import run

    path = tmp_path / "forecast.sqlite"
    connection = store.connect(path)
    last = run(connection, 120, tds=300.0)

    def forecast_set(made_at):
        return [
            Forecast(
                parameter="tds",
                made_at=made_at,
                target_ts=made_at + 600 * k,
                yhat=300.0 + k,
                yhat_lower=290.0 + k,
                yhat_upper=310.0 + k,
                model_version="lstm-tds-jd-node-01-20261031T0300",
            )
            for k in range(1, 37)
        ]

    store.save_forecasts(connection, DEVICE, forecast_set(last - 3600) + forecast_set(last))
    connection.commit()
    connection.close()
    return path, last


def test_forecasting_page_shows_the_stored_model_outputs_only(forecast_db):
    path, _ = forecast_db
    at = run_page(path, "Forecasting", state={"forecast_horizon": 1})
    specs = [c.proto.spec for c in at.get("plotly_chart")]
    assert len(specs) == 1  # only TDS has forecast rows
    assert '"forecast"' in specs[0] and '"forecast made 1 h before"' in specs[0]
    joined = markdown(at)
    assert "306" in joined  # step 6 of the newest set, one hour ahead
    captions = " ".join(c.value for c in at.caption)
    assert "prediction" in captions and "lstm-tds-jd-node-01-20261031T0300" in captions


def test_forecast_pages_do_not_show_the_internal_baseline_comparison(forecast_db):
    path, _ = forecast_db
    for page in ("Forecasting", "Trends"):
        at = run_page(path, page)
        assert "persistence" not in " ".join(c.value for c in at.caption)


def test_the_app_entry_point_runs_with_navigation(demo_db, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{demo_db}")
    at = AppTest.from_file(str(REPO_ROOT / "dashboard" / "app.py"))
    at.run(timeout=60)
    assert not at.exception, at.exception
    assert any("Water Quality Index" in m.value for m in at.markdown)


# --- the demo's forecasts are real model outputs on data the model never saw --------------------


def test_demo_forecasts_train_without_the_last_day(tmp_path, monkeypatch):
    from scripts import make_demo_data as demo

    trained_up_to = []
    forecast_at = []

    def fake_train(conn, device, s, thresholds, model_dir, *, now_ts, source):
        trained_up_to.append(conn.execute("SELECT MAX(ts) FROM readings_clean").fetchone()[0])
        assert source == "synthetic" and model_dir == demo.DEMO_MODEL_DIR
        return {}

    def fake_forecast(conn, device, now_ts, s, thresholds, model_dir, *, source):
        assert source == "synthetic"
        forecast_at.append(now_ts)
        return []

    monkeypatch.setattr(demo, "run_training", fake_train)
    monkeypatch.setattr(demo, "make_forecasts", fake_forecast)
    demo.make_demo(tmp_path / "d.sqlite", days=2, end_ts=END_TS, forecasts=True)
    assert trained_up_to == [END_TS - demo.FORECAST_HOLDOUT_S]
    assert forecast_at[0] == END_TS - demo.FORECAST_HOLDOUT_S and forecast_at[-1] == END_TS
    assert len(forecast_at) == 25


def test_long_demo_is_labelled_synthetic_and_ends_inside_a_scripted_event(tmp_path):
    from scripts.make_demo_data import DEMO_OPERATOR

    path = tmp_path / "long.sqlite"
    make_demo(path, days=4, end_ts=END_TS)
    connection = store.connect(path)
    operators = {r[0] for r in connection.execute("SELECT operator FROM calibration_history")}
    assert operators == {DEMO_OPERATOR}
    latest = connection.execute(
        "SELECT overall_verdict FROM compliance ORDER BY ts DESC LIMIT 1"
    ).fetchone()[0]
    connection.close()
    assert latest != "ACCEPTABLE"  # the salt step is still going on at the last reading


# --- S-41: the long demo replays the real alert engine ----------------------------------------


@pytest.fixture(scope="module")
def long_demo(tmp_path_factory) -> Path:
    path = tmp_path_factory.mktemp("long_demo") / "demo.sqlite"
    make_demo(path, days=4, end_ts=END_TS)
    return path


def test_long_demo_replays_the_alert_engine_in_time_order(long_demo):
    from scripts.make_demo_data import DEMO_SUBSCRIBERS

    connection = store.connect(long_demo)
    rows = connection.execute(
        "SELECT ts, severity, recipients, delivered, failed FROM alerts_log ORDER BY ts"
    ).fetchall()
    subscribers = {r[0] for r in connection.execute("SELECT chat_id FROM subscribers")}
    last_reading = connection.execute("SELECT MAX(ts) FROM readings_clean").fetchone()[0]
    connection.close()
    assert rows, "the scripted events produce alerts"
    assert {"CRITICAL", "WARNING"} & {r[1] for r in rows}
    assert all(r[3] == r[2] and r[4] == 0 for r in rows)  # recorded by the demo channel
    assert all(r[0] <= last_reading for r in rows)
    assert subscribers == {chat_id for chat_id, _ in DEMO_SUBSCRIBERS}


def test_the_alerts_page_shows_the_replayed_alerts_in_hindi(long_demo):
    at = run_page(long_demo, "Alerts", lang="hi")
    assert not any("No alerts" in i.value for i in at.info)
    table = at.dataframe[0].value
    assert "अलर्ट" in table.columns and "CRITICAL" not in " ".join(map(str, table.iloc[:, 2]))
