"""Forecast settings (F14, blueprint §7.4): the `forecast:` section of config/thresholds.yaml."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.qc.thresholds import Thresholds, load_thresholds


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class LstmSettings(_Strict):
    layers: int = Field(ge=1, le=2)  # §7.4 "1 to 2 LSTM layers"
    units: int = Field(ge=32, le=64)  # §7.4 "32 to 64 units"
    dropout: float = Field(ge=0, lt=1)  # §7.4 "dropout 0.2"
    learning_rate: float = Field(gt=0)
    batch_size: int = Field(ge=1)
    max_epochs: int = Field(ge=1)
    patience: int = Field(ge=1)  # early stopping
    seed: int


class HoltWintersSettings(_Strict):
    season_steps: int = Field(ge=2)
    history_steps: int = Field(ge=10)


class ForecastSettings(_Strict):
    targets: dict[str, str]  # forecasts.parameter -> readings_clean column
    step_s: int = Field(gt=0)
    max_gap_steps: int = Field(ge=0)
    input_steps: int = Field(ge=2)
    horizons_h: tuple[int, ...] = Field(min_length=1)
    train_fraction: float = Field(gt=0, lt=1)
    validation_fraction: float = Field(gt=0, lt=1)
    min_days: float = Field(gt=0)
    min_train_windows: int = Field(ge=1)
    min_test_windows: int = Field(ge=1)
    eval_stride_steps: int = Field(ge=1)
    moving_average_steps: int = Field(ge=1)
    holt_winters: HoltWintersSettings
    lstm: LstmSettings
    band_z: float = Field(gt=0)
    run_every_s: int = Field(gt=0)
    retrain_every_days: float = Field(gt=0)
    fresh_s: int = Field(gt=0)  # older forecasts are not shown, used or alerted on
    alert_requires_skill: bool  # D-120: early WARNINGs only from models that beat persistence

    @model_validator(mode="after")
    def _consistent(self) -> ForecastSettings:
        if self.train_fraction + self.validation_fraction >= 1:
            raise ValueError("train_fraction + validation_fraction must leave a test part")
        for h in self.horizons_h:
            if h * 3600 % self.step_s:
                raise ValueError(f"horizon {h} h is not a whole number of {self.step_s} s steps")
        if set(self.targets) - {"ph", "tds", "turbidity"}:
            raise ValueError("targets must be IS 10500 parameters: ph, tds, turbidity")
        return self

    @property
    def horizon_steps(self) -> dict[int, int]:
        """Horizon in hours -> steps ahead (1 h = 6 steps of 10 minutes)."""
        return {h: h * 3600 // self.step_s for h in self.horizons_h}

    @property
    def output_steps(self) -> int:
        """The LSTM predicts every step up to the longest horizon."""
        return max(self.horizon_steps.values())


def load_forecast_settings(thresholds: Thresholds | None = None) -> ForecastSettings:
    thresholds = thresholds or load_thresholds()
    if thresholds.forecast is None:
        raise ValueError("config/thresholds.yaml has no `forecast:` section (F14)")
    return ForecastSettings.model_validate(thresholds.forecast)
