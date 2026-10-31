"""Detector settings (F11, blueprint §7.1): the `anomaly:` section of config/thresholds.yaml."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from backend.qc.thresholds import Thresholds, load_thresholds


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class Ewma(_Strict):
    lam: float = Field(ge=0.1, le=0.3)  # §7.1 "Lambda 0.1-0.3"
    L: float = Field(gt=0)


class Cusum(_Strict):
    k: float = Field(ge=0)
    h: float = Field(gt=0)


class Pelt(_Strict):
    resample_s: int = Field(gt=0)
    penalty: float = Field(gt=0)
    min_size: int = Field(ge=2)
    min_z: float = Field(gt=0)


class Forest(_Strict):
    contamination: float = Field(gt=0, le=0.5)
    min_run: int = Field(ge=1)


class Drift(_Strict):
    window_hours: float = Field(gt=0)
    max_per_day: dict[str, float]


class SeverityZ(_Strict):
    moderate: float = Field(gt=0)
    high: float = Field(gt=0)


class AnomalySettings(_Strict):
    window_hours: float = Field(gt=0)
    baseline_hours: float = Field(gt=0)
    min_baseline_readings: int = Field(ge=10)
    min_sd: dict[str, float]
    ewma: Ewma
    cusum: Cusum
    pelt: Pelt
    isolation_forest: Forest
    drift: Drift
    merge_gap_s: int = Field(ge=0)
    min_event_z: float = Field(ge=0)
    severity_z: SeverityZ
    run_every_s: int = Field(gt=0)


def load_anomaly_settings(thresholds: Thresholds | None = None) -> AnomalySettings:
    thresholds = thresholds or load_thresholds()
    if thresholds.anomaly is None:
        raise ValueError("config/thresholds.yaml has no `anomaly:` section (F11)")
    return AnomalySettings.model_validate(thresholds.anomaly)
