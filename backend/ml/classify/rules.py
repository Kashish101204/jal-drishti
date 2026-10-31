"""Rule-based pollution class (F13 baseline, blueprint §7.2; mapping approved as P-22).

    Verdict            WQI class                  -> class
    ACCEPTABLE         Excellent / Good / none    -> Safe
    ACCEPTABLE         Poor / Very poor           -> Marginal
    PERMISSIBLE_ONLY   any                        -> Marginal
    EXCEEDED           up to Very poor / none     -> Polluted
    EXCEEDED           Unfit for drinking         -> Unsafe
    NOT_ASSESSABLE     -                          -> no class

The IS 10500 verdict decides the band and the WQI only refines it, so the WQI can never make
EXCEEDED water look better (P-14). "none" means the WQI was not computable (e.g. TDS uncorrected).

§7.2 safety rule: the class is advisory. It is shown only on the dashboard's Analytics page, next to
the verdict and with CLASS_NOTE, never in Telegram or GenAI text. It is also the label generator for
the optional ML model (F13 ML), which trains only on readings without quality flags (§5.2).
"""

from __future__ import annotations

import sqlite3
from enum import StrEnum

from backend.qc.flags import usable_for_ml
from backend.structured_result import StructuredResult, Verdict, WQIClass

NOT_CLASSIFIED = "not classified"

CLASS_NOTE = (
    "Rule-based class (blueprint §7.2) from the IS 10500 verdict and the reduced-parameter WQI, "
    'for analytics only. "Safe" means within the IS 10500 acceptable limits for the measured '
    "parameters (pH, TDS, turbidity); bacteria and the other parameters are not tested. The IS "
    "10500 verdict is the result that counts."
)


class PollutionClass(StrEnum):
    SAFE = "Safe"
    MARGINAL = "Marginal"
    POLLUTED = "Polluted"
    UNSAFE = "Unsafe"


# WQI classes that mark ACCEPTABLE water as only Marginal (§6.2 bands above 50).
_POOR_WQI = {WQIClass.POOR, WQIClass.VERY_POOR, WQIClass.UNFIT}


def classify(verdict: Verdict | str, wqi_class: WQIClass | str | None) -> PollutionClass | None:
    """The P-22 table. Raises ValueError for a verdict or WQI class that does not exist."""
    verdict = Verdict(verdict)
    wqi = WQIClass(wqi_class) if wqi_class is not None else None
    if verdict == Verdict.NOT_ASSESSABLE:
        return None
    if verdict == Verdict.ACCEPTABLE:
        return PollutionClass.MARGINAL if wqi in _POOR_WQI else PollutionClass.SAFE
    if verdict == Verdict.PERMISSIBLE_ONLY:
        return PollutionClass.MARGINAL
    return PollutionClass.UNSAFE if wqi == WQIClass.UNFIT else PollutionClass.POLLUTED


def classify_result(result: StructuredResult) -> PollutionClass | None:
    wqi_class = result.wqi.wqi_class if result.wqi is not None else None
    return classify(result.verdict, wqi_class)


def class_series(
    conn: sqlite3.Connection, device_id: str, start_ts: int, end_ts: int
) -> list[tuple[int, PollutionClass | None, bool]]:
    """(ts, class, usable_for_ml) for every processed reading in (start_ts, end_ts]."""
    rows = conn.execute(
        "SELECT r.ts, c.overall_verdict, w.wqi_class, r.quality_flag FROM readings_clean r "
        "JOIN (SELECT DISTINCT device_id, ts, overall_verdict FROM compliance) c "
        "  ON c.device_id = r.device_id AND c.ts = r.ts "
        "LEFT JOIN wqi w ON w.device_id = r.device_id AND w.ts = r.ts "
        "WHERE r.device_id = ? AND r.ts > ? AND r.ts <= ? ORDER BY r.ts",
        (device_id, start_ts, end_ts),
    ).fetchall()
    return [(ts, classify(verdict, wqi), usable_for_ml(flag)) for ts, verdict, wqi, flag in rows]


def class_counts(series: list[tuple[int, PollutionClass | None, bool]]) -> dict[str, int]:
    """Readings per class (all four classes listed, plus the unclassified ones)."""
    counts = {c.value: 0 for c in PollutionClass} | {NOT_CLASSIFIED: 0}
    for _, cls, _ in series:
        counts[cls.value if cls else NOT_CLASSIFIED] += 1
    return counts


def training_labels(
    conn: sqlite3.Connection, device_id: str, start_ts: int, end_ts: int
) -> list[tuple[int, PollutionClass]]:
    """Labels for the ML model: classified readings with no quality flag on any sensor (§5.2)."""
    return [
        (ts, cls)
        for ts, cls, usable in class_series(conn, device_id, start_ts, end_ts)
        if cls is not None and usable
    ]
