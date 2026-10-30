"""Loading config/limits_is10500.json (F07, blueprint §6.1: limits "held in a versioned JSON file so
they can be updated without code changes")."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.structured_result import IS10500_STANDARD, Limit, Parameter

DEFAULT_PATH = Path(__file__).resolve().parents[2] / "config" / "limits_is10500.json"


class ParameterLimits(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    is_table: str
    acceptable: Limit
    permissible: Limit | None  # None = no relaxation (pH)
    note: str | None = None


class Is10500Limits(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)

    comment: str = Field(alias="_comment")
    version: str = Field(min_length=1)
    standard: str
    verified_against_standard: bool
    parameters: dict[str, ParameterLimits]
    not_assessed: dict[str, list[str]]  # IS 10500 table -> parameters we do not measure

    @model_validator(mode="after")
    def _complete(self) -> Is10500Limits:
        if self.standard != IS10500_STANDARD:
            raise ValueError(f"limits must be for {IS10500_STANDARD}")
        if set(self.parameters) != {p.value for p in Parameter}:
            raise ValueError("limits must cover exactly ph, tds and turbidity")
        items = self.not_assessed_list()
        if not items or len(items) != len(set(items)):
            raise ValueError("not_assessed must be a non-empty list without duplicates")
        return self

    def not_assessed_list(self) -> tuple[str, ...]:
        """Every unmeasured parameter, in table order (attached to every result, §6.1)."""
        return tuple(name for names in self.not_assessed.values() for name in names)


def load_limits(path: Path = DEFAULT_PATH) -> Is10500Limits:
    with open(path, encoding="utf-8") as f:
        return Is10500Limits.model_validate(json.load(f))
