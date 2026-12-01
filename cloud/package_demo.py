"""Build the SYNTHETIC demo and pack it for the cloud app (P-30).

    python -m cloud.package_demo     # about 2-3 minutes (trains the LSTM on the synthetic data)

It rebuilds data/synthetic/demo.sqlite (30 days, forecasts, replayed alerts) from scratch, checks
that it holds only SYNTHETIC subscribers and calibrations, and writes cloud/demo.sqlite.gz, which
is committed so the cloud app can show it without PyTorch.
"""

from __future__ import annotations

import gzip
import shutil
import sqlite3

from cloud.runtime import DEMO_GZ, DEMO_MODEL_DIR, DEMO_MODELS
from scripts.make_demo_data import DEMO_PATH, make_demo


def main() -> None:
    make_demo(DEMO_PATH, days=30, forecasts=True)
    conn = sqlite3.connect(DEMO_PATH)
    chats = [r[0] for r in conn.execute("SELECT chat_id FROM subscribers")]
    operators = {r[0] for r in conn.execute("SELECT DISTINCT operator FROM calibration_history")}
    conn.close()
    synthetic = all(c.startswith("demo-") for c in chats) and all(
        o.startswith("SYNTHETIC") for o in operators
    )
    if not synthetic:
        raise SystemExit("the demo holds non-synthetic rows; not packed")
    with open(DEMO_PATH, "rb") as src, gzip.open(DEMO_GZ, "wb", compresslevel=9) as dst:
        shutil.copyfileobj(src, dst)
    # The model descriptions the Forecasting page shows (the weights stay on the laptop).
    conn = sqlite3.connect(DEMO_PATH)
    versions = {r[0] for r in conn.execute("SELECT DISTINCT model_version FROM forecasts")}
    conn.close()
    DEMO_MODELS.mkdir(exist_ok=True)
    for old in DEMO_MODELS.glob("*.json"):
        old.unlink()
    for version in sorted(versions):
        shutil.copyfile(DEMO_MODEL_DIR / f"{version}.json", DEMO_MODELS / f"{version}.json")
    size_kb, packed_kb = DEMO_PATH.stat().st_size // 1024, DEMO_GZ.stat().st_size // 1024
    print(f"packed {size_kb} KB into {DEMO_GZ} ({packed_kb} KB)")


if __name__ == "__main__":
    main()
