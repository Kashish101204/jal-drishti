"""Pre-setup checker for JAL-DRISHTI (project rules §0, feature F00).

Run from the repository root:

    python scripts/check_setup.py

It prints a present / missing table for:
  * tools from project rules §0.1 (git, Python 3.11, PlatformIO, Node.js, Firebase CLI, Java),
  * files the team must create (.env, firmware config.h, the blueprint PDF, legacy code),
  * every variable NAME listed in .env.example, and whether .env gives it a non-empty value.

SAFETY RULE (project rules §7): this is the only code allowed to open .env, and it may only
report variable NAMES. No function here returns, prints or logs a value. The firmware
config.h is checked for existence only; it is never opened.

Only the standard library is used, so the script works before any `pip install`.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

# Python version required by blueprint §2.1 and project rules §6.
REQUIRED_PYTHON = (3, 11)

# Minimum Java major version for the Firebase Emulator Suite (project rules §0.1).
MIN_JAVA_MAJOR = 11

# A line in a .env file looks like:  NAME=value   (optionally prefixed with "export ").
_ENV_LINE = re.compile(r"^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$")


@dataclass(frozen=True)
class CheckResult:
    """One row of the report. `detail` must never contain a secret value."""

    item: str
    ok: bool
    detail: str = ""


# ---------------------------------------------------------------------------
# .env handling — names only
# ---------------------------------------------------------------------------


def declared_names(env_text: str) -> list[str]:
    """Return variable names declared in .env-style text, in order, without values."""
    names: list[str] = []
    for line in env_text.splitlines():
        if line.lstrip().startswith("#"):
            continue
        match = _ENV_LINE.match(line)
        if match and match.group(1) not in names:
            names.append(match.group(1))
    return names


def names_with_values(env_text: str) -> set[str]:
    """Return the set of variable NAMES that have a non-empty value.

    The value is inspected only to decide "empty or not" and is discarded immediately.
    """
    filled: set[str] = set()
    for line in env_text.splitlines():
        if line.lstrip().startswith("#"):
            continue
        match = _ENV_LINE.match(line)
        if not match:
            continue
        raw_value = match.group(2).split(" #", 1)[0].strip().strip("'\"")
        if raw_value:
            filled.add(match.group(1))
    return filled


def check_env_vars(example_path: Path, env_path: Path) -> list[CheckResult]:
    """Compare the names in .env.example with what .env fills in. Names only."""
    if not example_path.exists():
        return [CheckResult(".env.example", False, "template missing")]
    expected = declared_names(example_path.read_text(encoding="utf-8"))
    if not env_path.exists():
        return [
            CheckResult(f"env: {name}", False, ".env file not created yet") for name in expected
        ]
    filled = names_with_values(env_path.read_text(encoding="utf-8"))
    return [
        CheckResult(f"env: {name}", name in filled, "set" if name in filled else "empty or missing")
        for name in expected
    ]


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------


def _run_version(command: list[str]) -> str | None:
    """Run `command` and return the first output line, or None if it cannot run."""
    exe = shutil.which(command[0])
    if exe is None:
        return None
    try:
        proc = subprocess.run(
            [exe, *command[1:]], capture_output=True, text=True, timeout=30, check=False
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    output = (proc.stdout or proc.stderr).strip()
    return output.splitlines()[0] if output else None


def parse_java_major(version_line: str) -> int | None:
    """Extract the Java major version from a `java -version` line ("1.8.0" -> 8, "17.0.2" -> 17)."""
    match = re.search(r'version "(\d+)(?:\.(\d+))?', version_line)
    if not match:
        return None
    major = int(match.group(1))
    if major == 1 and match.group(2):  # old "1.x" numbering
        return int(match.group(2))
    return major


def check_python() -> CheckResult:
    """Python 3.11 must be available, either as the current interpreter or via the py launcher."""
    current = sys.version_info[:2]
    if current == REQUIRED_PYTHON:
        return CheckResult("Python 3.11", True, f"running {sys.version.split()[0]}")
    launcher = _run_version(["py", "-3.11", "--version"])
    if launcher and launcher.startswith("Python 3.11"):
        return CheckResult("Python 3.11", True, f"{launcher} via py launcher")
    return CheckResult(
        "Python 3.11", False, f"running {current[0]}.{current[1]}; install Python 3.11"
    )


def check_serial_port(pio_found: bool, first_line: str | None) -> CheckResult:
    """Interpret `pio device list`: no PlatformIO, no device plugged in, or a port found."""
    if not pio_found:
        return CheckResult("ESP32 serial port", False, "needs PlatformIO to list ports")
    if not first_line:
        return CheckResult("ESP32 serial port", False, "no serial device found; plug in the ESP32")
    return CheckResult("ESP32 serial port", True, f"first port: {first_line}")


def check_tools() -> list[CheckResult]:
    results = [check_python()]
    simple_tools = [
        ("Git", ["git", "--version"], "install Git"),
        ("PlatformIO", ["pio", "--version"], "pip install platformio"),
        ("Node.js", ["node", "--version"], "install Node.js LTS"),
        ("Firebase CLI", ["firebase", "--version"], "npm install -g firebase-tools"),
    ]
    for label, command, hint in simple_tools:
        version = _run_version(command)
        results.append(CheckResult(label, version is not None, version or hint))

    java_line = _run_version(["java", "-version"])
    java_major = parse_java_major(java_line) if java_line else None
    java_ok = java_major is not None and java_major >= MIN_JAVA_MAJOR
    results.append(
        CheckResult(
            f"Java JDK >= {MIN_JAVA_MAJOR}",
            java_ok,
            java_line if java_line else "install a JDK (11 or newer)",
        )
    )

    pio_found = shutil.which("pio") is not None
    ports = _run_version(["pio", "device", "list"]) if pio_found else None
    results.append(check_serial_port(pio_found, ports))
    return results


# ---------------------------------------------------------------------------
# Files the team provides
# ---------------------------------------------------------------------------


def _has_content(folder: Path) -> bool:
    return folder.is_dir() and any(p.name != ".gitkeep" for p in folder.iterdir())


def check_files(root: Path) -> list[CheckResult]:
    blueprint = root / "docs" / "blueprint" / "JAL-DRISHTI_Software_Blueprint.pdf"
    return [
        CheckResult(".env", (root / ".env").exists(), "copy .env.example to .env"),
        # Existence only: config.h holds Wi-Fi and Firebase credentials and is never opened.
        CheckResult(
            "firmware/include/config.h",
            (root / "firmware" / "include" / "config.h").exists(),
            "copy config.example.h to config.h",
        ),
        CheckResult("blueprint PDF", blueprint.exists(), "place it in docs/blueprint/"),
        CheckResult(
            "legacy sketches",
            _has_content(root / "firmware" / "legacy"),
            "copy original sketches into firmware/legacy/",
        ),
        CheckResult(
            "legacy CSV logs",
            _has_content(root / "data" / "raw" / "legacy"),
            "copy water_data.csv into data/raw/legacy/ (if any exists)",
        ),
    ]


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------


def format_report(sections: dict[str, list[CheckResult]]) -> str:
    lines: list[str] = []
    for title, results in sections.items():
        lines.append(f"\n== {title} ==")
        for r in results:
            status = "PRESENT" if r.ok else "MISSING"
            lines.append(f"  [{status:7}] {r.item:<38} {r.detail}")
    return "\n".join(lines)


def main() -> int:
    sections = {
        "Tools (project rules section 0.1)": check_tools(),
        "Files (project rules sections 0.2-0.4)": check_files(REPO_ROOT),
        "Environment variables (names only, never values)": check_env_vars(
            REPO_ROOT / ".env.example", REPO_ROOT / ".env"
        ),
    }
    print("JAL-DRISHTI setup check")
    print(format_report(sections))
    missing = sum(not r.ok for results in sections.values() for r in results)
    print(f"\n{missing} item(s) missing.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
