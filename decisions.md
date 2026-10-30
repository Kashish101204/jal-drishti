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

---

## Step S-01 — F00 completion: tool installs, Python 3.11 run, firmware build   (2026-10-30)
Feature(s): F00 (Project setup)
Blueprint sections: §2.1 (stack), §11 (testing), §12.1
Goal: Close the S-00 human tasks Claude Code can do itself, at the team's request ("can u not do that urself?").
What was done:
- Installed per-user, no admin rights: Python 3.11.9 (winget); PlatformIO 6.1.16 (`pip install --user`,
  Scripts folder added to user PATH); Firebase CLI 14.11.0 (npm); Temurin JDK 17.0.20.1 (portable ZIP,
  user PATH and JAVA_HOME); GitHub CLI 2.103.3 (winget).
- Created the project venv `.venv` on Python 3.11.9 and installed `requirements-dev.txt`.
- First `pio run` failed: DallasTemperature 3.12.0 does not exist in the PlatformIO registry
  (published versions: 3.8.0, 3.9.1, 3.11.0, 4.0.4–4.0.6). Pinned 3.11.0 and the build succeeded.
- Fixed a checker bug: with PlatformIO present but no board plugged in, it wrongly said "needs PlatformIO".
  Added `check_serial_port()` and a test for its three cases.
- Recorded that the legacy sketches and CSV are not available (team answer in S-00).
- Not done, because the team's own login is needed: `gh auth login` (GitHub repo + CI) and `firebase login`.
  The blueprint PDF exists only in chat and cannot be written to disk by Claude Code. No board was
  connected, so there is no serial port.
Files created / changed: firmware/platformio.ini, scripts/check_setup.py, tests/test_check_setup.py,
architecture.md, decisions.md. Outside the repo: user PATH and JAVA_HOME environment variables.
Tests run (Python 3.11.9, `.venv`):
- `pytest -q` → 57 passed, 0 failed, 0 skipped
- `ruff check .` → All checks passed
- `pio run -d firmware -e esp32dev` → SUCCESS (RAM/flash: flash 20.4% used)
- `python scripts/check_setup.py` → all 6 tools PRESENT; serial port: no device found;
  .env, config.h, blueprint PDF, legacy files MISSING
- CI → NOT RUN (no GitHub remote; HT-04)
HUMAN TASKS raised: HT-02b plug in ESP32 and report COM port; HT-03b `firebase login`; HT-04 `gh auth login`;
HT-05 blueprint PDF; HT-07 secrets (unchanged). Details in architecture.md §11.
Status: PARTIAL (CI not yet run: waiting on the team's GitHub login)

### D-008 — DallasTemperature pinned to 3.11.0
Type: IN-SCOPE (Supersedes the DallasTemperature version in D-004; the rest of D-004 stands)
Context: D-004 pinned 3.12.0, which does not exist, so the build failed.
Options considered: 3.11.0 (stable since 2022); 4.0.6 (newest major version).
Decision: 3.11.0.
Rationale: Long-standing stable release used with OneWire 2.3.x; a new major version brings no benefit
for reading a single DS18B20. Can be revisited in F01 if needed.
Consequences / follow-ups: none.

### D-009 — Firebase CLI 14.11.0
Type: IN-SCOPE
Context: firebase-tools 13.24.1 installed but crashed on start (`ERR_REQUIRE_ESM`: a newer `uuid`
pulled in by its `universal-analytics` dependency cannot be `require()`d on Node 20.12).
Decision: firebase-tools 14.11.0, which runs on the installed Node v20.12.2.
Rationale: Firebase CLI is approved (CLAUDE.md §0.1); only the version changed.
Consequences / follow-ups: The F02 emulator tests use this version.

### D-010 — Per-user tool installs, JDK as a portable ZIP
Type: IN-SCOPE
Context: The team asked Claude Code to install the CLAUDE.md §0.1 tools. The Temurin winget package
has no per-user installer and would need admin rights.
Decision: Everything was installed per-user. The JDK is the official Temurin 17 ZIP (Adoptium API),
extracted to `%LOCALAPPDATA%\Programs\Temurin`, with JAVA_HOME and PATH set for the user.
Rationale: No admin prompt; easy to remove (delete the folder and the PATH entry).
Consequences / follow-ups: Open a new terminal for PATH changes to take effect.

### D-011 — Tests now run on Python 3.11
Type: IN-SCOPE (Supersedes D-006)
Context: Python 3.11.9 is now installed.
Decision: The project venv `.venv` uses 3.11.9. The interim 3.13 venv is no longer used.
Rationale: Matches the approved stack (blueprint §2.1).
Consequences / follow-ups: none.

### D-012 — Legacy sketches and data not available
Type: IN-SCOPE
Context: F00 includes importing the legacy sketches and `water_data.csv`; the team says they do not have them.
Decision: `firmware/legacy/` and `data/raw/legacy/` stay empty. F01 will be written from blueprint §3
and the frozen pin map.
Rationale: Nothing can be imported; nothing is invented (CLAUDE.md §8).
Consequences / follow-ups: At F01 the team must confirm the current pH equation (§5.1 quotes
pH = −5.70 × V + 12.73) and the turbidity mapping. If old files turn up, they are imported unchanged.

---

## Step S-02 — F00 completion: GitHub repo and green CI   (2026-10-30)
Feature(s): F00 (Project setup)
Blueprint sections: §11 ("CI workflow that runs the unit tests and a secrets scan on every push")
Goal: Push the repository to GitHub and get all CI jobs green.
What was done:
- The team logged in with `gh auth login` (account Kashish101204, which matches the local git identity).
- Created the **private** repo https://github.com/Kashish101204/jal-drishti with `gh repo create` and pushed `main`.
- First CI run (41023116957): tests and firmware passed, but the secrets-scan job failed. This was NOT a
  leak: gitleaks-action@v2 built the range `<first commit>^..<last commit>`, the first commit has no
  parent, so git errored and the action exited 1 ("no leaks found in partial scan").
- Replaced the action with the gitleaks 8.21.2 CLI scanning the whole history (D-013). Bumped
  `actions/checkout` to v5 and `actions/setup-python` to v6, because GitHub warned the old versions use
  deprecated Node 20 (D-014).
Files created / changed: .github/workflows/ci.yml, architecture.md, decisions.md
Tests run:
- GitHub Actions run 41023324622 → all 3 jobs passed: secrets scan (3 commits scanned, no leaks found),
  pytest + ruff on Python 3.11, firmware build (`pio run`)
- Local `pytest -q` on Python 3.11.9 → 57 passed, 0 failed (unchanged code)
HUMAN TASKS raised: none new. Still open: HT-02b ESP32 COM port, HT-03b `firebase login`, HT-05 blueprint PDF,
HT-07 secrets.
Status: DONE. F00 meets its "Done when" (pytest runs, CI green, both docs exist, pre-setup status recorded).
The blueprint PDF itself is still missing (HT-05).

### D-013 — gitleaks CLI instead of the gitleaks GitHub Action
Type: IN-SCOPE (Supersedes the CI part of D-005; pre-commit gitleaks is unchanged)
Context: gitleaks-action@v2 fails on the first push of any new branch (see S-02).
Options considered: re-run and hope later pushes work; pass a custom range; run the CLI over the full history.
Decision: Download the pinned gitleaks 8.21.2 release in CI and run `gitleaks git --redact --verbose .`
over the full history on every push.
Rationale: Simple, the same version as pre-commit, covers every commit including the first; the repo is
small, so a full scan takes seconds. `--redact` keeps any finding out of the public log.
Consequences / follow-ups: If the history grows large, switch to scanning only the pushed range.

### D-014 — GitHub Actions versions
Type: IN-SCOPE
Context: GitHub warned that checkout@v4 and setup-python@v5 run on deprecated Node 20.
Decision: actions/checkout@v5, actions/setup-python@v6. actions/cache stays at v4.
Rationale: Removes the deprecation path; there is no change in behaviour for our jobs.
Consequences / follow-ups: none.
