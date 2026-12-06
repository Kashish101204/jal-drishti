"""Where forecast models live and what their metadata says (F14). Plain JSON, no PyTorch, so the
alert rules, the assistant and the dashboard can check a model's quality cheaply.
"""

from __future__ import annotations

import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
MODEL_DIR = REPO_ROOT / "backend" / "ml" / "models"  # git-ignored model files
DEMO_MODEL_DIR = REPO_ROOT / "data" / "synthetic" / "models"  # models of the SYNTHETIC demo


def model_dir_for(source: str) -> Path:
    """Real data uses backend/ml/models; the synthetic demo its own folder (project rules §8)."""
    return MODEL_DIR if source == "real" else DEMO_MODEL_DIR


def latest_meta(model_dir: Path, device_id: str, target: str) -> dict | None:
    """The metadata of the newest model for this device and target, or None."""
    metas = [
        json.loads(p.read_text(encoding="utf-8"))
        for p in Path(model_dir).glob(f"lstm-{target}-{device_id}-*.json")
    ]
    return max(metas, key=lambda m: m["trained_at"]) if metas else None


def meta_for_version(model_dir: Path, model_version: str) -> dict | None:
    """The metadata of one model version (the version is in every forecasts row), or None."""
    path = Path(model_dir) / f"{model_version}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def skill_horizon(hours_ahead: float, horizons_h: tuple[int, ...]) -> int | None:
    """The scored horizon that covers a forecast `hours_ahead` (e.g. 3.5 h -> the 6 h score)."""
    covering = [h for h in sorted(horizons_h) if h >= hours_ahead - 1e-9]
    return covering[0] if covering else None


def beats_persistence(meta: dict | None, hours_ahead: float, horizons_h: tuple[int, ...]) -> bool:
    """True if the model's test RMSE beat "the last value" at the horizon covering
    `hours_ahead` (§7.4). False without metadata or a covering horizon."""
    h = skill_horizon(hours_ahead, horizons_h)
    return bool(meta and h is not None and meta["beats_persistence"].get(str(h)))
