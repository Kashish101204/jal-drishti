"""Alert-rule settings (F10, blueprint §9.3): the `alerts:` section of config/thresholds.yaml."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.qc.thresholds import Thresholds, load_thresholds

ALERT_PARAMETERS = ("ph", "tds", "turbidity")
# §9.3: "the Bot API allows roughly 30 messages per second overall".
TELEGRAM_MAX_PER_S = 30


class AlertSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    test_mode: bool
    confirm_readings: int = Field(ge=1)
    permissible_for_s: int = Field(gt=0)
    cooldown_s: int = Field(ge=0)
    clear_after_s: int = Field(gt=0)
    clear_margin: dict[Literal["ph", "tds", "turbidity"], float]
    data_gap_s: int = Field(gt=0)
    not_assessable_s: int = Field(gt=0)
    health_warning_fraction: float = Field(gt=0, le=1)
    health_min_readings: int = Field(ge=1)
    daily_summary_hour_ist: int = Field(ge=0, le=23)
    broadcast_per_s: float = Field(gt=0, le=TELEGRAM_MAX_PER_S)
    max_retries_429: int = Field(ge=0)
    report_cooldown_s: int = Field(ge=0)
    anomaly_fresh_s: int = Field(gt=0)  # §9.3 "moderate anomaly" WARNING (F11 events)

    @field_validator("clear_margin")
    @classmethod
    def _all_parameters(cls, margin: dict[str, float]) -> dict[str, float]:
        if set(margin) != set(ALERT_PARAMETERS) or any(m < 0 for m in margin.values()):
            raise ValueError(f"clear_margin needs a value >= 0 for each of {ALERT_PARAMETERS}")
        return margin


def load_alert_settings(thresholds: Thresholds | None = None) -> AlertSettings:
    thresholds = thresholds or load_thresholds()
    if thresholds.alerts is None:
        raise ValueError("config/thresholds.yaml has no `alerts:` section (F10)")
    return AlertSettings.model_validate(thresholds.alerts)
