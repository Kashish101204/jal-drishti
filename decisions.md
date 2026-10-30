# JAL-DRISHTI — Decision log (append-only)

> Never edit or delete past entries. To change a decision, add a new entry that says `Supersedes D-xxx`
> (CLAUDE.md §4.2). Steps: `S-nn`. Decisions: `D-nnn`. Proposals: `P-n`.

---

## Step S-00 — Project setup   (2026-10-30)
Feature(s): F00 (Project setup)
Blueprint sections: §12.1 (layout), §2.1 (stack), §3.1 (config.h), §4.3 (secrets), §11 (CI)
Goal: Create the repository skeleton, tooling, CI, secret hygiene, setup checker and both docs, and
record the CLAUDE.md §0 pre-setup status.
What was done:
- Created the repo at `C:\Users\HP\jal-drishti` (team's choice) and ran `git init -b main`.
- Built the folder layout per §12.1 (empty Python packages under `backend/`, `bot/`, `dashboard/`), plus
  `data/synthetic/`, `firmware/legacy/`, `data/raw/legacy/`.
- Added `.gitignore`, `.env.example`, `firmware/include/config.example.h`, `firmware/platformio.ini`, a
  placeholder `firmware/src/main.cpp`, `requirements.txt`, `requirements-dev.txt`, `pyproject.toml`
  (pytest + ruff + black config), `.pre-commit-config.yaml`, `.github/workflows/ci.yml`.
- Wrote `scripts/check_setup.py` (stdlib only; reports names, never values) and its tests.
- Copied CLAUDE.md into the repo (it was supplied in chat). The blueprint PDF was supplied in chat
  only and is not on disk (HT-05).
- Legacy sketches and `water_data.csv`: the team reports they do not have them. Folders were created
  empty and nothing was imported (HT-06).
- Pre-setup check: Git and Node present. Python 3.11, PlatformIO, Firebase CLI, Java and the GitHub
  repo are missing (table in architecture.md §11).
Files created / changed: CLAUDE.md, README.md, architecture.md, decisions.md, .gitignore, .env.example,
.pre-commit-config.yaml, pyproject.toml, requirements.txt, requirements-dev.txt, .github/workflows/ci.yml,
firmware/platformio.ini, firmware/include/config.example.h, firmware/src/main.cpp,
scripts/check_setup.py, tests/test_check_setup.py, tests/test_repo_layout.py, config/README.md,
docs/blueprint/README.md, `__init__.py` and `.gitkeep` files across the skeleton.
Tests run (Python 3.13.5 interim venv, see D-006):
- `pytest -q` → 56 passed, 0 failed, 0 skipped
- `ruff check .` → All checks passed
- `python scripts/check_setup.py` → runs; 20 items reported MISSING (expected at this stage)
- `pio run -d firmware -e esp32dev` → NOT RUN (PlatformIO not installed; HT-02 / CI firmware job)
- CI → NOT RUN (no GitHub remote yet; HT-04)
HUMAN TASKS raised: HT-01 install Python 3.11 and re-run tests; HT-02 install PlatformIO and build the
firmware; HT-03 install Firebase CLI and Java; HT-04 create the GitHub repo, push, confirm CI green;
HT-05 put the blueprint PDF in docs/blueprint/; HT-06 legacy code/data (not available, confirm);
HT-07 create .env and config.h and run check_setup.py. Full steps in architecture.md §11.
Status: PARTIAL (CI has not run yet because no GitHub repo exists; tests ran on Python 3.13 instead of
3.11; firmware build not yet verified because PlatformIO is not installed)

### D-001 — Repository location
Type: IN-SCOPE
Context: No project folder existed on the laptop.
Options considered: home folder `C:\Users\HP\jal-drishti`; OneDrive Desktop.
Decision: `C:\Users\HP\jal-drishti` (chosen by the team).
Rationale: Keeps git and SQLite files out of OneDrive sync.
Consequences / follow-ups: none.

### D-002 — Dependency files and PlatformIO install
Type: IN-SCOPE
Context: F00 requires `requirements.txt`. Pinning approved libraries is in scope (CLAUDE.md §3.3).
PlatformIO 6.1.16 pins a starlette version that conflicts with FastAPI 0.115.5, so pip cannot
install both in one environment.
Options considered: one combined file; separate runtime/dev files with PlatformIO installed on its own.
Decision: `requirements.txt` pins the core backend stack only (pydantic, python-dotenv, numpy, pandas,
scipy, fastapi, apscheduler). `requirements-dev.txt` adds pytest, ruff, black, pre-commit.
PlatformIO is installed separately (`pip install --user platformio==6.1.16`, and in its own CI job).
Libraries for later features are added and pinned in the step that first uses them.
Rationale: Keeps CI fast and avoids installing heavy ML/GenAI packages before they are used.
Avoids the starlette conflict.
Consequences / follow-ups: Each later step adds its own pinned dependencies.

### D-003 — Extra folders beyond §12.1
Type: IN-SCOPE
Context: CLAUDE.md §8 requires `data/synthetic/`; F00 requires `firmware/legacy/` and `data/raw/legacy/`.
§12.1 lists `ml/` contents (anomaly, classify, attribution, forecast, models).
Decision: Created those folders. `backend/ml/*` subfolders are Python packages. `scripts/` holds
`check_setup.py`, as CLAUDE.md §0.4 specifies.
Rationale: Required by CLAUDE.md; does not change the §12.1 layout.
Consequences / follow-ups: none.

### D-004 — platformio.ini lives in firmware/
Type: IN-SCOPE
Context: §12.1 puts the unified sketch under `firmware/`.
Options considered: `platformio.ini` at the repo root; inside `firmware/`.
Decision: `firmware/platformio.ini` with envs `esp32dev` (espressif32@6.9.0, OneWire 2.3.8,
DallasTemperature 3.12.0) and `native` (Unity, for host tests from F01). Build with
`pio run -d firmware`. The Firebase library is deliberately left out until P-1 is decided in F01
(CLAUDE.md §9 item 1). A placeholder `main.cpp` lets the build job verify the toolchain now.
Rationale: Keeps firmware self-contained and the repo root uncluttered.
Consequences / follow-ups: F01 replaces `main.cpp` and adds the chosen Firebase library.

### D-005 — Secrets scanner: gitleaks
Type: IN-SCOPE
Context: CLAUDE.md §6 approves "gitleaks or similar".
Decision: gitleaks, in CI (`gitleaks/gitleaks-action@v2`) and in pre-commit (v8.21.2).
Rationale: Named in CLAUDE.md; free for personal and organisation repos on GitHub Actions.
Consequences / follow-ups: If CI reports a licence requirement for an organisation account, raise it with the team.

### D-006 — Interim test interpreter
Type: IN-SCOPE
Context: Python 3.11 is not installed; only 3.13.5 is. The team will install 3.11 (HT-01).
Decision: For S-00 only, tests ran in a throw-away Python 3.13 venv outside the repo. CI is configured
for 3.11, the approved version. Python 3.13 is not adopted for the project.
Rationale: Gives honest test evidence now without changing the approved stack.
Consequences / follow-ups: Re-run the suite on 3.11 (HT-01) and record the result in the next step.

### D-007 — check_setup.py uses only the standard library
Type: IN-SCOPE
Context: The checker must work before any `pip install`, and must never expose a secret (CLAUDE.md §7).
Decision: A hand-written `.env` parser that returns only the set of names with non-empty values.
`config.h` is checked for existence only and never opened. Printed output is ASCII-only, so the
Windows console shows it correctly.
Rationale: No dependency; easy to audit in a viva. A test plants a fake secret and checks that it
never appears in the output.
Consequences / follow-ups: none.
