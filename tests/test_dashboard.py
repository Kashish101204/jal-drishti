"""Dashboard tests (F09, blueprint §10.1): data functions, the synthetic demo dataset, and the
pages rendered headless with Streamlit's AppTest. All data here is synthetic and labelled so
(Project rules §8).
"""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from backend import store
from backend.compliance.limits import load_limits
from dashboard import data
from scripts.make_demo_data import DEMO_OPERATOR, make_demo

DEVICE = "jd-node-01"
END_TS = 1_793_340_000  # fixed "now" so the demo is reproducible


@pytest.fixture(scope="module")
def demo_db(tmp_path_factory) -> Path:
    path = tmp_path_factory.mktemp("demo") / "demo.sqlite"
    make_demo(path, days=2, end_ts=END_TS)
    return path


@pytest.fixture
def conn(demo_db):
    connection = store.connect(demo_db)
    yield connection
    connection.close()


# --- synthetic demo dataset ------------------------------------------------------------


def test_demo_has_two_days_of_minute_rows(conn):
    assert conn.execute("SELECT COUNT(*) FROM readings_raw").fetchone()[0] == 2 * 1440
    assert conn.execute("SELECT COUNT(*) FROM readings_clean").fetchone()[0] == 2 * 1440


def test_demo_calibrations_are_labelled_synthetic(conn):
    operators = {r[0] for r in conn.execute("SELECT operator FROM calibration_history")}
    assert operators == {DEMO_OPERATOR} and "SYNTHETIC" in DEMO_OPERATOR


def test_demo_contains_the_scripted_events(conn):
    verdicts = {r[0] for r in conn.execute("SELECT DISTINCT overall_verdict FROM compliance")}
    assert {"ACCEPTABLE", "EXCEEDED"} <= verdicts  # the acid-discharge event exceeds pH limits
    assert "PERMISSIBLE_ONLY" in verdicts  # the salt step pushes TDS above 500 mg/L
    spikes = conn.execute(
        "SELECT COUNT(*) FROM readings_clean WHERE quality_flag & 512"  # PH_SPIKE
    ).fetchone()[0]
    assert spikes >= 1


# --- data functions ----------------------------------------------------------------------


def test_series_has_ist_times_and_flags(conn):
    df = data.load_series(conn, DEVICE, END_TS - 3600, END_TS)
    assert len(df) == 60
    assert str(df["time"].dt.tz) == "UTC+05:30"
    for column in ("ph", "tds_ppm", "verdict", "wqi", "ph_flagged", "tds_flagged"):
        assert column in df.columns


def test_ist_formatting():
    # 2026-10-30 06:00 UTC is 11:30 IST
    assert data.ist_text(1_793_340_000) == "30 Oct 2026, 11:30 IST"


def test_limit_lines_follow_is10500():
    limits = load_limits()
    assert [v for v, _ in data.limit_lines("ph", limits)] == [6.5, 8.5]
    assert [v for v, _ in data.limit_lines("tds_ppm", limits)] == [500, 2000]
    assert [v for v, _ in data.limit_lines("turb_ntu_est", limits)] == [1, 5]
    assert data.limit_lines("turb_rel", limits) == []  # relative turbidity has no IS 10500 limit
    assert data.limit_lines("temp_c", limits) == []


def test_csv_export(conn):
    raw_csv = data.export_csv(conn, DEVICE, END_TS - 600, END_TS, "raw")
    clean_csv = data.export_csv(conn, DEVICE, END_TS - 600, END_TS, "clean")
    assert raw_csv.splitlines()[0].startswith("device_id,ts,ph,ph_mv")
    assert len(raw_csv.strip().splitlines()) == 1 + 10
    assert "verdict" in clean_csv.splitlines()[0]
    with pytest.raises(ValueError):
        data.export_csv(conn, DEVICE, 0, 1, "everything")


def test_health_for_a_day(conn):
    rows = data.health_for_day(conn, DEVICE, END_TS, day_utc_offset_s=19_800)
    assert {r.parameter for r in rows} == {"ph", "tds", "turbidity", "temperature"}


# --- the pages, rendered headless -----------------------------------------------------------


def _page(db_path: str, source: str, page: str) -> None:
    from dashboard.app import render

    render(db_path=db_path, source=source, page=page)


def run_page(demo_db, page: str, source: str = "synthetic") -> AppTest:
    at = AppTest.from_function(
        _page, kwargs={"db_path": str(demo_db), "source": source, "page": page}
    )
    at.run(timeout=60)
    assert not at.exception, at.exception
    return at


def texts(at: AppTest) -> list[str]:
    return [m.value for m in at.markdown]


def test_live_page_shows_verdict_before_wqi_and_wqi_note(demo_db):
    """P-14: the IS 10500 verdict comes first; the WQI is never shown without its note."""
    at = run_page(demo_db, "Live")
    t = texts(at)
    i_verdict = next(i for i, s in enumerate(t) if "IS 10500 verdict" in s)
    i_wqi = next(i for i, s in enumerate(t) if "Water Quality Index" in s)
    assert i_verdict < i_wqi
    assert any("does not replace the IS 10500 verdict" in s for s in t)


def test_synthetic_data_is_always_bannered(demo_db):
    for page in ("Live", "Trends", "Compliance"):
        at = run_page(demo_db, page)
        assert any("SYNTHETIC DEMO DATA" in e.value for e in at.error), page


def test_compliance_page_lists_laboratory_parameters(demo_db):
    at = run_page(demo_db, "Compliance")
    joined = " ".join(texts(at))
    assert "requires laboratory testing" in joined.lower()
    assert "E. coli" in joined


def test_trends_page_draws_charts(demo_db):
    at = run_page(demo_db, "Trends")
    assert len(at.get("plotly_chart")) >= 4


@pytest.mark.parametrize(
    "page",
    [
        "Overview",
        "Calibration",
        "Reports",
        "Analytics",
        "Forecasting",
        "Assistant",
        "Documents",
        "Alerts",
        "Admin",
    ],
)
def test_other_pages_render(demo_db, page):
    run_page(demo_db, page)


def test_empty_database_gives_a_clear_message(tmp_path):
    empty = tmp_path / "empty.sqlite"
    store.connect(empty).close()
    at = run_page(empty, "Live", source="real")
    assert any("No processed readings" in i.value for i in at.info)


# --- F13 class and F10 alert history on the dashboard ------------------------------------------


def test_class_distribution_counts_every_reading(conn):
    df = data.class_distribution(conn, DEVICE, END_TS - 2 * 86_400, END_TS)
    assert set(df["class"]) == {"Safe", "Marginal", "Polluted", "Unsafe", "not classified"}
    assert df["readings"].sum() == 2 * 1440
    bad = df.set_index("class").loc[["Polluted", "Unsafe"], "readings"].sum()
    assert bad > 0  # the scripted acid discharge is EXCEEDED


def test_alert_history_lists_logged_alerts(tmp_path):
    from backend.alerts.log import log_alert

    connection = store.connect(tmp_path / "alerts.sqlite")
    assert data.alert_history(connection, 0).empty
    log_alert(
        connection,
        device_id=DEVICE,
        ts=END_TS,
        severity="CRITICAL",
        rule_id="exceeded:ph",
        message_hash="x",
        recipients=4,
        delivered=3,
        failed=1,
    )
    df = data.alert_history(connection, 0)
    assert list(df["rule"]) == ["exceeded:ph"] and "IST" in df["time (IST)"].iloc[0]
    assert "chat_id" not in df.columns  # §4.3: no personal data on the dashboard
    connection.close()


def test_analytics_page_shows_the_verdict_before_the_class(demo_db):
    at = run_page(demo_db, "Analytics")
    t = texts(at)
    i_verdict = next(i for i, s in enumerate(t) if "IS 10500 verdict" in s)
    i_class = next(i for i, s in enumerate(t) if "Rule-based class" in s)
    assert i_verdict < i_class
    assert any("measured parameters" in c.value for c in at.caption)
    assert len(at.get("plotly_chart")) >= 1


def test_alerts_page_shows_test_mode_and_history(demo_db):
    at = run_page(demo_db, "Alerts")
    assert any("Test mode" in s for s in texts(at))
    assert any("No alerts" in i.value for i in at.info)


# --- F11 / F12 events on the dashboard ------------------------------------------------------


def test_demo_contains_a_detected_salt_event(conn):
    df = data.events_table(conn, DEVICE, END_TS - 2 * 86_400, END_TS)
    salt = df[df["likely cause"].str.startswith("Dissolved-salt")]
    assert len(salt) >= 1 and "tds_ppm" in salt["parameters"].iloc[0]


def test_analytics_page_lists_events_and_trends_overlay_them(demo_db):
    at = run_page(demo_db, "Analytics")
    assert any("Detected events" in s.value for s in at.subheader)
    assert len(at.dataframe) >= 1
    run_page(demo_db, "Trends")  # draws with the event shading, no exception


# --- F17 assistant page ----------------------------------------------------------------------


def test_assistant_page_answers_drinking_questions_with_the_verdict_first(demo_db):
    at = run_page(demo_db, "Assistant")
    at.chat_input[0].set_value("Can I drink this water?").run(timeout=60)
    assert not at.exception
    answers = [m.value for m in at.markdown]
    assert any(a.startswith("IS 10500 verdict:") for a in answers)


# --- F20 maintenance (Admin page) ------------------------------------------------------------


@pytest.fixture
def faulty_db(tmp_path) -> Path:
    """SYNTHETIC: a TDS probe stuck at zero (QC flatline flag), no calibration."""
    from backend.structured_result import QualityFlag
    from tests.alert_helpers import STEP, run

    path = tmp_path / "faulty.sqlite"
    connection = store.connect(path)
    last = run(connection, 30)
    run(connection, 20, start=last + STEP, tds=0.0, flag=int(QualityFlag.TDS_FLATLINE))
    connection.close()
    return path


def test_admin_page_saves_a_checklist_and_closes_it(faulty_db):
    at = run_page(faulty_db, "Admin")
    shown = " ".join(t.value for t in at.text)
    assert "Sensor check: TDS" in shown and "TDS probe out of the water or dry" in shown
    at.button(key="save-tds").click().run(timeout=60)
    assert any("entry #1" in s.value for s in at.success)

    at.text_input[0].input("Asha")
    at.text_area[0].input("The probe was out of the water.")
    next(b for b in at.button if b.label == "Mark done").click().run(timeout=60)
    assert not at.exception
    connection = store.connect(faulty_db)
    row = connection.execute("SELECT status, done_by FROM maintenance_log").fetchone()
    connection.close()
    assert tuple(row) == ("done", "Asha")


# --- F22 PDF button (Data & export) ----------------------------------------------------------


def test_export_page_makes_a_pdf_report(demo_db):
    at = run_page(demo_db, "Reports")  # S-31: the export page became Reports; same checks
    at.selectbox(key="pdf_lang").set_value("hi")
    next(b for b in at.button if b.label == "Make PDF report").click().run(timeout=60)
    assert not at.exception
    name, pdf = at.session_state["pdf"]
    assert name.startswith("SYNTHETIC_jd-node-01_daily_") and name.endswith("_hi.pdf")
    assert pdf.startswith(b"%PDF")
    assert len(at.get("download_button")) == 3  # raw CSV, cleaned CSV, the PDF


# --- F18 anomaly explainer (Analytics) -------------------------------------------------------


def test_analytics_page_explains_an_event(demo_db, monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)  # template only: never a paid call
    at = run_page(demo_db, "Analytics")
    at.selectbox(key="analytics_range").set_value("Last 3 days").run(timeout=60)
    next(b for b in at.button if b.label == "Explain this event").click().run(timeout=60)
    assert not at.exception
    assert any("Compared with the previous 24 hours" in i.value for i in at.info)
    assert any("Fixed template" in c.value for c in at.caption)


# --- F14 forecast vs actual (Trends, §10.1) ------------------------------------------------------


@pytest.fixture
def forecast_db(tmp_path) -> tuple[Path, int]:
    """SYNTHETIC readings and forecast rows: an older set and the newest."""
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


def test_forecast_data_functions(forecast_db):
    path, last = forecast_db
    connection = store.connect(path)
    latest = data.latest_forecast_frame(connection, DEVICE, last, fresh_s=7200, step_s=600)
    past = data.past_forecast_frame(connection, DEVICE, last - 7200, last, hours_ahead=1)
    connection.close()
    assert set(latest["parameter"]) == {"tds"} and len(latest) == 36
    assert latest["yhat"].iloc[0] == 301.0 and latest["low"].iloc[0] == 291.0
    assert str(latest["time"].dt.tz) == "UTC+05:30"
    assert list(past["yhat"]) == [306.0]  # step 6 of the older set, made one hour before


def test_old_forecasts_are_not_shown_as_current(forecast_db):
    path, last = forecast_db
    connection = store.connect(path)
    later = last + 3 * 3600  # the newest set is now 3 h old, older than fresh_s
    assert data.latest_forecast_frame(connection, DEVICE, later, 7200, 600).empty
    connection.close()


def test_trends_page_draws_forecast_vs_actual(forecast_db):
    path, _ = forecast_db
    at = run_page(path, "Trends")
    specs = [chart.proto.spec for chart in at.get("plotly_chart")]
    tds = next(s for s in specs if '"TDS"' in s)
    assert '"forecast"' in tds and '"forecast made 1 h before"' in tds
    assert not any('"forecast"' in s for s in specs if s != tds)  # only TDS has forecasts
    captions = " ".join(c.value for c in at.caption)
    assert "prediction" in captions and "lstm-tds-jd-node-01-20261031T0300" in captions


def test_trends_page_says_when_there_are_no_forecasts(demo_db):
    at = run_page(demo_db, "Trends")
    captions = " ".join(c.value for c in at.caption)
    assert "No recent forecasts" in captions and "not built" not in captions


# --- F19 guideline search (Assistant) --------------------------------------------------------


def test_assistant_page_searches_the_guidelines_with_citations(demo_db, monkeypatch):
    from types import SimpleNamespace

    from backend.genai.rag import index

    passage = SimpleNamespace(
        short_name="IS 10500:2012",
        clause="Table 1",
        page_from=6,
        page_to=6,
        text="pH value 6.5-8.5",
    )

    class FakeSearch:
        def search(self, query):
            found = "ph" in query.lower()
            return SimpleNamespace(found=found, passages=(passage,) if found else ())

    monkeypatch.setattr(index, "default_search", lambda: FakeSearch())
    at = run_page(demo_db, "Documents")  # S-31: search moved to its own page; same checks
    at.text_input(key="guideline_query").input("What is the pH limit?")
    at.button(key="guideline_search").click().run(timeout=60)
    assert not at.exception
    assert any("IS 10500:2012, Table 1, page 6" in m.value for m in at.markdown)
    assert any("pH value 6.5-8.5" in x.value for x in at.text)
    at.text_input(key="guideline_query").input("zebra")
    at.button(key="guideline_search").click().run(timeout=60)
    assert any("Not covered" in i.value for i in at.info)


def test_admin_page_warns_about_a_draft_knowledge_base(faulty_db, monkeypatch):
    from backend.genai.sensor_health import load_kb
    from dashboard import views

    monkeypatch.setattr(views, "load_kb", lambda: load_kb().model_copy(update={"draft": True}))
    at = run_page(faulty_db, "Admin")
    assert any("DRAFT" in w.value for w in at.warning)
