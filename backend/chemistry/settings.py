"""Loading config/chemistry.yaml (F06): the single EC<->TDS factor (P-11, decisions.md D-041)."""

from __future__ import annotations

from functools import cache
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "config" / "chemistry.yaml"


class ChemistrySettings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    version: str
    # TDS = k x EC. Physically k lies between 0 and 1 (§5.3: "typically 0.5 to 0.7").
    ec_tds_factor: float = Field(gt=0, le=1)


def load_chemistry_settings(path: Path = DEFAULT_PATH) -> ChemistrySettings:
    with open(path, encoding="utf-8") as f:
        return ChemistrySettings.model_validate(yaml.safe_load(f))


@cache
def chemistry_settings() -> ChemistrySettings:
    """The repository settings, read once per run."""
    return load_chemistry_settings()
