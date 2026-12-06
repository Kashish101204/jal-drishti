"""SYNTHETIC structured results and a scripted LLM for the GenAI tests (F16).

The results are built with the real deterministic stages (F06 chemistry, F07 engine, F08 WQI), so
every verdict below is the one the engine gives. Nothing here calls a real LLM (project rules §5.1).
"""

from __future__ import annotations

from backend.chemistry.derived import derive_chemistry, derived_values
from backend.chemistry.settings import chemistry_settings
from backend.compliance.engine import assess
from backend.compliance.limits import load_limits
from backend.genai.client import LLMError, LLMResult
from backend.structured_result import (
    Parameter,
    ParameterStats,
    QualityFlag,
    Reading,
    StructuredResult,
    TimeWindow,
)
from backend.wqi.index import compute_wqi

T = 1_793_340_000  # 2026-10-31 (UTC epoch seconds)


def make_result(
    ph: float = 7.523,
    tds_ppm: float = 207.35,
    temp_c: float = 24.8,
    turb_rel: float | None = 0.5,
    turb_ntu_est: float | None = None,
    quality_flag: int = 0,
) -> StructuredResult:
    """A synthetic result for one reading, judged by the real engine."""
    limits = load_limits()
    k = chemistry_settings().ec_tds_factor
    outcome = assess(ph, tds_ppm, turb_ntu_est, quality_flag, limits)
    chem = derive_chemistry(tds_ppm, temp_c, quality_flag, k)
    wqi = compute_wqi(
        {Parameter.PH: ph, Parameter.TDS: tds_ppm, Parameter.TURBIDITY: turb_ntu_est},
        quality_flag,
        limits,
    )
    return StructuredResult(
        source="synthetic",
        device_id="jd-node-01",
        area_id="area-01",
        generated_at=T + 60,
        window=TimeWindow(start_ts=T - 3600, end_ts=T),
        reading=Reading(
            ts=T,
            ph=ph,
            tds_ppm=tds_ppm,
            temp_c=temp_c,
            turb_rel=turb_rel,
            turb_ntu_est=turb_ntu_est,
            quality_flag=quality_flag,
        ),
        window_stats=(ParameterStats(parameter="ph", n=60, min=7.41, mean=7.5, max=7.61),),
        derived=tuple(derived_values(chem, temp_c, quality_flag, k)),
        limits_version=outcome.limits_version,
        compliance=outcome.rows,
        verdict=outcome.verdict,
        not_assessed=outcome.not_assessed,
        wqi=wqi,
    )


# One synthetic result per verdict (checked in the tests).
SCENARIOS = {
    "ACCEPTABLE": dict(),
    "PERMISSIBLE_ONLY": dict(ph=7.5, tds_ppm=920.0),
    # The §6.1 worked example: pH 6.40, TDS 920, turbidity 6.5 NTU.
    "EXCEEDED": dict(ph=6.40, tds_ppm=920.0, turb_rel=None, turb_ntu_est=6.5),
    "NOT_ASSESSABLE": dict(quality_flag=int(QualityFlag.ADC_SATURATED)),
}


class ScriptedClient:
    """A fake LLMClient that returns prepared answers in order (no network, no cost)."""

    def __init__(self, answers: list[str | LLMError]):
        self.answers = list(answers)
        self.calls: list[dict] = []

    def generate(self, system, user, *, json_mode=False, tools=None) -> LLMResult:
        self.calls.append({"system": system, "user": user, "json_mode": json_mode})
        answer = self.answers.pop(0)
        if isinstance(answer, LLMError):
            raise answer
        return LLMResult(
            text=answer,
            model="fake-model",
            latency_ms=5,
            stop_reason="end_turn",
            input_tokens=100,
            output_tokens=50,
        )
