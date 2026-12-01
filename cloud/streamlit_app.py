"""Streamlit Community Cloud entry point (P-30, F24). Main file path: cloud/streamlit_app.py

It copies the app's secrets into the environment, starts the collector and the Telegram bot once
(cloud/runtime.py), then draws the same dashboard as `streamlit run dashboard/app.py`.
Setup steps: docs/deploy_cloud.md.
"""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import streamlit as st  # noqa: E402

from cloud import runtime  # noqa: E402

try:
    runtime.copy_secrets(st.secrets)
except Exception:  # no Secrets box filled in (or a local run without .streamlit/secrets.toml)
    pass
runtime.start()

from dashboard import app as dashboard_app  # noqa: E402

dashboard_app.main()
