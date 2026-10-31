"""/trend: a PNG chart of the last 24 hours (F10, blueprint §9.2), drawn with matplotlib (P-21).

Four panels: pH, TDS, turbidity (relative % until calibrated, then estimated NTU) and temperature.
Dashed lines are the IS 10500 limits (green acceptable, orange permissible); red dots are readings
a QC fault check flagged (F05). The figure is drawn off-screen (no display needed).
"""

from __future__ import annotations

import io
import sqlite3
from datetime import UTC, datetime

from matplotlib.dates import DateFormatter
from matplotlib.figure import Figure

from backend.compliance.limits import Is10500Limits
from backend.genai.prompts import IST
from backend.qc.flags import fault_flagged

LIMIT_COLOURS = {"acceptable": "green", "permissible": "orange"}


def render_trend_png(
    conn: sqlite3.Connection,
    device_id: str,
    end_ts: int,
    limits: Is10500Limits,
    hours: int = 24,
) -> bytes | None:
    """The chart as PNG bytes, or None when there are no readings in the period."""
    rows = conn.execute(
        "SELECT ts, ph, tds_ppm, temp_c, turb_rel, turb_ntu_est, quality_flag FROM readings_clean "
        "WHERE device_id = ? AND ts > ? AND ts <= ? ORDER BY ts",
        (device_id, end_ts - hours * 3600, end_ts),
    ).fetchall()
    if not rows:
        return None
    times = [datetime.fromtimestamp(r[0], UTC).astimezone(IST) for r in rows]
    ntu = any(r[5] is not None for r in rows)
    # (label, column in `rows`, IS 10500 parameter or None, QC sensor name)
    panels = [
        ("pH", 1, "ph", "ph"),
        ("TDS (mg/L)", 2, "tds", "tds"),
        (
            "Turbidity (est. NTU)" if ntu else "Turbidity (% relative)",
            5 if ntu else 4,
            "turbidity" if ntu else None,
            "turbidity",
        ),
        ("Temperature (°C)", 3, None, "temperature"),
    ]

    fig = Figure(figsize=(8, 9), dpi=100)
    axes = fig.subplots(len(panels), 1, sharex=True)
    for ax, (label, col, parameter, sensor) in zip(axes, panels, strict=True):
        points = [(t, r[col], r[6]) for t, r in zip(times, rows, strict=True) if r[col] is not None]
        if points:
            ax.plot([p[0] for p in points], [p[1] for p in points], linewidth=1)
            flagged = [(t, v) for t, v, flag in points if fault_flagged(flag, sensor)]
            if flagged:
                ax.scatter(
                    [f[0] for f in flagged], [f[1] for f in flagged], color="red", s=12, zorder=3
                )
        if parameter is not None:
            limit = limits.parameters[parameter]
            for kind, bounds in (
                ("acceptable", limit.acceptable),
                ("permissible", limit.permissible),
            ):
                for bound in (bounds.min, bounds.max) if bounds else ():
                    if bound is not None:
                        ax.axhline(bound, color=LIMIT_COLOURS[kind], linestyle="--", linewidth=0.8)
        ax.set_ylabel(label)
        ax.grid(alpha=0.3)
    axes[-1].xaxis.set_major_formatter(DateFormatter("%H:%M", tz=IST))
    axes[-1].set_xlabel("Time (IST)")
    fig.suptitle(f"{device_id}: last {hours} hours (single sensor node)")
    fig.tight_layout()
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png")
    return buffer.getvalue()
