"""Build the Streamlit Community Cloud "Secrets" block from .env and the Firebase key file (P-31).

    python -m scripts.make_cloud_secrets

It writes .streamlit/secrets.toml (git-ignored) in the exact format the Secrets box needs: every
value as a quoted TOML string, the Firebase service-account key as JSON text in
FIREBASE_SERVICE_ACCOUNT_JSON (the cloud has no key file), and none of the laptop-only settings
(DATABASE_URL, GOOGLE_APPLICATION_CREDENTIALS). Open that file, copy everything, paste it into the
app's Settings -> Secrets, save, reboot.

It prints only the NAMES it wrote and what is missing, never a value (project rules §7). The file is
also read by Streamlit when the cloud app runs locally.
"""

from __future__ import annotations

import argparse
import json
import sys
import tomllib
from pathlib import Path
from typing import Any

from dotenv import dotenv_values

REPO_ROOT = Path(__file__).resolve().parents[1]
OUT_PATH = REPO_ROOT / ".streamlit" / "secrets.toml"
# What the cloud app reads (cloud/runtime.py, backend/genai/client.py, bot/main.py), in this order.
CLOUD_NAMES = (
    "FIREBASE_PROJECT_ID",
    "FIREBASE_DATABASE_URL",
    "LLM_PROVIDER",
    "GEMINI_API_KEY",
    "ANTHROPIC_API_KEY",
    "TELEGRAM_TOKEN",
    "TELEGRAM_ADMIN_CHAT_IDS",
    "TELEGRAM_TEST_GROUP_ID",
)
OPTIONAL = {"FIREBASE_PROJECT_ID", "ANTHROPIC_API_KEY"}
KEY_NAME = "FIREBASE_SERVICE_ACCOUNT_JSON"
KEY_FIELDS = ("type", "project_id", "private_key", "client_email")


def _toml_string(value: str) -> str:
    # A JSON string literal is a valid TOML basic string (quotes, backslashes and newlines escaped).
    return json.dumps(value, ensure_ascii=False)


def build(env_path: Path) -> tuple[str, dict[str, Any]]:
    """The Secrets block and a report (names written, names missing, a key-file problem)."""
    env = {k: (v or "").strip() for k, v in dotenv_values(env_path).items()}
    lines = [
        "# JAL-DRISHTI cloud app secrets (made by scripts/make_cloud_secrets.py; never commit).",
        "# Copy everything into Streamlit: app -> Settings -> Secrets, then Save and Reboot.",
    ]
    report: dict[str, Any] = {"written": [], "missing": [], "key_problem": None}
    for name in CLOUD_NAMES:
        value = env.get(name, "")
        if value:
            lines.append(f"{name} = {_toml_string(value)}")
            report["written"].append(name)
        elif name not in OPTIONAL:
            report["missing"].append(name)
    key_path = env.get("GOOGLE_APPLICATION_CREDENTIALS", "").strip('"')
    if not key_path:
        report["key_problem"] = "GOOGLE_APPLICATION_CREDENTIALS is empty in .env"
    elif not Path(key_path).is_file():
        report["key_problem"] = "the file named by GOOGLE_APPLICATION_CREDENTIALS was not found"
    else:
        try:
            info = json.loads(Path(key_path).read_text(encoding="utf-8"))
        except (ValueError, OSError):
            report["key_problem"] = "the Firebase key file is not valid JSON"
        else:
            absent = [f for f in KEY_FIELDS if not info.get(f)]
            if absent or info.get("type") != "service_account":
                report["key_problem"] = f"the key file lacks service-account fields: {absent}"
            else:
                lines.append(f"{KEY_NAME} = {_toml_string(json.dumps(info))}")
                report["written"].append(KEY_NAME)
    text = "\n".join(lines) + "\n"
    tomllib.loads(text)  # the block must parse exactly as Streamlit will parse it
    return text, report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Write the Streamlit Secrets block (P-31).")
    parser.add_argument("--env", default=str(REPO_ROOT / ".env"))
    parser.add_argument("--out", default=str(OUT_PATH))
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    env_path, out = Path(args.env), Path(args.out)
    if not env_path.is_file():
        print(f"No .env found at {env_path}.")
        return 1
    text, report = build(env_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    for name in report["written"]:
        print(f"  written: {name}")
    for name in report["missing"]:
        print(f"  MISSING: {name} (empty in .env)")
    if report["key_problem"]:
        print(f"  MISSING: {KEY_NAME} ({report['key_problem']})")
    print(f"\nSecrets block written to {out}")
    print("Open it, select all, copy, and paste it into the app's Settings -> Secrets. Values are")
    print("not shown here on purpose. The file is git-ignored; never share or commit it.")
    return 0 if not report["missing"] and not report["key_problem"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
