"""Loading config/thresholds.yaml (F05). Validated with Pydantic, so a typo fails at start-up."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, field_validator, model_validator

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "config" / "thresholds.yaml"

# Reading fields the QC checks run on.
QC_FIELDS = ("ph", "tds_ppm", "turb_rel", "temp_c")
# Blueprint §5.2: Hampel "window 7-11 samples".
HAMPEL_WINDOW_MIN, HAMPEL_WINDOW_MAX = 7, 11


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class Range(_Strict):
    min: float
    max: float

    @model_validator(mode="after")
    def _ordered(self) -> Range:
        if self.min > self.max:
            raise ValueError("min must be <= max")
        return self


class Hampel(_Strict):
    window: int
    n_sigma: float
    min_deviation: dict[str, float]

    @field_validator("window")
    @classmethod
    def _window(cls, w: int) -> int:
        if w % 2 == 0 or not HAMPEL_WINDOW_MIN <= w <= HAMPEL_WINDOW_MAX:
            raise ValueError("Hampel window must be odd and between 7 and 11 (§5.2)")
        return w


class Flatline(_Strict):
    samples: int
    max_sd: dict[str, float]


class Gaps(_Strict):
    expected_interval_s: int
    gap_factor: float
    max_interpolate_s: int


class Thresholds(_Strict):
    version: str
    physical_range: dict[str, Range]
    hampel: Hampel
    flatline: Flatline
    max_rate_per_min: dict[str, float]
    gaps: Gaps
    temperature_plausible: Range
    health_day_utc_offset_s: int
    # The alert-rule section (F10) is validated by backend/alerts/settings.py, not here.
    alerts: dict[str, Any] | None = None
    # F11 / F12 sections, validated by backend/ml/anomaly/settings.py and attribution/rules.py.
    anomaly: dict[str, Any] | None = None
    attribution: dict[str, Any] | None = None
    # F14 section, validated by backend/ml/forecast/settings.py.
    forecast: dict[str, Any] | None = None

    @model_validator(mode="after")
    def _complete(self) -> Thresholds:
        for name, table in [
            ("physical_range", self.physical_range),
            ("hampel.min_deviation", self.hampel.min_deviation),
            ("max_rate_per_min", self.max_rate_per_min),
        ]:
            if set(table) != set(QC_FIELDS):
                raise ValueError(f"{name} must list exactly {QC_FIELDS}")
        if set(self.flatline.max_sd) != {"ph", "tds_ppm", "turb_rel"}:
            raise ValueError("flatline.max_sd must list ph, tds_ppm, turb_rel (not temperature)")
        return self


def load_thresholds(path: Path = DEFAULT_PATH) -> Thresholds:
    with open(path, encoding="utf-8") as f:
        return Thresholds.model_validate(yaml.safe_load(f))
