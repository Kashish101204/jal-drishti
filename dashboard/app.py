"""JAL-DRISHTI dashboard (F09, blueprint §10.1).

Run from the repository root:   streamlit run dashboard/app.py

The sidebar chooses the data (the live processed store from DATABASE_URL, or the SYNTHETIC demo
made by `python -m scripts.make_demo_data`), the device and the page. Live data is kept up to date
by the ingestion worker (`python -m backend.ingest.worker`) running separately.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# `streamlit run dashboard/app.py` puts dashboard/ on the import path, not the repository root.
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import streamlit as st  # noqa: E402

from backend import store  # noqa: E402
from backend.compliance.limits import load_limits  # noqa: E402
from backend.qc.thresholds import load_thresholds  # noqa: E402
from backend.results import area_for_device, load_areas  # noqa: E402
from dashboard import data, views  # noqa: E402

DEMO_PATH = REPO_ROOT / "data" / "synthetic" / "demo.sqlite"
SYNTHETIC_BANNER = "SYNTHETIC DEMO DATA: generated for demonstration only, not real measurements."

PAGES = {
    "Live": views.live,
    "Trends": views.trends,
    "Compliance": views.compliance,
    "Calibration": views.calibration,
    "Data & export": views.data_export,
    "Analytics": views.analytics,
    "Assistant": views.assistant,
    "Alerts": views.alerts,
    "Admin": views.admin,
}


def render(db_path: str, source: str, page: str, device_id: str | None = None) -> None:
    """Draw one page. `source` is "real" or "synthetic" (synthetic always gets a banner)."""
    if source == "synthetic":
        st.error(SYNTHETIC_BANNER)
    conn = store.connect(db_path)
    try:
        areas = load_areas()
        known = data.devices(conn)
        device_id = device_id or (
            known[0] if known else (areas[0].devices[0] if areas else "unknown")
        )
        area = area_for_device(device_id, areas)
        ctx = views.Context(
            conn=conn,
            device_id=device_id,
            area_id=area.area_id if area else "unassigned",
            area_name=area.name if area else "Unassigned area",
            source=source,
            limits=load_limits(),
            thresholds=load_thresholds(),
        )
        PAGES[page](ctx)
    finally:
        conn.close()


def main() -> None:
    from dotenv import load_dotenv

    load_dotenv(REPO_ROOT / ".env")  # the AI key is needed on the synthetic demo too
    st.set_page_config(page_title="JAL-DRISHTI", layout="wide")
    st.sidebar.title("JAL-DRISHTI")
    choice = st.sidebar.radio("Data", ["Live database", "Synthetic demo"])
    if choice == "Synthetic demo":
        if not DEMO_PATH.exists():
            st.warning("No demo data yet. Create it with `python -m scripts.make_demo_data`.")
            return
        db_path, source = str(DEMO_PATH), "synthetic"
    else:
        url = os.environ.get("DATABASE_URL")
        if not url:
            st.warning("DATABASE_URL is not set in .env.")
            return
        path = store.sqlite_path_from_url(url)
        db_path = str(path if Path(str(path)).is_absolute() else REPO_ROOT / path)
        source = "real"
    page = st.sidebar.radio("Page", list(PAGES))
    if st.sidebar.button("Refresh"):
        st.rerun()
    render(db_path, source, page)


if __name__ == "__main__":
    main()
