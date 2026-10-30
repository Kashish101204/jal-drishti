"""Daily sensor-health score (F05, §5.2: "fraction of flagged samples per day per sensor").

Computed on demand from readings_clean (P-10), for the dashboard (F09) and the sensor-health
assistant (F20). Only sensor FAULT checks count. Calibration status ("TDS uncorrected",
"NTU extrapolated") is not a fault and does not lower the score.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from backend.qc.flags import PARAMETERS, fault_flagged


@dataclass(frozen=True)
class DailyHealth:
    day: str  # local calendar day, YYYY-MM-DD
    parameter: str
    samples: int
    flagged: int
    flagged_fraction: float  # 0 = no problems that day, 1 = every sample flagged


def daily_flagged_fraction(
    ts: Sequence[int], flags: Sequence[int], day_utc_offset_s: int
) -> list[DailyHealth]:
    """One DailyHealth per (day, sensor). Days start at local midnight (IST in config)."""
    counts: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
    offset = timedelta(seconds=day_utc_offset_s)
    for t, f in zip(ts, flags, strict=True):
        day = (datetime.fromtimestamp(t, UTC) + offset).date().isoformat()
        for p in PARAMETERS:
            entry = counts[(day, p)]
            entry[0] += 1
            entry[1] += fault_flagged(f, p)
    return [DailyHealth(day, p, n, bad, bad / n) for (day, p), (n, bad) in sorted(counts.items())]
