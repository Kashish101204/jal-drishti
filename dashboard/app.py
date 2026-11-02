"""JAL-DRISHTI dashboard (F09, blueprint §10.1).

Run from the repository root:   streamlit run dashboard/app.py

The sidebar chooses the page, the language (English, Hindi, Punjabi) and the data (the live
processed store from DATABASE_URL, or the SYNTHETIC demo made by
`python -m scripts.make_demo_data`). Live data is kept up to date by the ingestion worker
(`python -m backend.ingest.worker`) running separately. Add `?data=demo&lang=hi` to the address
to open with those choices.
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
from dashboard import data, i18n, ui, views  # noqa: E402
from dashboard.i18n import LANGUAGE_NAMES, t  # noqa: E402

DEMO_PATH = REPO_ROOT / "data" / "synthetic" / "demo.sqlite"
LOGO_PATH = REPO_ROOT / "dashboard" / "assets" / "logo.svg"
SYNTHETIC_BANNER = "SYNTHETIC DEMO DATA: generated for demonstration only, not real measurements."

PAGES = {
    "Overview": views.overview,
    "Live": views.live,
    "Trends": views.trends,
    "Compliance": views.compliance,
    "Analytics": views.analytics,
    "Forecasting": views.forecasting,
    "Assistant": views.assistant,
    "Documents": views.documents,
    "Reports": views.reports,
    "Alerts": views.alerts,
    "Calibration": views.calibration,
    "Admin": views.admin,
}
# The sidebar's groups. Every page of §10.1 stays; the export page is now part of Reports.
NAVIGATION = {
    "section.monitoring": ("Overview", "Live", "Trends", "Compliance"),
    "section.intelligence": ("Analytics", "Forecasting", "Assistant", "Documents"),
    "section.operations": ("Reports", "Alerts", "Calibration", "Admin"),
}


def render(
    db_path: str,
    source: str,
    page: str,
    device_id: str | None = None,
    page_links: dict | None = None,
) -> None:
    """Draw one page. `source` is "real" or "synthetic" (synthetic always gets a banner)."""
    ui.inject_style()
    if source == "synthetic":
        st.error(i18n.synthetic_banner(SYNTHETIC_BANNER))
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
            area_name=area.name if area else t("area.unassigned"),
            source=source,
            limits=load_limits(),
            thresholds=load_thresholds(),
            db_path=db_path,
            page_links=page_links or {},
        )
        PAGES[page](ctx)
    finally:
        conn.close()
    ui.footer(t("footer.project"), t("footer.institute"), i18n.disclaimer())


def _database() -> tuple[str, str] | None:
    """(path, source) of the data chosen in the sidebar, or None if it is not there yet."""
    if st.session_state.get("data_mode") == "demo":
        return (str(DEMO_PATH), "synthetic") if DEMO_PATH.exists() else None
    url = os.environ.get("DATABASE_URL")
    if not url:
        return None
    path = store.sqlite_path_from_url(url)
    return str(path if Path(str(path)).is_absolute() else REPO_ROOT / path), "real"


def _sidebar_controls() -> None:
    st.sidebar.selectbox(
        "Language / भाषा / ਭਾਸ਼ਾ",
        list(LANGUAGE_NAMES),
        format_func=LANGUAGE_NAMES.get,
        key="ui_lang",
    )
    st.sidebar.radio(
        t("data.label"),
        ["live", "demo"],
        format_func=lambda mode: t(f"data.{mode}"),
        key="data_mode",
    )
    if st.sidebar.button(t("data.refresh"), icon=":material/refresh:", width="stretch"):
        st.rerun()


def main() -> None:
    from dotenv import load_dotenv

    load_dotenv(REPO_ROOT / ".env")  # the AI key is needed on the synthetic demo too
    st.set_page_config(page_title="JAL-DRISHTI", page_icon=":material/water_drop:", layout="wide")
    st.logo(str(LOGO_PATH), size="large")
    # A shared link can open the demo or a language directly.
    if st.query_params.get("lang") in LANGUAGE_NAMES:
        st.session_state.setdefault("ui_lang", st.query_params["lang"])
    st.session_state.setdefault("ui_lang", "en")
    if st.query_params.get("data") == "demo":
        st.session_state.setdefault("data_mode", "demo")
    st.session_state.setdefault("data_mode", "live")

    links: dict = {}

    def page_for(name: str) -> st.Page:
        def draw() -> None:
            database = _database()
            ui.inject_style()
            if database is None:
                st.warning(t(f"data.missing.{st.session_state.get('data_mode')}"))
                return
            render(database[0], database[1], name, page_links=links)

        draw.__name__ = name.lower()
        links[name] = st.Page(
            draw,
            title=t(f"nav.{name}"),
            icon=views.PAGE_ICONS[name],
            url_path=name.lower(),
            default=name == "Overview",
        )
        return links[name]

    current = st.navigation(
        {t(section): [page_for(n) for n in names] for section, names in NAVIGATION.items()}
    )
    _sidebar_controls()
    current.run()


if __name__ == "__main__":
    main()
