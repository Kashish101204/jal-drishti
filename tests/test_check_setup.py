"""Tests for scripts/check_setup.py (F00).

The key property: the checker reports variable NAMES and never leaks a VALUE.
All tests use temporary files; the real .env is never touched.
"""

from pathlib import Path

from scripts.check_setup import (
    CheckResult,
    check_env_vars,
    check_files,
    check_serial_port,
    declared_names,
    format_report,
    names_with_values,
    parse_java_major,
)

SECRET = "sk-THIS-IS-A-FAKE-SECRET-123"

EXAMPLE = """\
# comment line
FIREBASE_PROJECT_ID=
TELEGRAM_TOKEN=
ANTHROPIC_API_KEY=
"""


def test_declared_names_ignores_comments_and_keeps_order():
    assert declared_names(EXAMPLE) == ["FIREBASE_PROJECT_ID", "TELEGRAM_TOKEN", "ANTHROPIC_API_KEY"]


def test_names_with_values_detects_filled_and_empty():
    text = f'FIREBASE_PROJECT_ID=my-proj\nTELEGRAM_TOKEN=\nexport ANTHROPIC_API_KEY="{SECRET}"\n'
    assert names_with_values(text) == {"FIREBASE_PROJECT_ID", "ANTHROPIC_API_KEY"}


def test_quoted_empty_value_counts_as_empty():
    assert names_with_values('TELEGRAM_TOKEN=""\n') == set()


def test_check_env_vars_reports_names_and_never_values(tmp_path: Path):
    example = tmp_path / ".env.example"
    env = tmp_path / ".env"
    example.write_text(EXAMPLE, encoding="utf-8")
    env.write_text(f"TELEGRAM_TOKEN={SECRET}\n", encoding="utf-8")

    results = check_env_vars(example, env)
    by_item = {r.item: r.ok for r in results}
    assert by_item == {
        "env: FIREBASE_PROJECT_ID": False,
        "env: TELEGRAM_TOKEN": True,
        "env: ANTHROPIC_API_KEY": False,
    }
    report = format_report({"env": results})
    assert SECRET not in report
    assert all(SECRET not in r.detail for r in results)


def test_check_env_vars_when_env_missing(tmp_path: Path):
    example = tmp_path / ".env.example"
    example.write_text(EXAMPLE, encoding="utf-8")
    results = check_env_vars(example, tmp_path / ".env")
    assert len(results) == 3
    assert not any(r.ok for r in results)


def test_check_files_existence_only(tmp_path: Path):
    (tmp_path / "firmware" / "include").mkdir(parents=True)
    (tmp_path / "firmware" / "legacy").mkdir()
    (tmp_path / "firmware" / "legacy" / ".gitkeep").write_text("")
    config_h = tmp_path / "firmware" / "include" / "config.h"
    config_h.write_text(f'#define WIFI_PASSWORD "{SECRET}"\n', encoding="utf-8")

    results = {r.item: r for r in check_files(tmp_path)}
    assert results["firmware/include/config.h"].ok is True
    assert results[".env"].ok is False
    assert results["legacy sketches"].ok is False  # .gitkeep alone does not count
    assert SECRET not in format_report({"files": list(results.values())})


def test_parse_java_major():
    assert parse_java_major('openjdk version "17.0.2" 2022-01-18') == 17
    assert parse_java_major('java version "1.8.0_281"') == 8
    assert parse_java_major("garbage") is None


def test_serial_port_three_cases():
    assert "needs PlatformIO" in check_serial_port(False, None).detail
    no_device = check_serial_port(True, None)
    assert no_device.ok is False and "plug in the ESP32" in no_device.detail
    found = check_serial_port(True, "COM5")
    assert found.ok is True and "COM5" in found.detail


def test_format_report_marks_status():
    text = format_report({"t": [CheckResult("Git", True, "v2"), CheckResult("pio", False, "x")]})
    assert "[PRESENT] Git" in text
    assert "[MISSING] pio" in text
