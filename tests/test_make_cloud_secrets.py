"""scripts/make_cloud_secrets.py (P-31): the Streamlit Secrets block, built from .env and the
Firebase key file, without any value ever being printed. All values here are fake."""

import json
import tomllib

from scripts.make_cloud_secrets import build, main

KEY = {
    "type": "service_account",
    "project_id": "demo-project",
    "private_key_id": "abc123",
    "private_key": "not-a-real-key\nsecond line",  # a backslash-n inside, as in real key files
    "client_email": "svc@demo-project.iam.gserviceaccount.com",
}


def write_env(tmp_path, key_path, extra=""):
    env = tmp_path / ".env"
    env.write_text(
        "# comment\n"
        "FIREBASE_PROJECT_ID=demo-project\n"
        "FIREBASE_DATABASE_URL=https://demo.firebaseio.com\n"
        f"GOOGLE_APPLICATION_CREDENTIALS={key_path}\n"
        "DATABASE_URL=sqlite:///data/jal_drishti.sqlite\n"
        "TELEGRAM_TOKEN=123:fake-token\n"
        "TELEGRAM_ADMIN_CHAT_IDS=11,22\n"
        "TELEGRAM_TEST_GROUP_ID=-555\n"
        "LLM_PROVIDER=gemini\n"
        "GEMINI_API_KEY= fake-gemini-key \n" + extra,
        encoding="utf-8",
    )
    return env


def test_the_block_is_valid_toml_with_the_cloud_names_only(tmp_path):
    key_path = tmp_path / "key.json"
    key_path.write_text(json.dumps(KEY), encoding="utf-8")
    text, report = build(write_env(tmp_path, key_path))
    secrets = tomllib.loads(text)
    assert secrets["GEMINI_API_KEY"] == "fake-gemini-key"  # spaces around the value removed
    assert secrets["TELEGRAM_TEST_GROUP_ID"] == "-555"
    assert json.loads(secrets["FIREBASE_SERVICE_ACCOUNT_JSON"]) == KEY  # the key survives exactly
    assert "DATABASE_URL" not in secrets and "GOOGLE_APPLICATION_CREDENTIALS" not in secrets
    assert report["missing"] == []


def test_missing_values_and_a_broken_key_file_are_reported(tmp_path):
    key_path = tmp_path / "key.json"
    key_path.write_text("{not json", encoding="utf-8")
    env = write_env(tmp_path, key_path)
    env.write_text(
        env.read_text(encoding="utf-8").replace("TELEGRAM_TOKEN=123:fake-token", "TELEGRAM_TOKEN=")
    )
    text, report = build(env)
    secrets = tomllib.loads(text)
    assert "TELEGRAM_TOKEN" in report["missing"] and "TELEGRAM_TOKEN" not in secrets
    assert "FIREBASE_SERVICE_ACCOUNT_JSON" not in secrets
    assert "not valid JSON" in report["key_problem"]


def test_nothing_secret_is_printed_and_the_file_is_written(tmp_path, capsys):
    key_path = tmp_path / "key.json"
    key_path.write_text(json.dumps(KEY), encoding="utf-8")
    out = tmp_path / ".streamlit" / "secrets.toml"
    assert main(["--env", str(write_env(tmp_path, key_path)), "--out", str(out)]) == 0
    printed = capsys.readouterr().out
    for value in ("fake-gemini-key", "123:fake-token", "not-a-real-key", "demo.firebaseio", "svc@"):
        assert value not in printed
    assert "GEMINI_API_KEY" in printed and str(out) in printed
    assert tomllib.loads(out.read_text(encoding="utf-8"))["LLM_PROVIDER"] == "gemini"
