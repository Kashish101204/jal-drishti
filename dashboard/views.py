"""Dashboard pages (F09, blueprint §10.1). Every number shown comes from the structured result or
the processed store; nothing is computed here except drawing (project rules §2).

Rules every page follows:
* the IS 10500 verdict is shown before the WQI, and the WQI always carries its note (P-14);
* turbidity is "relative" unless calibrated to NTU; synthetic data carries a banner (app.py);
* "requires laboratory testing" parameters are always listed on the Overview and Compliance pages;
* a status comes from a timestamp, a forecast from a stored model output; with no data there is
  an empty state, never an invented value.
"""

from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass, field, replace

import streamlit as st

from backend import store
from backend.alerts import subscribers as subs
from backend.alerts.log import alert_stats, quiet_mode_on
from backend.alerts.messages import CAUSE_TEXT, CONFIDENCE_TEXT
from backend.alerts.settings import load_alert_settings
from backend.calibration.history import calibration_set_for
from backend.compliance.limits import Is10500Limits
from backend.genai.anomaly_explainer import explain_event
from backend.genai.assistant import RATE_LIMITED, RateLimiter, answer_question
from backend.genai.client import client_from_env, load_llm_config
from backend.genai.g1_report import generate_g1_report
from backend.genai.sensor_health import (
    diagnose,
    list_entries,
    load_kb,
    log_checklist,
    make_checklist,
    mark_done,
    render_checklist,
)
from backend.genai.tools import ToolContext
from backend.ingest.worker import POLL_INTERVAL_S
from backend.ml.classify.rules import classify_result
from backend.ml.forecast.models import latest_meta, meta_for_version, model_dir_for
from backend.ml.forecast.settings import load_forecast_settings
from backend.qc.flags import fault_flagged
from backend.qc.thresholds import Thresholds
from backend.reports.pdf import PERIODS, build_report, report_content, report_filename
from backend.reports.texts import public_text
from backend.results import Area, NoDataError, build_structured_result
from backend.structured_result import COMPLIANCE_UNITS, DerivedName, Parameter, ParameterStatus
from backend.structured_result import Verdict as VerdictEnum
from backend.terms import (
    alert_severity,
    class_name,
    event_type,
    flag_text,
    lab_group,
    lab_name,
    localize_dates,
    severity_text,
    translate_basis,
    translate_limitation,
    translate_note,
    translate_wqi_reason,
    verdict_word,
)
from dashboard import charts, data, i18n, ui
from dashboard.i18n import LANGUAGE_NAMES, t

# Filters shown on the trend charts, and the longer list on Analytics and Reports.
TREND_RANGES = {
    "Last hour": 3_600,
    "Last 24 hours": 86_400,
    "Last 7 days": 7 * 86_400,
    "Last 30 days": 30 * 86_400,
}
RANGES = {
    "Last hour": 3_600,
    "Last 24 hours": 86_400,
    "Last 3 days": 3 * 86_400,
    "Last 7 days": 7 * 86_400,
    "Last 30 days": 30 * 86_400,
}
DEFAULT_RANGE = "Last 24 hours"
LIVE_WINDOW_S = 3_600  # the live charts show the last hour
SPARK_WINDOW_S = 86_400  # sensor-card sparklines show the last 24 hours
SPARK_POINTS = 96
CHANGE_WINDOW_S = 3_600  # sensor cards compare with the reading an hour earlier
MIN_CORRELATION_POINTS = 30  # below this a correlation says little, so none is shown
WEEK_S = 7 * 86_400
OVERVIEW_ACTIVITY = 7  # lines of recent activity on the Overview

STATUS_TONE = {
    ParameterStatus.ACCEPTABLE: "good",
    ParameterStatus.PERMISSIBLE_ONLY: "warn",
    ParameterStatus.EXCEEDED: "bad",
    ParameterStatus.CANNOT_ASSESS: "neutral",
}
ACTIVITY_ICON = {
    "reading": "water_drop",
    "verdict": "verified",
    "event": "troubleshoot",
    "alert": "notifications",
    "stored": "cloud_done",
    "calibration": "tune",
    "maintenance": "build",
}
FEATURE_LINKS = (
    ("Live", "sensors", "feature.live"),
    ("Analytics", "query_stats", "feature.analytics"),
    ("Forecasting", "timeline", "feature.forecasting"),
    ("Assistant", "forum", "feature.assistant"),
    ("Documents", "menu_book", "feature.documents"),
    ("Reports", "description", "feature.reports"),
)
PAGE_ICONS = {
    "Overview": ":material/dashboard:",
    "Live": ":material/sensors:",
    "Trends": ":material/show_chart:",
    "Compliance": ":material/verified:",
    "Analytics": ":material/query_stats:",
    "Forecasting": ":material/timeline:",
    "Assistant": ":material/forum:",
    "Documents": ":material/menu_book:",
    "Reports": ":material/description:",
    "Alerts": ":material/notifications:",
    "Calibration": ":material/tune:",
    "Admin": ":material/settings:",
}


@dataclass
class Context:
    conn: sqlite3.Connection
    device_id: str
    area_id: str
    area_name: str
    source: str  # "real" or "synthetic"
    limits: Is10500Limits
    thresholds: Thresholds
    db_path: str = ""
    page_links: dict = field(default_factory=dict)  # page name -> st.Page, when run from main()


def _result(ctx: Context):
    try:
        return build_structured_result(
            ctx.conn, ctx.device_id, source=ctx.source, area_id=ctx.area_id
        )
    except NoDataError:
        st.info(t("empty.no_readings", device=ctx.device_id))
        return None


def _chart(fig, key: str) -> None:
    st.plotly_chart(fig, width="stretch", config=charts.CONFIG, key=key)


def _range_control(key: str, options: dict[str, int] = TREND_RANGES) -> str:
    choice = st.segmented_control(
        t("range.label"),
        list(options),
        default=DEFAULT_RANGE,
        key=key,
        format_func=lambda r: t(f"range.{r}"),
    )
    return choice or DEFAULT_RANGE  # clicking the chosen option clears it


def _verdict_label(verdict: VerdictEnum) -> tuple[str, str]:
    colour, label = data.VERDICT_STYLE[verdict]
    return colour, label if i18n.lang() == "en" else verdict_word(verdict, i18n.lang())


def _when(ts: int) -> str:
    """A time in IST, with the month named in the chosen language."""
    return localize_dates(data.ist_text(ts), i18n.lang())


RULE_PARAMETER = {"ph": "param.pH", "tds": "param.TDS", "turbidity": "param.turbidity"}


def _rule_text(rule_id: str) -> str:
    """An alert rule such as "exceeded:ph" in words."""
    kind, _, rest = rule_id.partition(":")
    key = f"rule.{kind}"
    if key not in i18n.STRINGS["en"]:
        return rule_id
    parameter = rest.split(":")[0]
    if parameter in RULE_PARAMETER:
        return f"{t(key)}: {t(RULE_PARAMETER[parameter])}"
    return t(key)


def _sensor_text(sensor: str) -> str:
    key = f"sensor.{sensor}"
    return t(key) if key in i18n.STRINGS["en"] else sensor


def _show_verdict(ctx: Context, result, meta: str = "") -> None:
    colour, label = _verdict_label(result.verdict)
    ui.verdict_panel(t("verdict.label"), label, colour, i18n.verdict_meaning(result.verdict), meta)


def _turbidity(df=None, reading=None) -> tuple[str, str, str]:
    """(field, name, unit): "estimated NTU" only after calibration (project rules §8)."""
    calibrated = (
        reading.turb_ntu_est is not None
        if reading is not None
        else df["turb_ntu_est"].notna().any()
    )
    if calibrated:
        return "turb_ntu_est", t("param.turbidity_ntu"), "NTU"
    return "turb_rel", t("param.turbidity_rel"), "%"


def _field_names(df=None, reading=None) -> dict[str, str]:
    field_, name, _ = _turbidity(df, reading)
    return {
        "ph": t("param.pH"),
        "tds_ppm": t("param.TDS"),
        field_: name,
        "temp_c": t("param.temperature"),
        "wqi": t("param.wqi"),
    }


def _parameter_names(text: str) -> str:
    """Readable names for the column names stored on events."""
    names = {
        "ph": t("param.pH"),
        "tds_ppm": t("param.TDS"),
        "turb_rel": t("param.turbidity_rel"),
        "turb_ntu_est": t("param.turbidity_ntu"),
        "temp_c": t("param.temperature"),
    }
    return ", ".join(names.get(part, part) for part in text.split(", "))


def _chart_list(df) -> list[tuple[str, str, str, str]]:
    """(field, title, unit, flag column) of the four measured parameters."""
    turb_field, turb_name, turb_unit = _turbidity(df)
    return [
        ("ph", t("param.pH"), "pH", "ph_flagged"),
        ("tds_ppm", t("param.TDS"), "ppm", "tds_flagged"),
        (turb_field, turb_name, turb_unit, "turb_flagged"),
        ("temp_c", t("param.temperature"), "°C", "temp_flagged"),
    ]


def _links(ctx: Context) -> list[ui.LinkStatus]:
    """The status row. Every value comes from a stored timestamp; see `data.link_state`."""
    link = data.device_link(ctx.conn, ctx.device_id)
    gap_s = load_alert_settings(ctx.thresholds).data_gap_s
    now = int(time.time())
    node = data.link_state(link.last_reading_ts, now, gap_s, ctx.source)
    sync = data.link_state(link.last_ingested_ts, now, gap_s, ctx.source)
    tone = {"online": "good", "offline": "bad", "demo": "info", "no_data": "neutral"}

    def age(ts: int | None) -> str:
        if ctx.source != "real":
            return t("status.demo_note")
        return t("status.no_data_note") if ts is None else i18n.ago(now - ts)

    updated = _when(link.last_reading_ts) if link.last_reading_ts else t("status.none")
    return [
        ui.LinkStatus(
            "monitoring",
            t("status.monitoring"),
            t(f"status.monitoring.{node}"),
            t("status.readings", n=f"{link.readings:,}"),
            tone[node],
        ),
        ui.LinkStatus(
            "schedule",
            t("status.updated"),
            updated,
            t("status.demo_updated") if ctx.source != "real" else age(link.last_reading_ts),
            "info",
        ),
        ui.LinkStatus(
            "memory",
            t("status.esp32"),
            t(f"status.{node}"),
            ctx.device_id,
            tone[node],
        ),
        ui.LinkStatus(
            "cloud_sync",
            t("status.firebase"),
            t(f"status.sync.{sync}"),
            age(link.last_ingested_ts),
            tone[sync],
        ),
    ]


# ---------------------------------------------------------------- Sensor cards and WQI


def _limit_text(lim) -> str:
    if lim is None:
        return t("limit.no_relaxation")
    parts = ([f"≥ {lim.min:g}"] if lim.min is not None else []) + (
        [f"≤ {lim.max:g}"] if lim.max is not None else []
    )
    return " · ".join(parts)


def _reference(row) -> str:
    unit = COMPLIANCE_UNITS[row.parameter]
    if row.limit_acceptable is None:
        return t("ref.none")
    text = t("ref.acceptable", limit=f"{_limit_text(row.limit_acceptable)} {unit}".strip())
    if row.limit_permissible is not None:
        text += " · " + t(
            "ref.permissible", limit=f"{_limit_text(row.limit_permissible)} {unit}".strip()
        )
    return text


def _change_text(df, field_: str, digits: int) -> str:
    change = data.change_since(df, field_, CHANGE_WINDOW_S)
    if change is None:
        return t("sensor.no_change_data")
    if round(change, digits) == 0:
        return t("sensor.steady")
    arrow = "▲" if change > 0 else "▼"
    return t("sensor.change", arrow=arrow, change=f"{change:+.{digits}f}")


def _spark(df, field_: str, flag: str, label: str) -> str:
    """The last 24 h without QC-flagged readings, so one bad sample does not flatten the line."""
    good = df.loc[~df[flag]] if not df.empty else df
    if good[field_].notna().sum() < 2:
        return ""
    return ui.sparkline(data.thin_series(good, field_, SPARK_POINTS)[field_], label)


def _sensor_cards(ctx: Context, result) -> None:
    r = result.reading
    df = data.load_series(ctx.conn, ctx.device_id, r.ts - SPARK_WINDOW_S, r.ts)
    rows = {row.parameter: row for row in result.compliance}
    turb_field, turb_name, turb_unit = _turbidity(reading=r)

    def status(parameter: Parameter, sensor: str) -> tuple[str, str]:
        if fault_flagged(r.quality_flag, sensor):
            return t("sensor.flagged"), "warn"
        row = rows[parameter]
        return t(f"status.{row.status.value}"), STATUS_TONE[row.status]

    def card(name, symbol, value, unit, digits, field_, flag, pill, reference) -> ui.SensorCard:
        return ui.SensorCard(
            name=name,
            icon=symbol,
            value="–" if value is None else f"{value:.{digits}f}",
            unit=unit,
            status=pill[0],
            tone=pill[1],
            change=_change_text(df, field_, digits),
            spark=_spark(df, field_, flag, t("sensor.spark_label", name=name)),
            no_spark=t("sensor.no_trend"),
            reference=reference,
        )

    turb_value = r.turb_ntu_est if turb_field == "turb_ntu_est" else r.turb_rel
    turb_ref = (
        _reference(rows[Parameter.TURBIDITY])
        if turb_field == "turb_ntu_est"
        else t("ref.turbidity_relative")
    )
    ui.sensor_cards(
        [
            card(
                t("param.pH"),
                "water_drop",
                r.ph,
                "",
                2,
                "ph",
                "ph_flagged",
                status(Parameter.PH, "ph"),
                _reference(rows[Parameter.PH]),
            ),
            card(
                t("param.TDS"),
                "grain",
                r.tds_ppm,
                "ppm",
                0,
                "tds_ppm",
                "tds_flagged",
                status(Parameter.TDS, "tds"),
                _reference(rows[Parameter.TDS]),
            ),
            card(
                turb_name,
                "blur_on",
                turb_value,
                turb_unit,
                1,
                turb_field,
                "turb_flagged",
                status(Parameter.TURBIDITY, "turbidity"),
                turb_ref,
            ),
            card(
                t("param.temperature"),
                "device_thermostat",
                r.temp_c,
                "°C",
                1,
                "temp_c",
                "temp_flagged",
                (
                    (t("sensor.flagged"), "warn")
                    if fault_flagged(r.quality_flag, "temperature")
                    else (t("sensor.measured"), "info")
                ),
                t("ref.temperature"),
            ),
        ]
    )


def _wqi_section(ctx: Context, result, key: str) -> None:
    """After the verdict, and always with its note (P-14)."""
    w = result.wqi
    ui.section_head(t("wqi.heading"), t("wqi.subtitle"))
    if w is None or not w.computable:
        reason = translate_wqi_reason(w.reason, i18n.lang()) if w else t("status.none")
        ui.show(
            f'<div class="card"><div class="card-title">{ui.icon("info")}'
            f"{ui.esc(t('wqi.not_computable'))}</div>"
            f'<div class="card-body">{ui.esc(reason)}</div>'
            f'<div class="note">{ui.esc(i18n.wqi_note())}</div></div>'
        )
        return
    left, right = st.columns([5, 7], gap="medium")
    with left:
        _chart(charts.wqi_gauge(w.value), f"wqi-gauge-{key}")
    values = {
        Parameter.PH: result.reading.ph,
        Parameter.TDS: result.reading.tds_ppm,
        Parameter.TURBIDITY: result.reading.turb_ntu_est,
    }
    rows = data.wqi_contributions(values, w.parameters_used, ctx.limits)
    total = sum(abs(row.points) for row in rows) or 1.0
    meters = "".join(
        f'<div class="meter"><div class="meter-head">'
        f"<span>{ui.esc(t(f'param.{row.parameter.value}'))}</span>"
        f"<span>{ui.esc(t('wqi.points', points=f'{row.points:.1f}'))}</span></div>"
        f'<div class="meter-track"><div class="meter-fill" '
        f'style="width:{100 * abs(row.points) / total:.0f}%"></div></div></div>'
        for row in rows
    )
    average = (
        t("wqi.average", average=f"{w.rolling_24h_avg:.1f}")
        if w.rolling_24h_avg is not None
        else ""
    )
    with right:
        ui.show(
            f'<div class="card"><div class="wqi-score">'
            f"{ui.esc(t('wqi.score', value=f'{w.value:.1f}', cls=t(f'wqi.{w.wqi_class.value}')))}"
            f'</div><div class="card-body">{ui.esc(t("wqi.scale"))} {ui.esc(average)}</div>'
            f'<div class="eyebrow" style="margin-top:.9rem">{ui.esc(t("wqi.contributions"))}</div>'
            f'{meters}<div class="note">{ui.esc(i18n.wqi_note())}</div></div>'
        )


def _lab_list(ctx: Context) -> None:
    with st.expander(t("lab.heading")):
        st.markdown(i18n.lab_intro())
        lang = i18n.lang()
        for group, names in ctx.limits.not_assessed.items():
            st.markdown(
                f"**{lab_group(group, lang)}:** " + ", ".join(lab_name(n, lang) for n in names)
            )


# ---------------------------------------------------------------- Overview


def overview(ctx: Context) -> None:
    ui.hero(
        t("nav.Overview"),
        t("overview.title", area=ctx.area_name),
        t("overview.lede"),
        _links(ctx),
    )
    result = _result(ctx)
    if result is None:
        return
    _show_verdict(
        ctx,
        result,
        t("verdict.meta", time=_when(result.reading.ts), n=_lab_count(ctx)),
    )
    _lab_list(ctx)
    ui.section_head(t("overview.sensors"), t("overview.sensors_note"))
    _sensor_cards(ctx, result)
    _wqi_section(ctx, result, "overview")

    ui.section_head(t("trends.heading"), t("trends.subtitle"))
    c1, c2 = st.columns([3, 3], gap="medium")
    with c1:
        span = _range_control("overview_range")
    end = result.reading.ts
    df = data.load_series(ctx.conn, ctx.device_id, end - TREND_RANGES[span], end)
    choices = _chart_list(df) + [("wqi", t("param.wqi"), "WQI", None)]
    by_field = {c[0]: c for c in choices}
    with c2:
        chosen = st.segmented_control(
            t("trends.parameter"),
            list(by_field),
            default="ph",
            key="overview_parameter",
            format_func=lambda f: by_field[f][1],
        )
    field_, title, unit, flag = by_field[chosen or "ph"]
    if df[field_].notna().any():
        events = tuple(store.events_between(ctx.conn, ctx.device_id, end - TREND_RANGES[span], end))
        _chart(
            charts.trend(df, field_, title, unit, ctx.limits, flag, events),
            "overview-trend",
        )
    else:
        ui.empty_state("show_chart", t("trends.empty_title"), t("trends.empty_text"))

    left, right = st.columns(2, gap="medium")
    with left:
        ui.section_head(t("activity.heading"), t("activity.subtitle"))
        _activity(ctx, end, OVERVIEW_ACTIVITY)
    with right:
        ui.section_head(t("overview.explore"), t("overview.explore_note"))
        _feature_links(ctx)


def _lab_count(ctx: Context) -> int:
    return sum(len(names) for names in ctx.limits.not_assessed.values())


def _activity(ctx: Context, end: int, limit: int = data.ACTIVITY_LIMIT) -> None:
    items = data.recent_activity(ctx.conn, ctx.device_id, end, limit)
    if not items:
        ui.empty_state("history", t("activity.empty_title"), t("activity.empty_text"))
        return
    now = int(time.time())

    def detail(item: data.Activity) -> str:
        if item.kind in ("reading", "verdict"):
            return _verdict_label(VerdictEnum(item.detail))[1]
        if item.kind == "stored":
            return t("activity.stored_detail", n=item.detail)
        if item.kind == "event":
            return _parameter_names(item.detail)
        if item.kind == "alert":
            level, _, rule = item.detail.partition(": ")
            return f"{alert_severity(level, i18n.lang())}: {_rule_text(rule)}"
        if item.kind == "maintenance":
            sensor, _, status = item.detail.partition(": ")
            key = f"maintenance.status.{status}"
            words = t(key) if key in i18n.STRINGS["en"] else status
            return f"{_sensor_text(sensor)}: {words}"
        return item.detail

    ui.activity_list(
        (
            ACTIVITY_ICON[item.kind],
            t(f"activity.{item.kind}"),
            detail(item),
            _when(item.ts) if ctx.source != "real" else i18n.ago(now - item.ts),
        )
        for item in items
    )


def _feature_links(ctx: Context) -> None:
    for page, symbol, text in FEATURE_LINKS:
        if page in ctx.page_links:
            st.page_link(
                ctx.page_links[page],
                label=f"{t(f'nav.{page}')}: {t(text)}",
                icon=f":material/{symbol}:",
            )
        else:
            st.markdown(f"**{t(f'nav.{page}')}**: {t(text)}")


# ---------------------------------------------------------------- Live


def live(ctx: Context) -> None:
    ui.page_head(t("nav.Live"), t("live.subtitle", area=ctx.area_name), t("section.monitoring"))
    # Real data refreshes as often as the worker polls Firebase; a demo database never changes.
    refresh = POLL_INTERVAL_S if ctx.source == "real" else None
    st.fragment(_live_panel, run_every=refresh)(ctx)


def _live_panel(ctx: Context) -> None:
    """Opens its own connection: a timed rerun of this part happens after render() has closed
    the page's connection."""
    conn = store.connect(ctx.db_path) if ctx.db_path else ctx.conn
    try:
        _live_body(replace(ctx, conn=conn))
    finally:
        if ctx.db_path:
            conn.close()


def _live_body(ctx: Context) -> None:
    ui.show(f'<div style="margin-bottom:1rem">{_status_row(ctx)}</div>')
    result = _result(ctx)
    if result is None:
        return
    r = result.reading

    # 1. The IS 10500 verdict FIRST (P-14).
    _show_verdict(ctx, result, t("live.meta", time=_when(r.ts), device=ctx.device_id))

    # 2. The four measured values.
    turb_field, turb_name, turb_unit = _turbidity(reading=r)
    acceptable = {
        Parameter.PH: ctx.limits.parameters["ph"].acceptable,
        Parameter.TDS: ctx.limits.parameters["tds"].acceptable,
        Parameter.TURBIDITY: ctx.limits.parameters["turbidity"].acceptable,
    }

    def zone(parameter: Parameter) -> tuple[float, float]:
        lim = acceptable[parameter]
        return (lim.min if lim.min is not None else 0.0, lim.max)

    cols = st.columns(4)
    gauges = [
        charts.sensor_gauge(t("param.pH"), r.ph, "", (0, 14), 2, zone(Parameter.PH)),
        charts.sensor_gauge(t("param.TDS"), r.tds_ppm, " ppm", (0, 2500), 0, zone(Parameter.TDS)),
        charts.sensor_gauge(
            turb_name,
            r.turb_ntu_est if turb_field == "turb_ntu_est" else r.turb_rel,
            f" {turb_unit}",
            (0, 50) if turb_field == "turb_ntu_est" else (0, 100),
            1,
            zone(Parameter.TURBIDITY) if turb_field == "turb_ntu_est" else None,
        ),
        charts.sensor_gauge(t("param.temperature"), r.temp_c, " °C", (0, 50), 1),
    ]
    for i, (col, gauge) in enumerate(zip(cols, gauges, strict=True)):
        with col:
            _chart(gauge, f"live-gauge-{i}")
    flags = r.flag_names()
    shown = flag_text(flags, i18n.lang()) if flags else t("live.flags_none")
    st.caption(t("live.flags", flags=shown))

    # 3. The WQI, after the verdict and always with its note (P-14).
    _wqi_section(ctx, result, "live")

    # 4. The last hour, reading by reading.
    ui.section_head(t("live.charts"), t("live.charts_note"))
    df = data.load_series(ctx.conn, ctx.device_id, r.ts - LIVE_WINDOW_S, r.ts)
    plots = _chart_list(df)
    for row in (plots[:2], plots[2:]):
        for col, (field_, title, unit, flag) in zip(st.columns(2), row, strict=True):
            with col:
                _chart(
                    charts.trend(df, field_, title, unit, ctx.limits, flag),
                    f"live-{field_}",
                )

    # 5. Sensor health today (§5.2).
    ui.section_head(t("live.health"), t("live.health_note"))
    health = data.health_for_day(
        ctx.conn, ctx.device_id, r.ts, ctx.thresholds.health_day_utc_offset_s
    )
    ui.tiles(
        (
            t(f"sensor.{h.parameter}"),
            f"{100 * h.flagged_fraction:.0f} %",
            t("live.health_samples", n=h.samples),
        )
        for h in health
    )

    # 6. Derived chemistry, each with its limitation (§5.3).
    with st.expander(t("live.derived")):
        names = {
            DerivedName.EC: "EC",
            DerivedName.SALINITY: t("live.salinity"),
            DerivedName.DO_SATURATION: t("live.do_saturation"),
        }
        for d in result.derived:
            st.markdown(
                f"**{names.get(d.name, d.name)}: {d.value:.2f} {d.unit}**. "
                + translate_basis(public_text(d.basis), i18n.lang())
            )
            st.caption(translate_limitation(d.limitation, i18n.lang()))
    st.caption(i18n.disclaimer())


def _status_row(ctx: Context) -> str:
    """The status tiles on a light page: the same values as the Overview hero."""
    return (
        '<div class="grid tight">'
        + "".join(
            f'<div class="card"><div class="tile-label">{ui.icon(s.icon)} {ui.esc(s.label)}</div>'
            f'<div style="margin-top:.35rem">'
            f"{ui.pill(s.value, {'bad': 'bad', 'good': 'good'}.get(s.tone, 'info'))}</div>"
            f'<div class="tile-note" style="margin-top:.3rem">{ui.esc(s.note)}</div></div>'
            for s in _links(ctx)
        )
        + "</div>"
    )


# ---------------------------------------------------------------- Trends


def trends(ctx: Context) -> None:
    ui.page_head(t("nav.Trends"), t("trends.page_subtitle"), t("section.monitoring"))
    span = _range_control("trends_range")
    end = data.latest_ts(ctx.conn, ctx.device_id)
    if end is None:
        st.info(t("empty.no_readings", device=ctx.device_id))
        return
    start = end - TREND_RANGES[span]
    df = data.load_series(ctx.conn, ctx.device_id, start, end)
    st.caption(t("trends.caption", n=f"{len(df):,}", time=_when(end)))
    if df.empty:
        ui.empty_state("show_chart", t("trends.empty_title"), t("trends.empty_text"))
        return
    events = tuple(store.events_between(ctx.conn, ctx.device_id, start, end))
    fs = load_forecast_settings(ctx.thresholds)
    latest_fc = data.latest_forecast_frame(ctx.conn, ctx.device_id, end, fs.fresh_s, fs.step_s)
    past_fc = data.past_forecast_frame(ctx.conn, ctx.device_id, start, end, 1)
    # Reading field -> forecast target. A forecast of relative turbidity never goes on an NTU chart.
    targets = {column: target for target, column in fs.targets.items()}
    plots = _chart_list(df)
    for row in (plots[:2], plots[2:]):
        for col, (field_, title, unit, flag) in zip(st.columns(2), row, strict=True):
            target = targets.get(field_)
            with col:
                _chart(
                    charts.trend(
                        df,
                        field_,
                        title,
                        unit,
                        ctx.limits,
                        flag,
                        events,
                        latest_fc[latest_fc["parameter"] == target],
                        past_fc[past_fc["parameter"] == target],
                    ),
                    f"trend-{field_}",
                )
    if df["wqi"].notna().any():
        _chart(
            charts.trend(df, "wqi", t("param.wqi"), "WQI", ctx.limits, None),
            "trend-wqi",
        )
        st.caption(i18n.wqi_note())
    st.caption(t("trends.events_note"))
    _forecast_captions(ctx, latest_fc)


def _model_lines(ctx: Context, frame) -> list[str]:
    """What each forecast's model is. The baseline comparison lives in docs/evaluation.md."""
    lines = []
    model_dir = model_dir_for(ctx.source)
    for version in frame["model_version"].unique():
        meta = meta_for_version(model_dir, version)
        if meta is None:
            lines.append(t("forecast.model_unknown", version=version))
            continue
        label = t("forecast.preliminary") if meta["preliminary"] else ""
        lines.append(
            t(
                "forecast.model",
                version=version,
                label=label,
                days=meta["days"],
                source=t(f"forecast.source.{meta['source']}"),
            )
        )
    return lines


def _forecast_captions(ctx: Context, latest_fc) -> None:
    if latest_fc.empty:
        st.caption(t("forecast.none"))
        return
    st.caption(t("forecast.note"))
    for line in _model_lines(ctx, latest_fc):
        st.caption(line)


# ---------------------------------------------------------------- Compliance


def compliance(ctx: Context) -> None:
    ui.page_head(
        t("nav.Compliance"),
        t("compliance.subtitle", area=ctx.area_name),
        t("section.monitoring"),
    )
    result = _result(ctx)
    if result is None:
        return
    _show_verdict(
        ctx,
        result,
        t(
            "compliance.meta",
            time=_when(result.reading.ts),
            version=result.limits_version,
        ),
    )
    rows = [
        (
            t(f"param.{row.parameter.value}"),
            (
                "–"
                if row.value is None
                else f"{row.value:.2f} {COMPLIANCE_UNITS[row.parameter]}".strip()
            ),
            ui.pill(t(f"status.{row.status.value}"), STATUS_TONE[row.status]),
            _limit_text(row.limit_acceptable),
            _limit_text(row.limit_permissible),
            translate_note(row.note, i18n.lang()) if row.note else "",
        )
        for row in result.compliance
    ]
    ui.show(
        ui.table(
            (
                t("compliance.parameter"),
                t("compliance.value"),
                t("compliance.status"),
                t("compliance.acceptable"),
                t("compliance.permissible"),
                t("compliance.note"),
            ),
            rows,
            raw_cols=(2,),
        )
    )
    if not ctx.limits.verified_against_standard:
        st.caption(t("compliance.unverified"))

    ui.section_head(t("lab.heading"), i18n.lab_intro())
    ui.info_cards(
        (
            "biotech",
            lab_group(group, i18n.lang()),
            ", ".join(lab_name(n, i18n.lang()) for n in names),
        )
        for group, names in ctx.limits.not_assessed.items()
    )
    st.caption(i18n.disclaimer())


# ---------------------------------------------------------------- Calibration


def _calibration_summary(ctx: Context) -> None:
    cals = calibration_set_for(ctx.conn, ctx.device_id, int(time.time()))
    ph_state = t("calibration.ph_fitted") if cals.ph.fitted else t("calibration.ph_initial")
    turbidity = (
        t("calibration.turbidity_none")
        if cals.turbidity is None
        else (
            f"NTU = {cals.turbidity.a_ntu_per_v:.3f} x V + {cals.turbidity.b_ntu:.3f}, "
            + t(
                "calibration.valid",
                low=f"{cals.turbidity.valid_min_ntu:g}",
                high=f"{cals.turbidity.valid_max_ntu:g}",
            )
        )
    )
    tds_state = t("calibration.tds_fitted") if cals.tds.fitted else t("calibration.tds_initial")
    ui.info_cards(
        [
            (
                "water_drop",
                t("param.pH"),
                t(
                    "calibration.ph",
                    state=ph_state,
                    segments=len(cals.ph.segments),
                    temp=f"{cals.ph.calibration_temp_c:g}",
                ),
            ),
            (
                "grain",
                t("param.TDS"),
                t(
                    "calibration.tds_line",
                    state=tds_state,
                    k=f"{cals.tds.k:.4f}",
                    offset=f"{cals.tds.offset:.2f}",
                ),
            ),
            ("blur_on", t("param.turbidity"), turbidity),
        ]
    )


def calibration(ctx: Context) -> None:
    ui.page_head(t("nav.Calibration"), t("calibration.subtitle"), t("section.operations"))
    _calibration_summary(ctx)
    ui.section_head(t("calibration.history"))
    history = data.calibration_history(ctx.conn, ctx.device_id)
    if history.empty:
        ui.empty_state("tune", t("calibration.empty_title"), t("calibration.empty_text"))
    else:
        table = history[["parameter", "ts", "operator", "coefficients"]].copy()
        table["parameter"] = table["parameter"].map(
            lambda p: t(RULE_PARAMETER.get(p, "param.pH")) if p in RULE_PARAMETER else p
        )
        table["ts"] = table["ts"].map(lambda ts: _when(int(ts)))
        table.columns = [
            t("col.parameter"),
            t("col.time"),
            t("col.operator"),
            t("col.coefficients"),
        ]
        st.dataframe(table, hide_index=True)


# ---------------------------------------------------------------- Reports and data export


def _report_area(ctx: Context) -> Area:
    return Area(ctx.area_id, ctx.area_name, (ctx.device_id,))


def _report_preview(ctx: Context, lang: str, period: str) -> str:
    """The report as HTML, from the same `report_content` the PDF is drawn from, so the preview
    and the file carry the same numbers. No AI call: the summary is the fixed template here."""
    result = build_structured_result(
        ctx.conn,
        ctx.device_id,
        source=ctx.source,
        area_id=ctx.area_id,
        window_s=PERIODS[period],
    )
    summary = generate_g1_report(result, lang, client=None, conn=ctx.conn, area_name=ctx.area_name)
    content = report_content(
        result, lang=lang, period=period, area_name=ctx.area_name, summary=summary
    )
    parts = [f"<h2>{ui.esc(content.title)}</h2>"]
    parts += [f'<p class="report-meta">{ui.esc(line)}</p>' for line in content.meta]
    if content.banner:
        parts.append(f'<div class="report-banner">{ui.esc(content.banner)}</div>')
    for section in content.sections:
        parts.append(f"<h3>{ui.esc(section.heading)}</h3>")
        parts += [f"<p>{ui.esc(p)}</p>" for p in section.paragraphs]
        if section.table:
            parts.append(ui.table(section.table[0], section.table[1:]))
        parts += [f"<p>{ui.esc(p)}</p>" for p in section.after]
    return f'<article class="report-paper">{"".join(parts)}</article>'


def reports(ctx: Context) -> None:
    ui.page_head(t("nav.Reports"), t("reports.subtitle"), t("section.operations"))
    end = data.latest_ts(ctx.conn, ctx.device_id)
    if end is None:
        st.info(t("empty.no_readings", device=ctx.device_id))
        return
    tag = "SYNTHETIC_" if ctx.source == "synthetic" else ""
    pdf_report(ctx, end, tag)

    ui.section_head(t("reports.data_heading"), t("reports.data_note"))
    span = st.selectbox(
        t("range.label"),
        list(RANGES),
        index=list(RANGES).index(DEFAULT_RANGE),
        key="export_range",
        format_func=lambda r: t(f"range.{r}"),
    )
    start = end - RANGES[span]
    c1, c2 = st.columns(2)
    c1.download_button(
        t("reports.raw_csv"),
        data.export_csv(ctx.conn, ctx.device_id, start, end, "raw"),
        file_name=f"{tag}{ctx.device_id}_raw.csv",
        mime="text/csv",
        icon=":material/download:",
        width="stretch",
    )
    c2.download_button(
        t("reports.clean_csv"),
        data.export_csv(ctx.conn, ctx.device_id, start, end, "clean"),
        file_name=f"{tag}{ctx.device_id}_clean.csv",
        mime="text/csv",
        icon=":material/download:",
        width="stretch",
    )
    ui.section_head(t("reports.raw_heading"), t("reports.raw_note"))
    df = data.raw_vs_clean(ctx.conn, ctx.device_id, start, end)
    c3, c4 = st.columns(2)
    with c3:
        _chart(
            charts.raw_vs_calibrated(df, "ph_firmware", "ph_calibrated", t("param.pH")),
            "raw-ph",
        )
    with c4:
        _chart(
            charts.raw_vs_calibrated(df, "tds_firmware", "tds_calibrated", t("param.TDS"), "ppm"),
            "raw-tds",
        )


def pdf_report(ctx: Context, latest_ts: int, tag: str) -> None:
    """F22 PDF (§10.2) on demand. The summary paragraph is the fixed template here, so a click
    costs nothing; the G1-written summary comes with the Telegram /report and scheduled reports."""
    ui.section_head(t("reports.pdf_heading"), t("reports.pdf_note"))
    languages = list(LANGUAGE_NAMES)
    c1, c2 = st.columns(2)
    lang = c1.selectbox(
        t("reports.language"),
        languages,
        index=languages.index(i18n.lang()),
        format_func=LANGUAGE_NAMES.get,
        key="pdf_lang",
    )
    period = c2.selectbox(
        t("reports.period"),
        list(PERIODS),
        format_func=lambda p: t(f"reports.{p}"),
        key="pdf_period",
    )
    choice = (lang, period, latest_ts)
    c3, c4 = st.columns(2)
    if c3.button(t("reports.make"), icon=":material/picture_as_pdf:", width="stretch"):
        pdf, _ = build_report(
            ctx.conn,
            ctx.device_id,
            _report_area(ctx),
            lang=lang,
            period=period,
            llm_client=None,
            source=ctx.source,
        )
        name = tag + report_filename(ctx.device_id, period, latest_ts, lang)
        st.session_state["pdf"] = (name, pdf)
        st.session_state["pdf_choice"] = choice
    # Only a file made with the settings now on screen: never an English PDF under a Punjabi choice.
    if "pdf" in st.session_state and st.session_state.get("pdf_choice") == choice:
        name, pdf = st.session_state["pdf"]
        c4.download_button(
            t("reports.download", name=name),
            pdf,
            file_name=name,
            mime="application/pdf",
            icon=":material/download:",
            width="stretch",
        )
    ui.section_head(t("reports.preview"))
    ui.show(_report_preview(ctx, lang, period))


# ---------------------------------------------------------------- Forecasting


def forecasting(ctx: Context) -> None:
    """F14 (§7.4): stored model outputs only. Without any, this page says so and draws no chart."""
    ui.page_head(t("nav.Forecasting"), t("forecast.subtitle"), t("section.intelligence"))
    fs = load_forecast_settings(ctx.thresholds)
    ui.info_cards(
        [
            ("neurology", t("forecast.how_model"), t("forecast.how_model_text")),
            ("schedule", t("forecast.how_horizon"), t("forecast.how_horizon_text")),
            ("gavel", t("forecast.how_verdict"), t("forecast.how_verdict_text")),
        ]
    )
    end = data.latest_ts(ctx.conn, ctx.device_id)
    if end is None:
        st.info(t("empty.no_readings", device=ctx.device_id))
        return
    latest = data.latest_forecast_frame(ctx.conn, ctx.device_id, end, fs.fresh_s, fs.step_s)
    if latest.empty:
        st.info(t("forecast.none"))
        return

    longest = max(fs.horizons_h)
    hours = st.segmented_control(
        t("forecast.horizon"),
        list(range(1, longest + 1)),
        default=longest,
        key="forecast_horizon",
        format_func=lambda h: t("forecast.hours", h=h),
    )
    hours = hours or longest
    history_start = end - SPARK_WINDOW_S
    df = data.load_series(ctx.conn, ctx.device_id, history_start, end)
    past = data.past_forecast_frame(ctx.conn, ctx.device_id, history_start, end, hours)
    names = _field_names(df)
    units = {"ph": "pH", "tds": "ppm", "turbidity": "%"}
    flags = {"ph": "ph_flagged", "tds": "tds_flagged", "turbidity": "turb_flagged"}
    tiles = []
    drawn = []
    for target, column in fs.targets.items():
        rows = latest[latest["parameter"] == target]
        if rows.empty:
            continue
        made_at = rows["made_at"].iloc[0]
        ahead = rows[rows["target_ts"] <= made_at + hours * 3600]
        point = rows[rows["target_ts"] == made_at + hours * 3600]
        name = names.get(column, column)
        if not point.empty:
            p = point.iloc[0]
            tiles.append(
                (
                    t("forecast.tile", name=name, h=hours),
                    f"{p['yhat']:.2f} {units[target]}",
                    t(
                        "forecast.range",
                        low=f"{p['low']:.2f}",
                        high=f"{p['high']:.2f}",
                        time=_when(int(p["target_ts"])),
                    ),
                )
            )
        drawn.append((target, column, name, ahead))
    ui.tiles(tiles, tight=False)
    for target, column, name, ahead in drawn:
        _chart(
            charts.trend(
                df,
                column,
                name,
                units[target],
                ctx.limits,
                flags[target],
                forecast=ahead,
                past_forecast=past[past["parameter"] == target],
                past_hours=hours,
            ),
            f"forecast-{target}",
        )
    st.caption(t("forecast.note"))
    for line in _model_lines(ctx, latest):
        st.caption(line)


# ---------------------------------------------------------------- Assistant and documents


def _guidance():
    """F19 document search, or None until the index is built. Imported here: ChromaDB is heavy,
    and the slim cloud build (P-30) leaves it out, so search is then reported as unavailable."""
    try:
        from backend.genai.rag.index import default_search
    except ImportError:
        return None
    return default_search()


def _ask(question: str) -> None:
    st.session_state["assistant_pending"] = question


def assistant(ctx: Context) -> None:
    """F17 (§8.3): the same assistant as Telegram /ask, with a per-session rate limit."""
    ui.page_head(t("nav.Assistant"), t("assistant.subtitle"), t("section.intelligence"))
    try:
        client = client_from_env()
    except ValueError:  # e.g. LLM_PROVIDER=gemini without a model name
        client = None
    if client is None:
        st.info(t("assistant.no_model"))
    languages = list(LANGUAGE_NAMES)
    c1, _ = st.columns([1, 3])
    language = c1.selectbox(
        t("assistant.language"),
        languages,
        index=languages.index(i18n.lang()),
        format_func=LANGUAGE_NAMES.get,
        key="assistant_lang",
    )
    history = st.session_state.setdefault("assistant_history", [])
    settings = load_llm_config().assistant
    limiter = st.session_state.setdefault(
        "assistant_limiter", RateLimiter(settings.questions_per_window, settings.window_s)
    )
    question = st.chat_input(t("assistant.placeholder"))
    question = question or st.session_state.pop("assistant_pending", None)
    if question:
        if not limiter.allow("dashboard"):
            history.append((question, RATE_LIMITED[language], ()))
        else:
            tool_ctx = ToolContext(
                conn=ctx.conn,
                device_id=ctx.device_id,
                devices=(ctx.device_id,),
                area=_report_area(ctx),
                source=ctx.source,
                thresholds=ctx.thresholds,
                guidance=_guidance(),
            )
            with st.spinner(t("assistant.thinking")):
                answer = answer_question(question, language=language, client=client, ctx=tool_ctx)
            history.append((question, answer.text, answer.tools_used))
    if not history:
        ui.empty_state("forum", t("assistant.empty_title"), t("assistant.empty_text"))
        ui.section_head(t("assistant.suggested"))
        columns = st.columns(2)
        for i in range(4):
            text = t(f"assistant.suggest.{i}")
            columns[i % 2].button(
                text, key=f"suggest-{i}", on_click=_ask, args=(text,), width="stretch"
            )
    for asked, answered, tools in history:
        with st.chat_message("user"):
            st.markdown(asked)
        with st.chat_message("assistant"):
            st.markdown(answered)
            if tools:
                st.caption(t("assistant.tools", tools=", ".join(tools)))
    st.caption(t("assistant.note"))


def _document_cards() -> list[tuple[str, str, str]]:
    from backend.genai.rag.documents import NOTES_PATH, read_notes
    from scripts.fetch_public_sources import MANIFEST, load_manifest

    cards = [
        ("menu_book", s.short_name, f"{s.title}. {s.publisher}.")
        for s in load_manifest(MANIFEST)
        if s.use == "F19" and not s.blocked_until
    ]
    if NOTES_PATH.exists() and not read_notes(NOTES_PATH).draft:
        cards.append(("edit_note", t("documents.notes_name"), t("documents.notes_text")))
    return cards


def documents(ctx: Context) -> None:
    """F19 (§8.5): the documents' own words with their citation. No AI model and no cost."""
    ui.page_head(t("nav.Documents"), t("documents.subtitle"), t("section.intelligence"))
    guideline_search()
    ui.section_head(t("documents.library"), t("documents.library_note"))
    ui.info_cards(_document_cards())


def guideline_search() -> None:
    with st.form("guideline_form", border=False):
        c1, c2 = st.columns([5, 1], vertical_alignment="bottom")
        query = c1.text_input(
            t("documents.query"), key="guideline_query", placeholder=t("documents.placeholder")
        )
        pressed = c2.form_submit_button(
            t("documents.search"), key="guideline_search", width="stretch"
        )
    if not pressed or not query.strip():
        return
    from backend.genai.rag.documents import citation

    search = _guidance()
    if search is None:
        st.info(t("documents.no_index"))
        return
    with st.spinner(t("documents.searching")):  # the first search loads the embedding model
        result = search.search(query)
    if not result.found:
        st.info(t("documents.not_covered"))
    for p in result.passages:
        ui.show(f'<div class="citation">{ui.icon("format_quote")}{ui.esc(citation(p))}</div>')
        st.text(p.text)
    if result.found:
        st.caption(t("documents.quoted"))


# ---------------------------------------------------------------- Analytics


def analytics(ctx: Context) -> None:
    """F13 rule-based class (P-22): advisory, always after the IS 10500 verdict (§7.2)."""
    ui.page_head(t("nav.Analytics"), t("analytics.subtitle"), t("section.intelligence"))
    result = _result(ctx)
    if result is None:
        return
    colour, label = _verdict_label(result.verdict)
    cls = classify_result(result)
    class_shown = class_name(cls.value, i18n.lang()) if cls else t("analytics.no_class")
    c1, c2 = st.columns(2)
    with c1:  # the verdict first, as its own block (§7.2)
        ui.show(
            f'<div class="card"><div class="tile-label">{ui.esc(t("verdict.label"))}</div>'
            f'<div class="tile-value" style="color:{colour}">{ui.esc(label)}</div></div>'
        )
    with c2:
        ui.show(
            f'<div class="card"><div class="tile-label">{ui.esc(t("analytics.class"))}</div>'
            f'<div class="tile-value">{ui.esc(class_shown)}</div>'
            "</div>"
        )
    st.caption(i18n.class_note())

    span = st.selectbox(
        t("range.label"),
        list(RANGES),
        index=list(RANGES).index(DEFAULT_RANGE),
        key="analytics_range",
        format_func=lambda r: t(f"range.{r}"),
    )
    end = result.reading.ts
    start = end - RANGES[span]
    df = data.load_series(ctx.conn, ctx.device_id, start, end)
    names = _field_names(df)
    _parameter_analysis(ctx, df, names, span)
    _comparison(ctx, df, start, end, names)
    _correlation(df, names, span)

    ui.section_head(t("analytics.classes"), t("analytics.classes_note"))
    classes = data.class_distribution(ctx.conn, ctx.device_id, start, end)
    classes["class"] = classes["class"].map(lambda c: class_name(c, i18n.lang()))
    _chart(
        charts.class_bars(classes, t(f"range.{span}"), t("analytics.readings")),
        "analytics-classes",
    )

    st.subheader(t("analytics.events"))
    st.caption(t("analytics.events_note"))
    events = data.events_table(ctx.conn, ctx.device_id, start, end)
    if events.empty:
        st.info(t("analytics.no_events"))
    else:
        st.dataframe(_events_shown(ctx, events, start, end), width="stretch", hide_index=True)
        explain(ctx, start, end)


def _cause_text(cause: str | None) -> str:
    if not cause:
        return t("analytics.no_cause")
    return cause if i18n.lang() == "en" else CAUSE_TEXT[i18n.lang()].get(cause, cause)


def _events_shown(ctx: Context, events, start: int, end: int):
    """The events table with readable parameter names, and in Hindi or Punjabi entirely: the
    explanation comes from the event explainer's fixed template, which exists in all three."""
    events["parameters"] = events["parameters"].map(_parameter_names)
    lang = i18n.lang()
    if lang == "en":
        return events
    found = list(reversed(store.events_between(ctx.conn, ctx.device_id, start, end, limit=200)))
    explanations = [
        explain_event(ctx.conn, ctx.device_id, e, lang, client=None).text for e in found
    ]
    shown = events.copy()
    shown["from (IST)"] = [_when(e.ts_start) for e in found]
    shown["to (IST)"] = [_when(e.ts_end) for e in found]
    shown["type"] = shown["type"].map(lambda v: event_type(v, lang))
    shown["severity"] = shown["severity"].map(lambda v: severity_text(v, lang))
    shown["likely cause"] = [
        (
            CAUSE_TEXT[lang].get(e.cause_category, t("analytics.no_cause"))
            if e.cause_category
            else t("analytics.no_cause")
        )
        for e in found
    ]
    shown["confidence"] = [
        CONFIDENCE_TEXT[lang].get(e.cause_confidence.value, "") if e.cause_confidence else ""
        for e in found
    ]
    shown["explanation"] = explanations
    shown.columns = [
        t(key)
        for key in (
            "col.from",
            "col.to",
            "col.type",
            "col.parameters",
            "col.severity",
            "col.size",
            "col.cause",
            "col.confidence",
            "col.explanation",
        )
    ]
    return shown


def _parameter_analysis(ctx: Context, df, names: dict[str, str], span: str) -> None:
    ui.section_head(t("analytics.parameters"), t("analytics.parameters_note"))
    summary = data.parameter_summary(df)
    if summary.empty:
        ui.empty_state("query_stats", t("trends.empty_title"), t("trends.empty_text"))
        return
    ui.show(
        ui.table(
            (
                t("compliance.parameter"),
                t("analytics.readings"),
                t("analytics.flagged"),
                t("analytics.min"),
                t("analytics.mean"),
                t("analytics.max"),
                t("analytics.std"),
            ),
            [
                (
                    names.get(row["parameter"], row["parameter"]),
                    f"{row['readings']:,}",
                    f"{row['flagged']:,}",
                    f"{row['min']:.2f}",
                    f"{row['mean']:.2f}",
                    f"{row['max']:.2f}",
                    f"{row['std']:.2f}",
                )
                for row in summary.to_dict("records")
            ],
        )
    )
    tag = "SYNTHETIC_" if ctx.source == "synthetic" else ""
    st.download_button(
        t("analytics.download"),
        summary.assign(device=ctx.device_id, source=ctx.source, period=span).to_csv(index=False),
        file_name=f"{tag}{ctx.device_id}_summary.csv",
        mime="text/csv",
        icon=":material/download:",
    )


def _comparison(ctx: Context, df, start: int, end: int, names: dict[str, str]) -> None:
    ui.section_head(t("analytics.compare"), t("analytics.compare_note"))
    plots = {c[0]: c for c in _chart_list(df)}
    chosen = st.segmented_control(
        t("trends.parameter"),
        list(plots),
        default="ph",
        key="analytics_parameter",
        format_func=lambda f: plots[f][1],
    )
    field_, title, unit, _ = plots[chosen or "ph"]
    if not df[field_].notna().any():
        ui.empty_state("show_chart", t("trends.empty_title"), t("trends.empty_text"))
        return
    length = end - start
    earlier = data.load_series(ctx.conn, ctx.device_id, start - length, start)
    _chart(charts.compare(df, earlier, field_, title, unit, length), "analytics-compare")


def _correlation(df, names: dict[str, str], span: str) -> None:
    ui.section_head(t("analytics.correlation"), t("analytics.correlation_note"))
    fields = [f for f in ("ph", "tds_ppm", "turb_ntu_est", "turb_rel", "temp_c") if f in names]
    clean = df.copy()
    for f in fields:
        clean.loc[clean[data.SUMMARY_FIELDS[f]], f] = None  # flagged readings stay out
    matrix = data.correlation_matrix(clean, fields, MIN_CORRELATION_POINTS)
    if matrix.empty:
        ui.empty_state("hub", t("analytics.no_correlation"), t("analytics.no_correlation_text"))
        return
    _chart(charts.correlation(matrix, names, t(f"range.{span}")), "analytics-corr")


def explain(ctx: Context, start: int, end: int) -> None:
    """F18 (§8.4): the G3 explanation of one event, on demand. With an AI model configured, a
    click costs one or two calls; without one, the fixed template is shown."""
    found = store.events_between(ctx.conn, ctx.device_id, start, end)
    ui.section_head(t("analytics.explain_heading"))
    languages = list(LANGUAGE_NAMES)
    c1, c2 = st.columns([3, 1])
    event = c1.selectbox(
        t("analytics.event"),
        found,
        format_func=lambda e: (
            f"{_when(e.ts_start)} · {_parameter_names(', '.join(e.parameters))} · "
            f"{_cause_text(e.cause_category)}"
        ),
        key="g3_event",
    )
    lang = c2.selectbox(
        t("assistant.language"),
        languages,
        index=languages.index(i18n.lang()),
        format_func=LANGUAGE_NAMES.get,
        key="g3_lang",
    )
    if not st.button(t("analytics.explain"), icon=":material/auto_awesome:"):
        return
    try:
        client = client_from_env()
    except ValueError:  # e.g. LLM_PROVIDER=gemini without a model name
        client = None
    out = explain_event(ctx.conn, ctx.device_id, event, lang, client=client)
    st.info(out.text)
    if out.source == "llm":
        st.caption(t("analytics.explained_llm", model=out.model))
    else:
        st.caption(t("analytics.explained_template"))


# ---------------------------------------------------------------- Alerts


def alerts(ctx: Context) -> None:
    """F10 alert history and delivery counts. Subscriber counts only, never chat IDs (§4.3)."""
    ui.page_head(t("nav.Alerts"), t("alerts.subtitle"), t("section.operations"))
    settings = load_alert_settings(ctx.thresholds)
    mode = t("alerts.test_on") if settings.test_mode else t("alerts.test_off")
    quiet = t("alerts.on") if quiet_mode_on(ctx.conn) else t("alerts.off")
    st.markdown(f"**{t('alerts.test_mode')}:** {mode}")
    st.markdown(f"**{t('alerts.quiet_mode')}:** {quiet}")
    week = alert_stats(ctx.conn, int(time.time()) - WEEK_S)
    ui.tiles(
        (t(f"alerts.stat.{key}"), str(week[key]), t("alerts.last_7_days"))
        for key in ("alerts", "messages", "delivered", "failed")
    )
    ui.section_head(t("alerts.history"))
    history = data.alert_history(ctx.conn, 0)
    if history.empty:
        st.info(t("alerts.none"))
    else:
        lang = i18n.lang()
        shown = history.copy()
        shown["time (IST)"] = shown["time (IST)"].map(lambda v: localize_dates(v, lang))
        shown["severity"] = shown["severity"].map(lambda v: alert_severity(v, lang))
        shown["rule"] = shown["rule"].map(_rule_text)
        shown.columns = [
            t(key)
            for key in (
                "col.time",
                "col.device",
                "col.severity",
                "col.rule",
                "col.recipients",
                "col.delivered",
                "col.failed",
            )
        ]
        st.dataframe(shown, width="stretch", hide_index=True)
    counts = subs.subscriber_counts(ctx.conn)
    total = counts["total"]
    ui.section_head(t("alerts.subscribers"))
    ui.tiles(
        [
            (t("alerts.active"), str(total["active"]), ""),
            (t("alerts.blocked"), str(total["blocked"]), ""),
            (
                t("alerts.by_area"),
                _counts(
                    {ctx.area_name if k == ctx.area_id else k: v for k, v in counts["area"].items()}
                ),
                "",
            ),
            (
                t("alerts.by_language"),
                _counts({LANGUAGE_NAMES.get(k, k): v for k, v in counts["language"].items()}),
                "",
            ),
        ]
    )


def _counts(counts: dict) -> str:
    return ", ".join(f"{k}: {v}" for k, v in counts.items()) if counts else "–"


# ---------------------------------------------------------------- Admin


def admin(ctx: Context) -> None:
    ui.page_head(t("nav.Admin"), t("admin.subtitle"), t("section.operations"))
    ui.section_head(t("admin.device"), t("admin.device_note"))
    ui.show(_status_row(ctx))

    ui.section_head(t("nav.Calibration"), t("admin.calibration_note"))
    _calibration_summary(ctx)

    ui.section_head(t("admin.configuration"))
    settings = load_alert_settings(ctx.thresholds)
    fs = load_forecast_settings(ctx.thresholds)
    model_dir = model_dir_for(ctx.source)
    models = [latest_meta(model_dir, ctx.device_id, target) for target in fs.targets]
    versions = ", ".join(m["model_version"] for m in models if m)
    ui.show(
        ui.table(
            (t("admin.setting"), t("admin.value")),
            [
                (t("admin.qc_version"), ctx.thresholds.version),
                (t("admin.limits_version"), ctx.limits.version),
                (
                    t("admin.alert_mode"),
                    t("alerts.test_on") if settings.test_mode else t("alerts.test_off"),
                ),
                (t("admin.cooldown"), t("admin.hours", h=settings.cooldown_s // 3600)),
                (t("admin.confirm"), t("admin.readings", n=settings.confirm_readings)),
                (t("admin.models"), versions or t("admin.no_models")),
                (t("admin.area"), f"{ctx.area_name} ({ctx.area_id})"),
            ],
        )
    )
    st.caption(t("admin.telegram_note"))

    ui.section_head(t("activity.heading"), t("activity.subtitle"))
    end = data.latest_ts(ctx.conn, ctx.device_id)
    if end is None:
        ui.empty_state("history", t("activity.empty_title"), t("activity.empty_text"))
    else:
        _activity(ctx, end)
    maintenance(ctx)


def maintenance(ctx: Context) -> None:
    """F20 (§8.6): today's sensor checks from the knowledge base, and the maintenance log (P-25).

    The page shows the knowledge-base order only (no LLM call per page view); the LLM-ordered
    checklists reach admins on Telegram with the MAINTENANCE alerts.
    """
    ui.section_head(t("maintenance.heading"), t("maintenance.note"))
    kb = load_kb()
    now = int(time.time())
    if ctx.source == "synthetic":  # the demo ends in the past: judge it at its last reading
        now = data.latest_ts(ctx.conn, ctx.device_id) or now
    if kb.draft:
        st.warning(t("maintenance.draft", version=kb.version))
    cases = diagnose(ctx.conn, ctx.device_id, now, kb, ctx.thresholds)
    if not cases:
        st.success(t("maintenance.no_problems"))
    for case in cases:
        checklist = make_checklist(case, kb, client=None, conn=ctx.conn)
        symptoms = ", ".join(s.replace("_", " ") for s in case.symptoms)
        with st.expander(f"{_sensor_text(case.sensor)}: {symptoms}"):
            st.text(render_checklist(checklist))
            if st.button(t("maintenance.save"), key=f"save-{case.sensor}"):
                entry_id = log_checklist(ctx.conn, checklist, ts=int(time.time()))
                st.success(t("maintenance.saved", entry=entry_id))

    ui.section_head(t("maintenance.log"))
    entries = list_entries(ctx.conn, ctx.device_id)
    if not entries:
        st.info(t("maintenance.empty"))
        return
    st.dataframe(
        [
            {
                t("col.entry"): e["id"],
                t("col.time"): _when(e["ts"]),
                t("col.sensor"): _sensor_text(e["sensor"]),
                t("col.symptoms"): ", ".join(e["symptoms"]),
                t("col.checklist"): ", ".join(e["checklist"]),
                t("col.order"): e["source"],
                t("col.status"): (
                    t(f"maintenance.status.{e['status']}")
                    if f"maintenance.status.{e['status']}" in i18n.STRINGS["en"]
                    else e["status"]
                ),
                t("maintenance.done_by"): e["done_by"] or "",
                t("col.note"): e["note"] or "",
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
        entry_id = st.selectbox(t("maintenance.open_entry"), open_ids)
        done_by = st.text_input(t("maintenance.done_by"))
        note = st.text_area(t("maintenance.what"))
        if st.form_submit_button(t("maintenance.mark_done")):
            if not done_by.strip() or not note.strip():
                st.error(t("maintenance.need_both"))
            elif mark_done(
                ctx.conn, entry_id, note=note.strip(), done_by=done_by.strip(), ts=int(time.time())
            ):
                st.success(t("maintenance.marked", entry=entry_id))
