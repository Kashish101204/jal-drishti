"""Dashboard pages (F09, blueprint §10.1). Every number shown comes from the structured result or
the processed store; nothing is computed here except chart drawing (CLAUDE.md §2).

Rules every page follows:
* the IS 10500 verdict is shown before the WQI, and the WQI always carries WQI_NOTE (P-14);
* turbidity is "relative" unless calibrated to NTU; synthetic data carries a banner (app.py);
* "requires laboratory testing" parameters are always listed on the Compliance page.
"""

from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass

import plotly.graph_objects as go
import streamlit as st

from backend import store
from backend.alerts import subscribers as subs
from backend.alerts.log import alert_stats, quiet_mode_on
from backend.alerts.settings import load_alert_settings
from backend.calibration.history import calibration_set_for
from backend.compliance.engine import VERDICT_TEXT
from backend.compliance.limits import Is10500Limits
from backend.genai.anomaly_explainer import explain_event
from backend.genai.assistant import RATE_LIMITED, RateLimiter, answer_question
from backend.genai.client import client_from_env, load_llm_config
from backend.genai.prompts import LANGUAGES
from backend.genai.sensor_health import (
    SENSOR_NAME,
    diagnose,
    list_entries,
    load_kb,
    log_checklist,
    make_checklist,
    mark_done,
    render_checklist,
)
from backend.genai.tools import ToolContext
from backend.ml.classify.rules import CLASS_NOTE, classify_result
from backend.ml.forecast.models import meta_for_version, model_dir_for
from backend.ml.forecast.settings import load_forecast_settings
from backend.qc.thresholds import Thresholds
from backend.reports.pdf import PERIODS, build_report, report_filename
from backend.results import Area, NoDataError, build_structured_result
from backend.structured_result import COMPLIANCE_UNITS, DerivedName
from backend.wqi.index import WQI_NOTE
from dashboard import data

DISCLAIMER = (
    "Automated advisory from a single sensor node (pilot); not a substitute for laboratory testing."
)
RANGES = {"Last 24 hours": 86_400, "Last 3 days": 3 * 86_400, "Last 7 days": 7 * 86_400}


@dataclass
class Context:
    conn: sqlite3.Connection
    device_id: str
    area_id: str
    area_name: str
    source: str  # "real" or "synthetic"
    limits: Is10500Limits
    thresholds: Thresholds


def _result(ctx: Context):
    try:
        return build_structured_result(
            ctx.conn, ctx.device_id, source=ctx.source, area_id=ctx.area_id
        )
    except NoDataError:
        st.info(
            f"No processed readings yet for {ctx.device_id}. Start the ingestion worker "
            "(`python -m backend.ingest.worker`) or choose the synthetic demo."
        )
        return None


def _gauge(title: str, value: float | None, suffix: str, rng: tuple[float, float]) -> go.Figure:
    fig = go.Figure(
        go.Indicator(
            mode="gauge+number",
            value=value if value is not None else 0,
            number={"suffix": suffix},
            title={"text": title},
            gauge={"axis": {"range": list(rng)}},
        )
    )
    fig.update_layout(height=220, margin=dict(l=20, r=20, t=50, b=10))
    return fig


# ---------------------------------------------------------------- Live


def live(ctx: Context) -> None:
    result = _result(ctx)
    if result is None:
        return
    r = result.reading
    st.header(f"Live: {ctx.area_name}")
    st.caption(f"Device {ctx.device_id} · last reading {data.ist_text(r.ts)} · single sensor node")

    # 1. The IS 10500 verdict FIRST (P-14).
    colour, label = data.VERDICT_STYLE[result.verdict]
    st.markdown(
        f"### IS 10500 verdict: <span style='color:{colour}'>{label}</span>", unsafe_allow_html=True
    )
    st.markdown(VERDICT_TEXT[result.verdict])

    # 2. The four measured values.
    turb_is_ntu = r.turb_ntu_est is not None
    cols = st.columns(4)
    cols[0].plotly_chart(_gauge("pH", r.ph, "", (0, 14)), width="stretch")
    cols[1].plotly_chart(_gauge("TDS", r.tds_ppm, " ppm", (0, 2500)), width="stretch")
    cols[2].plotly_chart(
        _gauge(
            "Turbidity (estimated NTU)" if turb_is_ntu else "Relative turbidity",
            r.turb_ntu_est if turb_is_ntu else r.turb_rel,
            " NTU" if turb_is_ntu else " %",
            (0, 50) if turb_is_ntu else (0, 100),
        ),
        width="stretch",
    )
    cols[3].plotly_chart(_gauge("Temperature", r.temp_c, " °C", (0, 50)), width="stretch")
    flags = r.flag_names()
    st.caption("Quality flags on this reading: " + (", ".join(flags) if flags else "none"))

    # 3. Derived chemistry, each with its limitation (§5.3).
    with st.expander("Derived values (calculated, not measured)"):
        names = {
            DerivedName.EC: "EC",
            DerivedName.SALINITY: "Salinity",
            DerivedName.DO_SATURATION: "DO saturation",
        }
        for d in result.derived:
            st.markdown(f"**{names.get(d.name, d.name)}: {d.value:.2f} {d.unit}**. {d.basis}")
            st.caption(d.limitation)

    # 4. The WQI, after the verdict and always with its note (P-14).
    st.markdown("### Water Quality Index (reduced-parameter)")
    w = result.wqi
    if w is not None and w.computable:
        avg = f" · 24 h average {w.rolling_24h_avg:.1f}" if w.rolling_24h_avg is not None else ""
        st.markdown(f"**{w.value:.1f}: {w.wqi_class.value}**{avg}")
    else:
        st.markdown(f"Not computable: {w.reason if w else 'no data'}")
    st.markdown(f"_{WQI_NOTE}_")

    # 5. Sensor health today (§5.2).
    health = data.health_for_day(
        ctx.conn, ctx.device_id, r.ts, ctx.thresholds.health_day_utc_offset_s
    )
    st.markdown("### Sensor health today")
    st.dataframe(
        [
            {
                "sensor": h.parameter,
                "samples": h.samples,
                "flagged": f"{100 * h.flagged_fraction:.0f} %",
            }
            for h in health
        ],
        hide_index=True,
    )
    st.caption(DISCLAIMER)


# ---------------------------------------------------------------- Trends


def _trend_chart(
    df,
    field: str,
    title: str,
    unit: str,
    limits: Is10500Limits,
    flagged: str | None,
    events: tuple = (),
    forecast=None,
    past_forecast=None,
) -> go.Figure:
    fig = go.Figure(go.Scatter(x=df["time"], y=df[field], mode="lines", name=title))
    if past_forecast is not None and not past_forecast.empty:  # §7.4 "forecast vs actual"
        fig.add_trace(
            go.Scatter(
                x=past_forecast["time"],
                y=past_forecast["yhat"],
                mode="lines",
                name="forecast made 1 h before",
                line={"dash": "dot"},
            )
        )
    if forecast is not None and not forecast.empty:
        for column, fill in (("high", None), ("low", "tonexty")):
            fig.add_trace(
                go.Scatter(
                    x=forecast["time"],
                    y=forecast[column],
                    mode="lines",
                    line={"width": 0},
                    fill=fill,
                    fillcolor="rgba(100, 100, 100, 0.2)",
                    name=f"forecast band ({column})",
                    showlegend=False,
                )
            )
        fig.add_trace(
            go.Scatter(
                x=forecast["time"],
                y=forecast["yhat"],
                mode="lines",
                name="forecast",
                line={"dash": "dash"},
            )
        )
    for e in events:  # F11 events of this parameter, shaded (§10.1 "events overlay")
        if field in e.parameters:
            fig.add_vrect(
                x0=data.ist_datetime(e.ts_start),
                x1=data.ist_datetime(max(e.ts_end, e.ts_start + 60)),
                fillcolor="#b3261e" if e.type.value == "fault" else "#e8a33d",
                opacity=0.2,
                line_width=0,
            )
    if flagged is not None and df[flagged].any():
        bad = df[df[flagged]]
        fig.add_trace(
            go.Scatter(
                x=bad["time"],
                y=bad[field],
                mode="markers",
                name="flagged by QC",
                marker={"color": "#b3261e", "size": 7},
            )
        )
    for value, label in data.limit_lines(field, limits):
        fig.add_hline(y=value, line_dash="dash", annotation_text=f"IS 10500 {label} ({value:g})")
    fig.update_layout(
        title=title, yaxis_title=unit, height=320, margin=dict(l=20, r=20, t=50, b=20)
    )
    return fig


def trends(ctx: Context) -> None:
    st.header(f"Trends: {ctx.area_name}")
    span = st.selectbox("Time range", list(RANGES), index=0)
    end = data.latest_ts(ctx.conn, ctx.device_id)
    if end is None:
        st.info(f"No processed readings yet for {ctx.device_id}.")
        return
    df = data.load_series(ctx.conn, ctx.device_id, end - RANGES[span], end)
    st.caption(
        f"{len(df)} readings up to {data.ist_text(end)}. Red points: flagged by quality control."
    )
    turb_field = "turb_ntu_est" if df["turb_ntu_est"].notna().any() else "turb_rel"
    charts = [
        ("ph", "pH", "pH", "ph_flagged"),
        ("tds_ppm", "TDS", "ppm", "tds_flagged"),
        (
            turb_field,
            "Turbidity (estimated NTU)" if turb_field == "turb_ntu_est" else "Relative turbidity",
            "NTU" if turb_field == "turb_ntu_est" else "%",
            "turb_flagged",
        ),
        ("temp_c", "Temperature", "°C", "temp_flagged"),
    ]
    events = tuple(store.events_between(ctx.conn, ctx.device_id, end - RANGES[span], end))
    fs = load_forecast_settings(ctx.thresholds)
    latest_fc = data.latest_forecast_frame(ctx.conn, ctx.device_id, end, fs.fresh_s, fs.step_s)
    past_fc = data.past_forecast_frame(ctx.conn, ctx.device_id, end - RANGES[span], end, 1)
    # Reading field -> forecast target. A forecast of relative turbidity never goes on an NTU chart.
    targets = {column: target for target, column in fs.targets.items()}
    for field, title, unit, flagged in charts:
        target = targets.get(field)
        chart = _trend_chart(
            df,
            field,
            title,
            unit,
            ctx.limits,
            flagged,
            events,
            latest_fc[latest_fc["parameter"] == target],
            past_fc[past_fc["parameter"] == target],
        )
        st.plotly_chart(chart, width="stretch")
    if df["wqi"].notna().any():
        st.plotly_chart(
            _trend_chart(df, "wqi", "WQI (reduced-parameter)", "WQI", ctx.limits, None),
            width="stretch",
        )
        st.caption(WQI_NOTE)
    st.caption(
        "Shaded: detected events (F11; orange = change, red = sensor fault). Details on the "
        "Analytics page."
    )
    _forecast_captions(ctx, latest_fc)


def _forecast_captions(ctx: Context, latest_fc) -> None:
    """F14: what each forecast is, and honestly how good its model is (§7.4)."""
    if latest_fc.empty:
        st.caption(
            "No recent forecasts: forecasting (F14) needs several weeks of logged data before it "
            "has a model."
        )
        return
    st.caption(
        "Dashed: the latest forecast with its error band. Dotted: what was forecast 1 hour before. "
        "A forecast is a prediction, not a measurement, and never changes the IS 10500 verdict."
    )
    model_dir = model_dir_for(ctx.source)
    for version in latest_fc["model_version"].unique():
        meta = meta_for_version(model_dir, version)
        if meta is None:
            st.caption(f"Model {version}: details not found.")
            continue
        scores = ", ".join(
            f"{h} h {'yes' if beats else 'no'}" for h, beats in meta["beats_persistence"].items()
        )
        label = "PRELIMINARY, " if meta["preliminary"] else ""
        st.caption(
            f"Model {version}: {label}{meta['days']} days of {meta['source']} data; beats "
            f"persistence (last value): {scores}."
        )


# ---------------------------------------------------------------- Compliance


def compliance(ctx: Context) -> None:
    result = _result(ctx)
    if result is None:
        return
    st.header(f"IS 10500 compliance: {ctx.area_name}")
    st.caption(f"Reading of {data.ist_text(result.reading.ts)} · limits {result.limits_version}")
    colour, label = data.VERDICT_STYLE[result.verdict]
    st.markdown(f"### Verdict: <span style='color:{colour}'>{label}</span>", unsafe_allow_html=True)
    st.markdown(VERDICT_TEXT[result.verdict])

    def limit_text(lim) -> str:
        if lim is None:
            return "no relaxation"
        parts = ([f">= {lim.min:g}"] if lim.min is not None else []) + (
            [f"<= {lim.max:g}"] if lim.max is not None else []
        )
        return " and ".join(parts)

    rows = [
        {
            "parameter": row.parameter.value,
            "value": (
                ""
                if row.value is None
                else f"{row.value:.2f} {COMPLIANCE_UNITS[row.parameter]}".strip()
            ),
            "status": row.status.value,
            "acceptable": limit_text(row.limit_acceptable),
            "permissible (no alternative source)": limit_text(row.limit_permissible),
            "note": row.note or "",
        }
        for row in result.compliance
    ]
    st.dataframe(rows, hide_index=True)
    if not ctx.limits.verified_against_standard:
        st.caption("Limits not yet verified against the IS 10500:2012 text by the team (HT-18).")

    st.markdown("### Requires laboratory testing (not measured by this node)")
    for group, names in ctx.limits.not_assessed.items():
        st.markdown(f"**{group}:** " + ", ".join(names))
    st.caption(DISCLAIMER)


# ---------------------------------------------------------------- Calibration


def calibration(ctx: Context) -> None:
    st.header("Calibration")
    cals = calibration_set_for(ctx.conn, ctx.device_id, int(time.time()))
    ph_state = "fitted to buffers" if cals.ph.fitted else "initial equation (not calibrated)"
    st.markdown(
        f"**pH:** {ph_state}, {len(cals.ph.segments)} segment(s), "
        f"calibration temperature {cals.ph.calibration_temp_c:g} °C"
    )
    st.markdown(
        f"**TDS:** {'corrected' if cals.tds.fitted else 'not corrected (indicative only)'}: "
        f"k = {cals.tds.k:.4f}, offset = {cals.tds.offset:.2f} ppm"
    )
    if cals.turbidity is None:
        st.markdown("**Turbidity:** no curve, so values stay relative (%)")
    else:
        t = cals.turbidity
        st.markdown(
            f"**Turbidity:** NTU = {t.a_ntu_per_v:.3f} x V + {t.b_ntu:.3f}, "
            f"valid {t.valid_min_ntu:g}-{t.valid_max_ntu:g} NTU"
        )
    history = data.calibration_history(ctx.conn, ctx.device_id)
    st.markdown("### History")
    if history.empty:
        st.info("No calibration recorded yet (HUMAN TASKS HT-11, HT-12, HT-13).")
    else:
        st.dataframe(history[["parameter", "time", "operator", "coefficients"]], hide_index=True)
    st.caption(
        "New calibrations: `python -m scripts.calibrate ...`, then recompute with "
        "`python -m backend.pipeline --device <id> --from 0`."
    )


# ---------------------------------------------------------------- Data & export


def data_export(ctx: Context) -> None:
    st.header("Data and export")
    span = st.selectbox("Time range", list(RANGES), index=0, key="export_range")
    end = data.latest_ts(ctx.conn, ctx.device_id)
    if end is None:
        st.info(f"No processed readings yet for {ctx.device_id}.")
        return
    start = end - RANGES[span]
    tag = "SYNTHETIC_" if ctx.source == "synthetic" else ""
    c1, c2 = st.columns(2)
    c1.download_button(
        "Download raw readings (CSV)",
        data.export_csv(ctx.conn, ctx.device_id, start, end, "raw"),
        file_name=f"{tag}{ctx.device_id}_raw.csv",
        mime="text/csv",
    )
    c2.download_button(
        "Download cleaned readings (CSV)",
        data.export_csv(ctx.conn, ctx.device_id, start, end, "clean"),
        file_name=f"{tag}{ctx.device_id}_clean.csv",
        mime="text/csv",
    )
    pdf_report(ctx, end, tag)
    st.markdown("### Raw (firmware) vs calibrated (backend)")
    df = data.raw_vs_clean(ctx.conn, ctx.device_id, start, end)
    for a, b, title in [
        ("ph_firmware", "ph_calibrated", "pH"),
        ("tds_firmware", "tds_calibrated", "TDS (ppm)"),
    ]:
        fig = go.Figure(
            [
                go.Scatter(x=df["time"], y=df[a], name="firmware"),
                go.Scatter(x=df["time"], y=df[b], name="calibrated"),
            ]
        )
        fig.update_layout(title=title, height=300, margin=dict(l=20, r=20, t=50, b=20))
        st.plotly_chart(fig, width="stretch")


def pdf_report(ctx: Context, latest_ts: int, tag: str) -> None:
    """F22 PDF (§10.2) on demand. The summary paragraph is the fixed template here, so a click
    costs nothing; the G1-written summary comes with the Telegram /report and scheduled reports."""
    st.markdown("### PDF report")
    c1, c2 = st.columns(2)
    lang = c1.selectbox("Language", list(LANGUAGES), format_func=LANGUAGES.get, key="pdf_lang")
    period = c2.selectbox("Period", list(PERIODS), key="pdf_period")
    if st.button("Make PDF report"):
        area = Area(ctx.area_id, ctx.area_name, (ctx.device_id,))
        pdf, _ = build_report(
            ctx.conn,
            ctx.device_id,
            area,
            lang=lang,
            period=period,
            llm_client=None,
            source=ctx.source,
        )
        name = tag + report_filename(ctx.device_id, period, latest_ts, lang)
        st.session_state["pdf"] = (name, pdf)
    if "pdf" in st.session_state:
        name, pdf = st.session_state["pdf"]
        st.download_button(f"Download {name}", pdf, file_name=name, mime="application/pdf")


# ---------------------------------------------------------------- not built yet / read-only admin


def _not_built(name: str, feature: str, what: str):
    def page(ctx: Context) -> None:
        st.header(name)
        st.info(f"{name} is not built yet ({feature}). It will show {what}.")

    return page


def _guidance():
    """F19 document search, or None until the index is built. Imported here: ChromaDB is heavy."""
    from backend.genai.rag.index import default_search

    return default_search()


def guideline_search() -> None:
    """F19 (§8.5): the documents' own words with their citation. No AI model and no cost."""
    st.subheader("Search the guidelines")
    query = st.text_input("Question about water quality", key="guideline_query")
    if not st.button("Search", key="guideline_search") or not query.strip():
        return
    from backend.genai.rag.documents import citation

    search = _guidance()
    if search is None:
        st.info("The guideline index is not built yet: python -m backend.genai.rag.index")
        return
    result = search.search(query)
    if not result.found:
        st.info("Not covered in the guidelines I have.")
    for p in result.passages:
        st.markdown(f"**{citation(p)}**")
        st.text(p.text)
    st.caption("Quoted from the documents; not an assessment of this water.")


def assistant(ctx: Context) -> None:
    """F17 (§8.3): the same assistant as Telegram /ask, with a per-session rate limit."""
    st.header("Assistant")
    try:
        client = client_from_env()
    except ValueError as exc:  # e.g. LLM_PROVIDER=gemini without a model name
        st.error(f"AI model not usable: {exc}")
        client = None
    if client is None:
        st.info(
            "No AI model is configured (LLM_PROVIDER in .env). Questions about drinking still get "
            "the IS 10500 verdict first; other questions get a fixed answer."
        )
    st.caption(
        "Answers come only from the system's own data tools; the IS 10500 verdict is never "
        "decided by the AI. Not for medical questions."
    )
    language = st.selectbox(
        "Language", list(LANGUAGES), format_func=lambda c: LANGUAGES[c], key="assistant_lang"
    )
    history = st.session_state.setdefault("assistant_history", [])
    settings = load_llm_config().assistant
    limiter = st.session_state.setdefault(
        "assistant_limiter", RateLimiter(settings.questions_per_window, settings.window_s)
    )
    question = st.chat_input("Ask about the water")
    if question:
        if not limiter.allow("dashboard"):
            history.append((question, RATE_LIMITED[language], ()))
        else:
            tool_ctx = ToolContext(
                conn=ctx.conn,
                device_id=ctx.device_id,
                devices=(ctx.device_id,),
                area=Area(ctx.area_id, ctx.area_name, (ctx.device_id,)),
                source=ctx.source,
                thresholds=ctx.thresholds,
                guidance=_guidance(),
            )
            answer = answer_question(question, language=language, client=client, ctx=tool_ctx)
            history.append((question, answer.text, answer.tools_used))
    for asked, answered, tools in history:
        with st.chat_message("user"):
            st.markdown(asked)
        with st.chat_message("assistant"):
            st.markdown(answered)
            if tools:
                st.caption("Tools used: " + ", ".join(tools))
    guideline_search()


WEEK_S = 7 * 86_400


def analytics(ctx: Context) -> None:
    """F13 rule-based class (P-22): advisory, always after the IS 10500 verdict (§7.2)."""
    st.header("Analytics")
    result = _result(ctx)
    if result is None:
        return
    colour, label = data.VERDICT_STYLE[result.verdict]
    st.markdown(
        f"#### IS 10500 verdict: <span style='color:{colour}'>{label}</span>",
        unsafe_allow_html=True,
    )
    cls = classify_result(result)
    st.markdown(f"**Rule-based class (advisory): {cls.value if cls else 'not classified'}**")
    st.caption(CLASS_NOTE)

    span = st.selectbox("Time range", list(RANGES), index=0, key="analytics_range")
    end = result.reading.ts
    df = data.class_distribution(ctx.conn, ctx.device_id, end - RANGES[span], end)
    fig = go.Figure(go.Bar(x=df["class"], y=df["readings"]))
    fig.update_layout(
        title=f"Readings per class, {span.lower()}", height=320, margin=dict(l=20, r=20, t=50, b=20)
    )
    st.plotly_chart(fig, width="stretch")
    st.subheader("Detected events and likely causes")
    st.caption(
        "Found by the F11 detectors against the device's own previous 24 h; the cause is a likely "
        "category from the blueprint's signature table (§7.3), never a certain diagnosis."
    )
    events = data.events_table(ctx.conn, ctx.device_id, end - RANGES[span], end)
    if events.empty:
        st.info("No events in this period.")
    else:
        st.dataframe(events, width="stretch", hide_index=True)
        explain(ctx, end - RANGES[span], end)
    st.caption("An ML classifier (F13 ML part) is future work; this class comes from fixed rules.")


def explain(ctx: Context, start: int, end: int) -> None:
    """F18 (§8.4): the G3 explanation of one event, on demand. With an AI model configured, a
    click costs one or two paid calls; without one, the fixed template is shown."""
    found = store.events_between(ctx.conn, ctx.device_id, start, end)
    st.markdown("**Explain an event (G3)**")
    c1, c2 = st.columns([3, 1])
    event = c1.selectbox(
        "Event",
        found,
        format_func=lambda e: (
            f"{data.ist_text(e.ts_start)} · {', '.join(e.parameters)} · "
            f"{e.cause_category or 'no likely cause'}"
        ),
        key="g3_event",
    )
    lang = c2.selectbox("Language", list(LANGUAGES), format_func=LANGUAGES.get, key="g3_lang")
    if not st.button("Explain this event"):
        return
    try:
        client = client_from_env()
    except ValueError as exc:  # e.g. LLM_PROVIDER=gemini without a model name
        st.error(f"AI model not usable: {exc}")
        client = None
    out = explain_event(ctx.conn, ctx.device_id, event, lang, client=client)
    st.info(out.text)
    if out.source == "llm":
        st.caption(f"Written by {out.model} and checked by the validator (§8.4).")
    else:
        st.caption("Fixed template (no AI model configured, or its answer failed the checks).")


def alerts(ctx: Context) -> None:
    """F10 alert history and delivery counts. Subscriber counts only, never chat IDs (§4.3)."""
    st.header("Alerts")
    settings = load_alert_settings(ctx.thresholds)
    mode = "ON: alerts go only to the team's test group" if settings.test_mode else "OFF (live)"
    st.markdown(f"**Test mode:** {mode}")
    st.markdown(f"**Quiet mode:** {'ON' if quiet_mode_on(ctx.conn) else 'OFF'} (admins: /mute)")
    week = alert_stats(ctx.conn, int(time.time()) - WEEK_S)
    cols = st.columns(4)
    for col, (name, key) in zip(
        cols,
        [
            ("Alerts (7 days)", "alerts"),
            ("Messages", "messages"),
            ("Delivered", "delivered"),
            ("Failed or blocked", "failed"),
        ],
        strict=True,
    ):
        col.metric(name, week[key])
    history = data.alert_history(ctx.conn, 0)
    if history.empty:
        st.info("No alerts have been sent yet.")
    else:
        st.dataframe(history, width="stretch", hide_index=True)
    counts = subs.subscriber_counts(ctx.conn)
    total = counts["total"]
    st.markdown(
        f"**Subscribers:** {total['active']} active, {total['blocked']} blocked; "
        f"by area {counts['area'] or '-'}; by language {counts['language'] or '-'}"
    )


def admin(ctx: Context) -> None:
    st.header("Admin")
    st.markdown(f"**QC thresholds:** version {ctx.thresholds.version} (`config/thresholds.yaml`)")
    verified = "yes" if ctx.limits.verified_against_standard else "not yet (HT-18)"
    st.markdown(
        f"**IS 10500 limits:** version {ctx.limits.version}, "
        f"verified against the standard: {verified}"
    )
    settings = load_alert_settings(ctx.thresholds)
    st.markdown(
        f"**Alerts:** test mode {'ON' if settings.test_mode else 'OFF'}, cooldown "
        f"{settings.cooldown_s // 3600} h, CRITICAL after {settings.confirm_readings} readings "
        "(`alerts:` in `config/thresholds.yaml`)"
    )
    st.info(
        "Subscribers and quiet mode are managed in Telegram by admins (/stats, /mute, /broadcast). "
        "Areas are in `config/areas.json`."
    )
    maintenance(ctx)


def maintenance(ctx: Context) -> None:
    """F20 (§8.6): today's sensor checks from the knowledge base, and the maintenance log (P-25).

    The page shows the knowledge-base order only (no LLM call per page view); the LLM-ordered
    checklists reach admins on Telegram with the MAINTENANCE alerts.
    """
    st.subheader("Maintenance: sensor-health checklist (G5)")
    kb = load_kb()
    now = int(time.time())
    if ctx.source == "synthetic":  # the demo ends in the past: judge it at its last reading
        now = data.latest_ts(ctx.conn, ctx.device_id) or now
    if kb.draft:
        st.warning(
            f"Knowledge base {kb.version} is a DRAFT written from the blueprint's example; the "
            "team must review and extend it (HT-29, `config/maintenance_kb.yaml`)."
        )
    cases = diagnose(ctx.conn, ctx.device_id, now, kb, ctx.thresholds)
    if not cases:
        st.success("No sensor problems found right now.")
    for case in cases:
        checklist = make_checklist(case, kb, client=None, conn=ctx.conn)
        with st.expander(f"{SENSOR_NAME[case.sensor]}: {', '.join(case.symptoms)}"):
            st.text(render_checklist(checklist))
            if st.button("Save to the maintenance log", key=f"save-{case.sensor}"):
                entry_id = log_checklist(ctx.conn, checklist, ts=int(time.time()))
                st.success(f"Saved as maintenance log entry #{entry_id}.")

    st.markdown("**Maintenance log**")
    entries = list_entries(ctx.conn, ctx.device_id)
    if not entries:
        st.info("The maintenance log is empty.")
        return
    st.dataframe(
        [
            {
                "entry": e["id"],
                "made": data.ist_text(e["ts"]),
                "sensor": e["sensor"],
                "symptoms": ", ".join(e["symptoms"]),
                "checklist": ", ".join(e["checklist"]),
                "order by": e["source"],
                "status": e["status"],
                "done by": e["done_by"] or "",
                "note": e["note"] or "",
            }
            for e in entries
        ],
        width="stretch",
        hide_index=True,
    )
    open_ids = [e["id"] for e in entries if e["status"] == "open"]
    if not open_ids:
        return
    with st.form("maintenance_done"):
        entry_id = st.selectbox("Open entry", open_ids)
        done_by = st.text_input("Done by")
        note = st.text_area("What you did and found")
        if st.form_submit_button("Mark done"):
            if not done_by.strip() or not note.strip():
                st.error("Write who did it and what was found.")
            elif mark_done(
                ctx.conn, entry_id, note=note.strip(), done_by=done_by.strip(), ts=int(time.time())
            ):
                st.success(f"Entry #{entry_id} marked done.")
