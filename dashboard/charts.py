"""Every Plotly chart of the dashboard (F09, §10.1), drawn in one style. Charts only draw: values
come from the processed store, and `data.thin_series` keeps long ranges to real readings.

Colour by job: the measured value is teal, a forecast blue, an earlier period grey; red is kept for
readings flagged by QC. One axis per chart, and a legend only when there is more than one series.
"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from backend.compliance.limits import Is10500Limits
from backend.wqi.index import CLASS_BANDS
from dashboard import data
from dashboard.i18n import lang, t
from dashboard.ui import FONT, INK, LINE, MUTED, SURFACE

MEASURED = "#0d9488"
FORECAST = "#3b5bdb"  # checked with the palette validator against MEASURED, for colour blindness
EARLIER = "#64748b"
FLAGGED = "#b3261e"
EVENT_CHANGE = "#e8a33d"
EVENT_FAULT = "#b3261e"
BAND = "rgba(59, 91, 219, 0.14)"
GRID = "#edf1f4"
DENSE_POINTS = 60  # with fewer readings than this, each one is marked on the line

# Plotly's own toolbar stays for zoom and image download, without its branding.
CONFIG = {
    "displaylogo": False,
    "modeBarButtonsToRemove": ["select2d", "lasso2d", "autoScale2d"],
    "responsive": True,
}
# WQI classes, from best to worst: tints of the status colours, darkest where water is worst.
WQI_BAND_COLOURS = ("#cfeee2", "#e4f4dc", "#fbedcc", "#f9d9b8", "#f6c6c1")
GAUGE_ZONE = "#dcf5ec"


def _style(
    fig: go.Figure, title: str, y_title: str = "", *, height: int = 320, legend: bool = False
) -> go.Figure:
    fig.update_layout(
        title={"text": title, "x": 0.015, "xanchor": "left", "font": {"size": 15, "color": INK}},
        font={"family": FONT, "color": MUTED, "size": 12},
        height=height,
        margin={"l": 58, "r": 22, "t": 58 if legend else 48, "b": 42},
        paper_bgcolor=SURFACE,
        plot_bgcolor=SURFACE,
        hovermode="x unified",
        hoverlabel={
            "bgcolor": SURFACE,
            "bordercolor": LINE,
            "font": {"color": INK, "family": FONT},
        },
        showlegend=legend,
        legend={
            "orientation": "h",
            "x": 1,
            "xanchor": "right",
            "y": 1.02,
            "yanchor": "bottom",
            "traceorder": "normal",
        },
    )
    fig.update_xaxes(showgrid=False, linecolor=LINE, ticks="outside", tickcolor=LINE)
    if lang() != "en":  # Plotly names months in English; numbers read in every language
        fig.update_xaxes(tickformat="%H:%M<br>%d/%m/%Y", hoverformat="%d/%m/%Y %H:%M")
    fig.update_yaxes(title_text=y_title, gridcolor=GRID, zeroline=False, linecolor=LINE)
    return fig


def trend(
    df,
    field: str,
    title: str,
    unit: str,
    limits: Is10500Limits,
    flagged: str | None,
    events: tuple = (),
    forecast=None,
    past_forecast=None,
    past_hours: int = 1,
) -> go.Figure:
    """One parameter over time, with its IS 10500 lines, QC flags, events and any forecast."""
    line = data.break_gaps(data.thin_series(df, field), field)
    fig = go.Figure(
        go.Scatter(
            x=line["time"],
            y=line[field],
            mode="lines+markers" if len(df) < DENSE_POINTS else "lines",
            name=title,
            line={"color": MEASURED, "width": 2},
            marker={"size": 8, "color": MEASURED},
            hovertemplate=f"%{{y:.2f}} {unit}<extra>{title}</extra>",
        )
    )
    series = 1
    if past_forecast is not None and not past_forecast.empty:  # §7.4 "forecast vs actual"
        series += 1
        fig.add_trace(
            go.Scatter(
                x=past_forecast["time"],
                y=past_forecast["yhat"],
                mode="lines",
                name=t("chart.past_forecast", h=past_hours),
                line={"dash": "dot", "color": FORECAST, "width": 2},
            )
        )
    if forecast is not None and not forecast.empty:
        series += 1
        for column, fill in (("high", None), ("low", "tonexty")):
            fig.add_trace(
                go.Scatter(
                    x=forecast["time"],
                    y=forecast[column],
                    mode="lines",
                    line={"width": 0},
                    fill=fill,
                    fillcolor=BAND,
                    name=t(f"chart.band_{column}"),
                    showlegend=False,
                )
            )
        fig.add_trace(
            go.Scatter(
                x=forecast["time"],
                y=forecast["yhat"],
                mode="lines",
                name=t("chart.forecast"),
                line={"dash": "dash", "color": FORECAST, "width": 2},
            )
        )
    for e in events:  # F11 events of this parameter, shaded (§10.1 "events overlay")
        if field in e.parameters:
            fig.add_vrect(
                x0=data.ist_datetime(e.ts_start),
                x1=data.ist_datetime(max(e.ts_end, e.ts_start + 60)),
                fillcolor=EVENT_FAULT if e.type.value == "fault" else EVENT_CHANGE,
                opacity=0.16,
                line_width=0,
            )
    if flagged is not None and df[flagged].any():
        series += 1
        bad = df[df[flagged]]
        fig.add_trace(
            go.Scatter(
                x=bad["time"],
                y=bad[field],
                mode="markers",
                name=t("chart.flagged"),
                marker={"color": FLAGGED, "size": 8, "line": {"color": SURFACE, "width": 2}},
            )
        )
    for value, label in data.limit_lines(field, limits):
        fig.add_hline(
            y=value,
            line_dash="dash",
            line_color=EARLIER,
            line_width=1,
            annotation_text=f"IS 10500 {t(f'limit.{label}')} ({value:g})",
            annotation_position="top left",
            annotation_font={"size": 11, "color": MUTED},
        )
    return _style(fig, title, unit, legend=series > 1)


def sensor_gauge(
    title: str,
    value: float | None,
    suffix: str,
    rng: tuple[float, float],
    digits: int,
    zone: tuple[float, float] | None = None,
) -> go.Figure:
    """A live gauge (§10.1). `zone` tints the IS 10500 acceptable range, if the sensor has one.
    A missing reading shows an empty gauge, never a zero."""
    fig = go.Figure(
        go.Indicator(
            mode="gauge+number",
            value=value,
            number={
                "suffix": suffix,
                "font": {"size": 25, "color": INK},
                "valueformat": f".{digits}f",
            },
            title={"text": title, "font": {"size": 14, "color": INK}},
            gauge={
                "axis": {"range": list(rng), "tickcolor": LINE, "tickfont": {"size": 10}},
                "bar": {"color": MEASURED, "thickness": 0.28},
                "bgcolor": "#eef2f5",
                "borderwidth": 0,
                "steps": [{"range": list(zone), "color": GAUGE_ZONE}] if zone else [],
            },
        )
    )
    fig.update_layout(
        height=215,
        margin={"l": 26, "r": 26, "t": 46, "b": 8},
        paper_bgcolor=SURFACE,
        font={"family": FONT, "color": MUTED},
    )
    return fig


def wqi_gauge(value: float) -> go.Figure:
    """The WQI on its §6.2 class bands. Lower is better on this scale, and the bands show that."""
    uppers = [upper for upper, _ in CLASS_BANDS]
    top = max(uppers[-1] * 1.5, value * 1.1)
    edges = [0.0, *uppers, top]
    fig = go.Figure(
        go.Indicator(
            mode="gauge+number",
            value=value,
            number={"font": {"size": 44, "color": INK}, "valueformat": ".1f"},
            gauge={
                "axis": {"range": [0, top], "tickvals": edges[:-1], "tickfont": {"size": 11}},
                "bar": {"color": INK, "thickness": 0.22},
                "bgcolor": SURFACE,
                "borderwidth": 0,
                "steps": [
                    {"range": [edges[i], edges[i + 1]], "color": WQI_BAND_COLOURS[i]}
                    for i in range(len(edges) - 1)
                ],
            },
        )
    )
    fig.update_layout(
        height=255,
        margin={"l": 30, "r": 30, "t": 28, "b": 8},
        paper_bgcolor=SURFACE,
        font={"family": FONT, "color": MUTED},
    )
    return fig


def class_bars(df, title: str, y_title: str) -> go.Figure:
    fig = go.Figure(
        go.Bar(
            x=df["class"],
            y=df["readings"],
            marker={"color": MEASURED, "cornerradius": 4},
            width=0.45,
            hovertemplate="%{x}: %{y}<extra></extra>",
        )
    )
    fig = _style(fig, title, y_title)
    fig.update_layout(hovermode="closest")
    return fig


def correlation(matrix, labels: dict[str, str], title: str) -> go.Figure:
    """Diverging: teal and amber are the two directions, grey at zero means no linear link."""
    names = [labels[c] for c in matrix.columns]
    fig = go.Figure(
        go.Heatmap(
            z=matrix.values,
            x=names,
            y=names,
            zmin=-1,
            zmax=1,
            colorscale=[[0, "#b45309"], [0.5, "#f1f5f9"], [1, MEASURED]],
            text=matrix.round(2).values,
            texttemplate="%{text}",
            xgap=2,
            ygap=2,
            colorbar={"thickness": 10, "len": 0.8, "outlinewidth": 0},
            hovertemplate="%{y} / %{x}: %{z:.2f}<extra></extra>",
        )
    )
    fig = _style(fig, title, height=340)
    fig.update_layout(hovermode="closest", margin={"l": 110, "r": 22, "t": 48, "b": 70})
    fig.update_xaxes(ticks="")
    fig.update_yaxes(autorange="reversed", gridcolor=SURFACE)
    return fig


def compare(current, earlier, field: str, title: str, unit: str, shift_s: int) -> go.Figure:
    """This period over the one before it, moved forward to line up on the same time axis."""
    now = data.break_gaps(data.thin_series(current, field), field)
    fig = go.Figure(
        go.Scatter(
            x=now["time"],
            y=now[field],
            mode="lines",
            name=t("analytics.this_period"),
            line={"color": MEASURED, "width": 2},
        )
    )
    if not earlier.empty:
        before = data.break_gaps(data.thin_series(earlier, field), field)
        fig.add_trace(
            go.Scatter(
                x=before["time"] + pd.Timedelta(seconds=shift_s),
                y=before[field],
                mode="lines",
                name=t("analytics.previous_period"),
                line={"color": EARLIER, "width": 2, "dash": "dot"},
            )
        )
    return _style(fig, title, unit, legend=not earlier.empty)


def raw_vs_calibrated(df, first: str, second: str, title: str, unit: str = "") -> go.Figure:
    """Firmware value against the backend's calibrated value (§10.1 "raw vs cleaned")."""
    fig = go.Figure(
        [
            go.Scatter(
                x=df["time"],
                y=df[first],
                mode="lines",
                name=t("reports.firmware"),
                line={"color": EARLIER, "width": 2, "dash": "dot"},
            ),
            go.Scatter(
                x=df["time"],
                y=df[second],
                mode="lines",
                name=t("reports.calibrated"),
                line={"color": MEASURED, "width": 2},
            ),
        ]
    )
    return _style(fig, title, unit, height=300, legend=True)
