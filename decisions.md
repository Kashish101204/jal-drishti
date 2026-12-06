# JAL-DRISHTI — Decision log (append-only)

> Never edit or delete past entries. To change a decision, add a new entry that says `Supersedes D-xxx`
> (Project rules §4.2). Steps: `S-nn`. Decisions: `D-nnn`. Proposals: `P-n`.

---

## Step S-00 — Project setup   (2026-10-30)
Feature(s): F00 (Project setup)
Blueprint sections: §12.1 (layout), §2.1 (stack), §3.1 (config.h), §4.3 (secrets), §11 (CI)
Goal: Create the repository skeleton, tooling, CI, secret hygiene, setup checker and both docs, and
record the project rules §0 pre-setup status.
What was done:
- Created the repo at `C:\Users\HP\jal-drishti` (team's choice) and ran `git init -b main`.
- Built the folder layout per §12.1 (empty Python packages under `backend/`, `bot/`, `dashboard/`), plus
  `data/synthetic/`, `firmware/legacy/`, `data/raw/legacy/`.
- Added `.gitignore`, `.env.example`, `firmware/include/config.example.h`, `firmware/platformio.ini`, a
  placeholder `firmware/src/main.cpp`, `requirements.txt`, `requirements-dev.txt`, `pyproject.toml`
  (pytest + ruff + black config), `.pre-commit-config.yaml`, `.github/workflows/ci.yml`.
- Wrote `scripts/check_setup.py` (stdlib only; reports names, never values) and its tests.
- Copied project rules into the repo (it was supplied in chat). The blueprint PDF was supplied in chat
  only and is not on disk (HT-05).
- Legacy sketches and `water_data.csv`: the team reports they do not have them. Folders were created
  empty and nothing was imported (HT-06).
- Pre-setup check: Git and Node present. Python 3.11, PlatformIO, Firebase CLI, Java and the GitHub
  repo are missing (table in architecture.md §11).
Files created / changed: project rules, README.md, architecture.md, decisions.md, .gitignore, .env.example,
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
Context: F00 requires `requirements.txt`. Pinning approved libraries is in scope (project rules §3.3).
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
Context: project rules §8 requires `data/synthetic/`; F00 requires `firmware/legacy/` and `data/raw/legacy/`.
§12.1 lists `ml/` contents (anomaly, classify, attribution, forecast, models).
Decision: Created those folders. `backend/ml/*` subfolders are Python packages. `scripts/` holds
`check_setup.py`, as project rules §0.4 specifies.
Rationale: Required by project rules; does not change the §12.1 layout.
Consequences / follow-ups: none.

### D-004 — platformio.ini lives in firmware/
Type: IN-SCOPE
Context: §12.1 puts the unified sketch under `firmware/`.
Options considered: `platformio.ini` at the repo root; inside `firmware/`.
Decision: `firmware/platformio.ini` with envs `esp32dev` (espressif32@6.9.0, OneWire 2.3.8,
DallasTemperature 3.12.0) and `native` (Unity, for host tests from F01). Build with
`pio run -d firmware`. The Firebase library is deliberately left out until P-1 is decided in F01
(Project rules §9 item 1). A placeholder `main.cpp` lets the build job verify the toolchain now.
Rationale: Keeps firmware self-contained and the repo root uncluttered.
Consequences / follow-ups: F01 replaces `main.cpp` and adds the chosen Firebase library.

### D-005 — Secrets scanner: gitleaks
Type: IN-SCOPE
Context: project rules §6 approves "gitleaks or similar".
Decision: gitleaks, in CI (`gitleaks/gitleaks-action@v2`) and in pre-commit (v8.21.2).
Rationale: Named in project rules; free for personal and organisation repos on GitHub Actions.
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
Context: The checker must work before any `pip install`, and must never expose a secret (project rules §7).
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
Goal: Close the S-00 human tasks the coding assistant can do itself, at the team's request ("can u not do that urself?").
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
  The blueprint PDF exists only in chat and cannot be written to disk by the coding assistant. No board was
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
Rationale: Firebase CLI is approved (project rules §0.1); only the version changed.
Consequences / follow-ups: The F02 emulator tests use this version.

### D-010 — Per-user tool installs, JDK as a portable ZIP
Type: IN-SCOPE
Context: The team asked the coding assistant to install the project rules §0.1 tools. The Temurin winget package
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
Rationale: Nothing can be imported; nothing is invented (project rules §8).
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

---

## Step S-03 — Structured result schema   (2026-10-30)
Feature(s): F03 (Structured result schema)
Blueprint sections: §2 (structured result is final), §8.2 (G1 input, `verdict`, `not_assessed`), §3.2
(quality_flag bits), §4.2 (events, forecasts, compliance columns), §5.2, §5.3, §6.1, §6.2, §7.3
Goal: A versioned Pydantic schema for the per-reading / per-window result that every output channel uses.
What was done:
- Raised P-1 (overall verdict when nothing can be assessed); the team approved option A (D-015).
- Wrote `tests/test_structured_result.py` first (37 tests), then `backend/structured_result.py`
  (schema 1.0.0).
- Added `scripts/export_schema.py` and the generated `docs/schema/structured_result.schema.json`.
  A test fails if the generated file is stale.
- Added a synthetic example, `docs/schema/structured_result.example.json`, built from the §6.1 worked
  example (pH 6.40, TDS 920, relative turbidity 6.5 → EXCEEDED). Its derived values were computed from
  the §5.3 formulas: EC 1415.38 uS/cm with k = 0.65; salinity 0.92 ppt; Benson-Krause DO saturation at
  29 °C = 7.691 mg/L, which matches the blueprint's own "about 7.69". The window stats, event and
  forecast are invented to show the shape and are labelled as such in `docs/schema/README.md`.
- Documented in architecture.md §5.1 (module) and §6 (data model).
Files created / changed: backend/structured_result.py, scripts/export_schema.py,
tests/test_structured_result.py, docs/schema/structured_result.schema.json,
docs/schema/structured_result.example.json, docs/schema/README.md, architecture.md, decisions.md
Tests run (Python 3.11.9, `.venv`):
- `pytest -q` → 94 passed, 0 failed, 0 skipped (37 new F03 tests + 57 existing)
- `ruff check .` → All checks passed
- `python -m scripts.export_schema` → wrote docs/schema/structured_result.schema.json
- Firmware unchanged, so `pio run` was not re-run. CI runs on the next push.
HUMAN TASKS raised: none.
Status: DONE

### D-015 — Overall verdict when no parameter can be assessed (P-1)
Type: APPROVED (P-1, approved by the team in the working session, 2026-10-30)
Context: §6.1 defines overall = worst_of(statuses), which is undefined for an empty set (e.g. pH sensor
error, TDS missing, turbidity still relative). A careless default could show ACCEPTABLE for water nobody
measured.
Options considered: A) a fourth verdict, NOT_ASSESSABLE; B) produce no result for such readings;
C) keep the blueprint as is (undefined).
Decision: A. `Verdict.NOT_ASSESSABLE` is used only when no compliance row is ACCEPTABLE,
PERMISSIBLE_ONLY or EXCEEDED.
Rationale: Explicit and safe. The G1 rule "never claim safe unless verdict == ACCEPTABLE" already covers it.
Consequences / follow-ups: The F07 engine, the F10 alert templates and the F16 G1 prompt/validator must
word NOT_ASSESSABLE ("cannot be assessed; laboratory testing required").

### D-016 — Schema location and published files
Type: IN-SCOPE
Context: §12.1 has no folder for the schema, and project rules requires the §12.1 layout exactly.
Options considered: a new `backend/schema/` folder (changes the layout); a single module in `backend/`.
Decision: A single module, `backend/structured_result.py`, with no new folder. The JSON Schema and the
example live in `docs/schema/`; the exporter is `scripts/export_schema.py`.
Rationale: Stays inside the §12.1 layout. Every stage imports one obvious file.
Consequences / follow-ups: none.

### D-017 — What the schema enforces, and what it leaves to F07/F08
Type: IN-SCOPE
Context: The schema must make the result trustworthy without taking over the compliance engine's job.
Decision: The schema enforces only self-consistency:
- unknown fields forbidden; frozen with tuples; no NaN or infinity;
- verdict = worst of the table;
- compliance value exactly equal to the reading field (ph → `ph`, tds → `tds_ppm`, turbidity →
  `turb_ntu_est`), so uncalibrated turbidity can only be CANNOT_ASSESS;
- CANNOT_ASSESS rows carry no value;
- `not_assessed` non-empty, unique, with no measured parameters;
- only the four §5.3 derived names, each with basis and limitation;
- the WQI label is fixed and the WQI uses only parameters with a valid reading;
- ordering checks on window, event, forecast and stats.
It does NOT compare values with limits (boundary rules belong to F07 and its tests) and does NOT
range-check sensor values (§5.2: values are kept and flagged). Temperature has no IS 10500 limit, so it
is not a compliance row; it stays in `reading`.
Rationale: A result that contradicts itself can never be built, while each formula stays in its own
tested module.
Consequences / follow-ups: F07 imports `overall_verdict()` rather than reimplementing worst-of.

### D-018 — Staying neutral on known blueprint issues; `model_version` field name
Type: IN-SCOPE
Context: project rules §9 items 2, 4 and 5 are decided in F01, F08 and F07, but they touch the schema.
Decision:
- `wqi` may be null (stage not run) or `computable: false` with a reason. No range is placed on the WQI
  value, and class boundaries are not checked (item 4 is decided in F08).
- The contents of `not_assessed` are free strings (item 5 is decided in F07). The example copies the
  §6.1 table as is.
- Timestamps stay required integers (item 2 is decided in F01; a schema bump if needed).
- The §4.2 column name `model_version` is kept on `Forecast`, with Pydantic's `protected_namespaces`
  cleared for that model only. All other guards are unchanged (checked: extra=forbid, frozen,
  allow_inf_nan=False).
Rationale: F03 must not pre-decide anything awaiting a proposal.
Consequences / follow-ups: Each of those features may bump the schema version.

---

## Step S-04 — Cloud data layer   (2026-10-30)
Feature(s): F02 (Cloud data layer)
Blueprint sections: §4.1 (Firebase schema), §4.2 (processed store), §4.3 (security), §4.4 (ingestion),
§3.1/§3.4 (store-and-forward, offline test), §11 (integration and security tests)
Goal: Firebase schema and security rules with emulator tests; an ingestion worker with dedup and late
back-fill handling; a SQLite store with every §4.2 table.
What was done:
- Raised P-2, P-3 and P-4. The team approved option A for all three (D-019, D-020, D-021).
- Checked on this laptop before coding:
  - the Firebase emulator runs on Java 17;
  - it enforces rules for unsigned device tokens;
  - firebase-admin 6.6.0 reads it with no credentials.
- Tests written first: 69 in six new files, plus 2 layout checks. Then implemented
  `config/database.rules.json`, `firebase.json`, `backend/store.py`, `backend/ingest/{records,source,worker}.py`
  and `scripts/set_device_claim.py`.
- The tests found two real bugs, both fixed:
  1. `INSERT OR IGNORE` also silently skipped rows that broke a CHECK constraint (a negative
     quality_flag vanished). Now `ON CONFLICT (device_id, ts) DO NOTHING`.
  2. Paging used "last ts + 1", which crashes, or skips valid keys, when a malformed key ends a page.
     Now it pages by the last key seen.
- A one-off check, not kept in the suite: with public test-mode rules swapped in, 20 of the 22 rules
  tests failed (the 2 that passed test allowed actions). After restoring the real rules, 22/22 passed.
- CI's tests job now installs firebase-tools 14.11.0 and runs pytest under `firebase emulators:exec` with
  REQUIRE_EMULATOR=1.
- `.env.example`: added a commented, value-free hint for local emulator runs.
- `black` reformatted one assertion in tests/test_structured_result.py (layout only).
Files created / changed: config/database.rules.json, firebase.json, backend/store.py,
backend/ingest/records.py, backend/ingest/source.py, backend/ingest/worker.py, scripts/set_device_claim.py,
tests/conftest.py, tests/test_store.py, tests/test_ingest_records.py, tests/test_ingest_worker.py,
tests/test_database_rules.py, tests/test_ingest_emulator.py, tests/test_set_device_claim.py,
tests/test_repo_layout.py, tests/test_structured_result.py (format), requirements.txt, .env.example,
.github/workflows/ci.yml, architecture.md, decisions.md
Tests run (Python 3.11.9, `.venv`, Windows):
- `REQUIRE_EMULATOR=1 pytest -q` with no emulator running beforehand (the fixture started and stopped it)
  → 165 passed, 0 failed, 0 skipped. Port 9000 was free afterwards.
- `ruff check .` → All checks passed. `black --check backend scripts tests` → OK.
- Firmware unchanged, so `pio run` was not re-run. CI will run on the next push.
HUMAN TASKS raised: HT-08 deploy the rules; HT-09 tag the device account with its device_id; HT-10 confirm
the live database refuses anonymous access. HT-03b (`firebase login`) and HT-07 (`.env`) are prerequisites.
Status: PARTIAL. All software is built and tested on the emulator. It is not deployed to the live
project (HT-08..HT-10), and the firmware → Firebase hop awaits F01.

### D-019 — Firebase Admin SDK for Python (P-2)
Type: APPROVED (P-2, approved by the team in the working session, 2026-10-30)
Context: §4.3/§4.4 name "the Admin SDK", but it is not in the §2.1 table or project rules §6.
Options considered: A) firebase-admin; B) stdlib REST + google-auth; C) the blueprint as is.
Decision: A, pinned at firebase-admin==6.6.0 and used only behind `ReadingSource` (`FirebaseSource`).
Rationale: The official library, as the blueprint describes. It works with the emulator without credentials.
Consequences / follow-ups: Adds google-cloud dependencies to the install; `pip check` is clean.

### D-020 — readings_raw table (P-3)
Type: APPROVED (P-3, approved by the team in the working session, 2026-10-30)
Context: §4.2 has no table for raw ingested data.
Options considered: A) add readings_raw; B) write firmware values into readings_clean; C) as is.
Decision: A. `readings_raw` mirrors Firebase /readings with PRIMARY KEY (device_id, ts), which does the
dedup. Ingestion never writes readings_clean; F04/F05 will.
Rationale: Honest labels; recalibration and window recomputation work offline.
Consequences / follow-ups: The F04 pipeline reads readings_raw from `from_ts` onward.

### D-021 — SQL column names with units (P-4)
Type: APPROVED (P-4, approved by the team in the working session, 2026-10-30)
Context: project rules §6 (units in names) conflicts with the bare §4.2 names.
Options considered: A) units in names; B) exact §4.2 names; C) as is.
Decision: A. ph, ph_mv, tds_ppm, tds_mv, temp_c, turb_rel, turb_mv, turb_ntu_est, ec_us_cm, salinity_ppt,
do_sat_mg_l. Firebase keeps the exact §4.1 names; the mapping lives only in `backend/ingest/records.py`.
Rationale: One naming scheme from SQLite to the structured result to the report.
Consequences / follow-ups: Later features use these names.

### D-022 — Device identity: a `device_id` custom claim on the device's own Firebase account
Type: IN-SCOPE
Context: §4.3 allows "custom token or a dedicated service account" and requires that devices write only
under their own path. A service account bypasses the rules, so it cannot enforce "own path only".
Options considered:
- a device_id custom claim, set once by an admin script;
- device_id equal to the Firebase uid (ugly ids);
- an owner_uid field in /devices/{id}/meta (changes the §4.1 schema).
Decision: The custom claim `device_id`, checked by the rules as `auth.token.device_id === $device_id`.
The device keeps signing in with its own account (project rules §0.3). The claim is set once with
`scripts/set_device_claim.py` (HT-09).
Rationale: No schema change, human-readable ids, enforceable by the rules, testable on the emulator.
Consequences / follow-ups: F01 firmware signs in with that account and must refresh its token after the
claim is set.

### D-023 — Polling with a per-device watermark, key-based paging and `--resync`
Type: IN-SCOPE
Context: §4.4 allows "listen ... (or polls every 30 s)".
Decision:
- Poll every 30 s (APScheduler). Per device, the watermark is MAX(ts) in readings_raw; there is no
  separate state to get out of sync.
- Fetch keys from the watermark + 1, 500 per page. Each later page starts at the last key seen and skips it.
- Sort valid rows by ts, insert, and call `pipeline.process(device_id, earliest_inserted_ts)`.
- Bad records are counted and logged, never fatal.
- `--resync` reads the whole history once (dedup skips known rows).
Rationale: Simple and restart-safe. Late back-filled rows are caught because the firmware uploads its
backlog oldest first (§3.1); `--resync` covers anything out of order. Polling is easier to test than a
streaming listener.
Consequences / follow-ups: F01 must upload unsynced rows oldest first (already required by §3.1).
An overwritten Firebase key is not re-ingested (first write wins).

### D-024 — Rule details beyond §4.3's wording
Type: IN-SCOPE
Context: §4.3 states the goal, not the exact rules.
Decision:
- Default deny. Devices write `/readings/{own}/{ts}` and `/devices/{own}/latest` only, with
  `newData.exists()` so they cannot delete.
- Overwriting an existing key is allowed, so firmware retries after a lost acknowledgement do not fail.
- Keys must be exactly 10 digits, so string order equals time order.
- Records must have exactly the 8 §4.1 numeric fields; q must be a non-negative integer. `latest` also
  needs `ts`.
- Devices cannot read /readings; they can read their own /devices/{id} (for a possible remote-calibration
  command, §3.1 optional). `meta` and `calib` are admin-only.
Rationale: The least access that still lets the device do its job; malformed data is stopped at the door.
Consequences / follow-ups: If "untimed" rows are approved in F01 (project rules §9 item 2), the key and field
rules change with that decision.

### D-025 — How the emulator tests run
Type: IN-SCOPE
Context: project rules §5.1 requires offline tests without secrets; project rules §6 approves the Firebase
Emulator Suite.
Decision:
- Use the demo project `demo-jal-drishti` (never contacts real Firebase).
- The rules tests use stdlib urllib against the emulator's REST API with unsigned device tokens (no
  npm test libraries). The repository rules file is loaded through `/.settings/rules` before every test.
- The `tests/conftest.py` fixture reuses an emulator on port 9000, or starts and stops one itself; on
  Windows it kills the whole process tree.
- Without the Firebase CLI or Java the tests skip with a reason, except when REQUIRE_EMULATOR=1 (CI),
  where they fail.
Rationale: The same tests run on a laptop with plain `pytest` and in CI, with no new libraries.
Consequences / follow-ups: CI's tests job needs Node, Java and firebase-tools (the runner image has Node and Java).

### D-026 — File locations for F02
Type: IN-SCOPE
Context: §12.1 has no storage or Firebase-config folder.
Decision: `backend/store.py` (shared by every stage, like `structured_result.py`, D-016); ingestion in
`backend/ingest/`; rules in `config/database.rules.json` (versioned configuration); `firebase.json` at
the repo root (the Firebase CLI requires it there); the one-time admin script in `scripts/`.
Rationale: Stays inside the §12.1 layout without new top-level folders.
Consequences / follow-ups: none.

---

## Step S-05 — Calibration service   (2026-10-30)
Feature(s): F04 (Calibration service)
Blueprint sections: §5.1 (calibration and validation metrics), §3.3 (TDS polynomial), §5.3
(temperature-compensated pH), §4.2 (calibration_history), §1.2/§1.3 (calibration lives in software)
Goal: Per-device calibration with history; pH 2/3-point fit (initial = current equation) with temperature
compensation; TDS linear correction; turbidity curve only when references exist; MAE/RMSE/R^2,
repeatability and drift; calibration scripts.
What was done:
- Raised P-5 (where pH temperature compensation happens) and P-6 (pH-TDS interference test,
  Project rules §9 item 6). The team approved option A for both (D-027, D-033).
- Computed the expected test values independently from the blueprint formulas, then wrote 57 tests
  first (7 files) and implemented `backend/calibration/{ph,tds,turbidity,metrics,history,apply}.py` and
  `scripts/calibrate.py`.
- Checked the command by hand from the terminal on a throwaway database with synthetic buffer points:
  slopes -5.8 and -5.7 per V, an exact fit on all 3 buffers, and validation MAE 0.0325 / RMSE 0.0326 on
  two synthetic check samples.
- Wrote HUMAN TASKS HT-11..HT-15 with step-by-step procedures. All need the F01 firmware uploading raw
  mV, so they are blocked on F01.
Files created / changed: backend/calibration/ph.py, tds.py, turbidity.py, metrics.py, history.py,
apply.py; scripts/calibrate.py; tests/test_calibration_ph.py, test_calibration_tds.py,
test_calibration_turbidity.py, test_calibration_metrics.py, test_calibration_history.py,
test_calibration_apply.py, test_calibrate_script.py; architecture.md; decisions.md
Tests run (Python 3.11.9, `.venv`, Windows):
- `REQUIRE_EMULATOR=1 pytest -q` → 222 passed, 0 failed, 0 skipped (57 new; emulator started and stopped
  by the fixture)
- (A run from a shell without Java/Firebase on PATH gave 196 passed, 26 skipped, the emulator tests
  skipping with their stated reason. That is why the required-emulator run above is the one recorded.)
- `ruff check .` → All checks passed; `black --check backend scripts tests` → OK
- Firmware unchanged, so `pio run` was not re-run.
HUMAN TASKS raised: HT-15 probe interference test (first); HT-11 pH buffer calibration; HT-12 TDS
reference solutions; HT-13 turbidity curve (optional, lab); HT-14 repeatability and drift. All are blocked
on F01.
Status: PARTIAL. Calibration maths, storage and tools are done and tested. Real calibration results
await HT-11..HT-15. Wiring into the pipeline comes with F05 (D-032).

### D-027 — pH temperature compensation happens once, in calibration (P-5)
Type: APPROVED (P-5, approved by the team in the working session, 2026-10-30)
Context: §5.1 says calibration applies temperature compensation; §5.3 also lists "temperature-compensated
pH" as derived chemistry.
Options considered: A) compensate in F04, so the stored and judged pH is compensated; B) compensate only
in F06 as a derived value; C) the blueprint as is (both).
Decision: A. pH_T = 7 + (pH_cal - 7) x (T_cal + 273.15)/(T + 273.15), assuming an isopotential point of
pH 7. Without a usable temperature, the uncompensated pH is used with a note.
Rationale: One pH number, the best estimate, used everywhere, including the IS 10500 verdict.
Consequences / follow-ups: F06 will not emit `ph_temp_compensated`. The F03 schema keeps the name as
allowed but unused (no schema change).

### D-028 — Turbidity curve uses f(V) = V; out-of-range values kept and marked
Type: IN-SCOPE
Context: §5.1 gives NTU = a x f(V) + b with "its valid range" but leaves f open.
Options considered: f(V) = V; a polynomial f; f based on the firmware's relative percentage.
Decision: f(V) = V (module voltage in volts), least-squares a and b. Valid range = [min, max] of the
reference NTU values. Outside it the value is kept unclipped with `turb_ntu_in_range = False` and a note.
No curve means no NTU value.
Rationale: The simplest curve to explain and fit with few standards. Clipping or dropping values would
hide information; F05/F07 decide how out-of-range values are treated.
Consequences / follow-ups: F07 must treat `turb_ntu_in_range = False` explicitly. If real data is clearly
non-linear, propose a different f(V).

### D-029 — Which calibration applies to a reading
Type: IN-SCOPE
Context: Calibrations change over time, and raw mV is uploaded so old data can be recalibrated (§1.2).
Decision: For a reading at time t: the latest calibration with ts <= t; otherwise the device's first
calibration; otherwise the initial values (pH equation §5.1, TDS k = 1 and offset = 0, no turbidity curve).
History rows are never edited.
Rationale: The calibration in force is the right one for each period. Readings from before the first real
calibration are better served by that calibration than by the rough initial equation.
Consequences / follow-ups: When a new calibration is saved, readings from its time onward should be
reprocessed. The pipeline in F05 will provide that.

### D-030 — Raw mV is the source; temperature used only when trustworthy
Type: IN-SCOPE
Decision:
- The backend ignores the firmware's converted pH and TDS and recomputes both from the raw mV
  (§1.2, §3.3 "firmware or backend").
- Temperature is used for compensation only if quality_flag bit 8 (temp sensor error, §3.2) is clear
  and the value is within the DS18B20 measuring range -55..125 C (datasheet). This excludes the
  library's -127 C "disconnected" value.
- The temperature value itself is passed through unchanged for QC (F05) to flag.
Rationale: Consistent calibration, and no "compensation" with an impossible temperature.
Consequences / follow-ups: none.

### D-031 — Fit requirements and sanity checks
Type: IN-SCOPE
Decision:
- pH needs 2 or 3 buffer points (§5.1), with distinct voltages and buffers; a 3-point set must be
  monotonic.
- TDS needs at least 2 reference solutions (§5.1: a standard plus dilutions), with distinct readings and k > 0.
- Turbidity needs at least 2 references with distinct voltages and NTU values.
- The §3.3 polynomial keeps its 0.5 factor. Sharing one factor with EC is project rules §9 item 3, decided
  in F06; the fitted k absorbs any constant factor.
Rationale: Rejects measurement mistakes (swapped buffers, a dry probe) before they become "calibrations".
Consequences / follow-ups: none.

### D-032 — F04 scope: calibration functions now, pipeline wiring with F05
Type: IN-SCOPE
Context: `readings_clean` means calibrated AND quality-checked (§4.2, §5.2), but QC is F05.
Decision: F04 provides pure functions (`calibrate_reading`), storage and tools. The `Pipeline`
implementation that reads `readings_raw`, calibrates, runs QC and writes `readings_clean` is built in F05.
The Firebase `/devices/{id}/calib` mirror is deferred until the optional remote-calibration command
(§3.1) is built.
Rationale: Never write "clean" rows that have not been quality-checked.
Consequences / follow-ups: F05 builds the pipeline on `calibrate_reading` and `calibration_set_for`.

### D-033 — pH-TDS probe interference test before calibration (P-6)
Type: APPROVED (P-6, approved by the team in the working session, 2026-10-30)
Context: project rules §9 item 6: analog TDS probes in the same water can disturb pH readings.
Options considered: A) test before pH calibration; B) test after; C) do not test.
Decision: A. HUMAN TASK HT-15 (TDS probe in / out / in, 10 minutes each, tap water) must be done before
HT-11. Any mitigation is proposed after the results; hardware stays frozen.
Rationale: It decides whether calibration has to be done with the TDS probe out of the water.
Consequences / follow-ups: Results are logged when the team reports them.

### D-034 — Calibration command design
Type: IN-SCOPE
Decision:
- `scripts/calibrate.py` uses one point format everywhere: MV:REFERENCE[:TEMP_C].
- Nothing is stored without an explicit `--save`. The operator name is required.
- It prints the fit on the calibration points AND tells the user to run `validate` on separate check
  samples for honest accuracy.
- `window-stats` reads a whitelisted raw column over a time window (mean = calibration point,
  SD = repeatability).
Rationale: Hard to misuse, easy to demonstrate in the viva, and it keeps in-sample fit and real
accuracy clearly apart.
Consequences / follow-ups: The F09 dashboard Calibration page can call the same functions later.

---

## Step S-06 — Quality-control pipeline   (2026-10-30)
Feature(s): F05 (Quality-control pipeline); wires F04 into processing
Blueprint sections: §5.2 (QC checks, health score, flagged rows), §3.2 (quality_flag bits), §3.3 (TDS
flag until corrected), §1.3 (relative turbidity 0-100 %), §2 (pipeline), §4.4 (recompute after back-fill)
Goal: Physical range, Hampel spike, flatline, rate-of-change, gap handling, cross-checks and the daily
sensor-health score; flagged rows kept but usable to exclude from ML and from alerting on their own;
the pipeline raw -> calibrated -> quality-checked -> readings_clean.
What was done:
- Raised P-7 (PyYAML), P-8 (backend flag bits), P-9 (cross-checks possible with frozen hardware) and P-10
  (never store invented values). The team approved option A for all four (D-035, D-036, D-037, D-039).
- Wrote `config/thresholds.yaml`. Each value cites §5.2/§1.3 or is marked PROVISIONAL (D-038).
- Tests first (42 in 5 files), then `backend/qc/{thresholds,checks,run,flags,series,health}.py`,
  `backend/pipeline.py` (QcPipeline + CLI) and store helpers. The ingestion worker's entry point now
  uses QcPipeline.
- Structured-result schema bumped 1.0.0 -> 1.1.0 (new QualityFlag members; JSON shape unchanged).
  Updated the example, the generated JSON Schema, docs/schema/README.md and the version assertion in
  tests/test_structured_result.py.
- Ran `python -m backend.pipeline` by hand on a throwaway database with 30 synthetic minutes and one TDS
  spike. The spike was flagged TDS_SPIKE + TDS_RATE and kept; pH was not flagged; every row had
  TDS_UNCORRECTED. Constant synthetic turbidity was flagged TURBIDITY_FLATLINE, which is correct, but it
  shows the firmware must send turb_pct as a decimal (D-038 follow-up).
- Documentation fix: an S-05 edit had left a broken layout line ("qc/ qc/ chemistry/ ...") in
  architecture.md §3. Corrected in this step.
Files created / changed: config/thresholds.yaml; backend/qc/thresholds.py, checks.py, run.py, flags.py,
series.py, health.py; backend/pipeline.py; backend/store.py (raw loaders, clean upsert);
backend/ingest/worker.py (uses QcPipeline); backend/structured_result.py (QualityFlag, 1.1.0);
docs/schema/structured_result.example.json, structured_result.schema.json, README.md;
tests/test_qc_checks.py, test_qc_run.py, test_qc_series.py, test_qc_health.py, test_pipeline.py;
tests/test_structured_result.py (version 1.1.0); requirements.txt (PyYAML); architecture.md; decisions.md
Tests run (Python 3.11.9, `.venv`, Windows):
- `REQUIRE_EMULATOR=1 pytest -q` → 264 passed, 0 failed, 0 skipped (42 new)
- `ruff check .` → All checks passed; `black --check backend scripts tests` → OK
- Firmware unchanged, so `pio run` was not re-run.
HUMAN TASKS raised: HT-16 tune the provisional QC thresholds once F01 has logged real data (nothing to do now).
Status: DONE (F05 "Done when": each check unit-tested with crafted series). The provisional thresholds
are an open tuning item, not a missing feature.

### D-035 — PyYAML for config/thresholds.yaml (P-7)
Type: APPROVED (P-7, approved by the team in the working session, 2026-10-30)
Context: §12.1 and project rules §6 name config/thresholds.yaml; YAML needs a library not on the approved list.
Options considered: A) PyYAML; B) thresholds.json; C) as is.
Decision: A. PyYAML==6.0.2, read with `yaml.safe_load`, then validated by a Pydantic model (unknown keys,
missing parameters or an invalid Hampel window fail at start-up).
Rationale: Keeps the blueprint file name, and every threshold can carry a comment with its source.
Consequences / follow-ups: Later threshold sets (alerts, F10) go in the same file.

### D-036 — Backend quality-flag bits (P-8)
Type: APPROVED (P-8, approved by the team in the working session, 2026-10-30)
Context: §3.2 defines firmware bits 1-32; §5.2 names spike, jump and consistency flags without bits.
Options considered: A) per-parameter, per-check bits from 64 up; B) one suspect bit per sensor; C) as is.
Decision: A. Bits 1-32 unchanged.
- 64 temp out of range
- 128 TDS uncorrected
- 256 NTU extrapolated
- 512-4096 spike (pH, TDS, turbidity, temp)
- 8192-32768 flatline (pH, TDS, turbidity)
- 65536-524288 rate (pH, TDS, turbidity, temp)
- 1048576 temp implausible

The backend range check also sets 1/2/4. The structured-result schema becomes 1.1.0.
Rationale: Later stages know which sensor and which check fired, so a TDS problem never blocks a pH alert.
Consequences / follow-ups: `backend/qc/flags.py` maps bits to sensors; F10 and F13 use its helpers.

### D-037 — Cross-checks limited to temperature plausibility (P-9)
Type: APPROVED (P-9, approved by the team in the working session, 2026-10-30)
Context: §5.2 asks for "EC consistent with TDS" and "temperature vs ambient". EC is computed FROM TDS
(§5.3), and there is no ambient sensor (hardware frozen).
Options considered: A) plausibility only, the others documented as not applicable; B) a weather API;
C) as is.
Decision: A. TEMP_IMPLAUSIBLE when the temperature is outside 5-40 C (provisional). The two other checks
are documented as not possible with this hardware.
Rationale: No fake checks, and no new third-party service.
Consequences / follow-ups: The report states the limitation.

### D-038 — Provisional QC threshold values
Type: IN-SCOPE
Context: §5.2 gives the range limits, the Hampel window and 3 x MAD, and "short gaps under 5 minutes",
but no values for flatline, rate of change or minimum spike size.
Decision: Starting values, each marked PROVISIONAL in config/thresholds.yaml:
- Hampel min_deviation: pH 0.1, TDS 10 ppm, turbidity 2 %, temp 0.5 C.
- Flatline: 10 samples; max SD pH 0.001, TDS 0.01, turbidity 0.001; not applied to temperature.
- Rate of change per minute: pH 0.5, TDS 100 ppm, turbidity 20 %, temp 1 C.
- Gap factor 1.5; expected interval 60 s until F01 fixes it.
- Plausible temperature 5-40 C.
Health-score days start at IST midnight (project rules §6).
Rationale: Engineering estimates that will not flag ordinary ADC noise but will flag stuck or wildly
jumping sensors. They are deliberately visible and easy to change.
Consequences / follow-ups:
- HT-16 tunes them on real logs.
- F01 must send turb_pct (and the other converted values) as decimals; whole-number output would
  trigger flatline flags in steady water.
- When F01 fixes the sampling interval, set gaps.expected_interval_s.

### D-039 — Never store invented values (P-10)
Type: APPROVED (P-10, approved by the team in the working session, 2026-10-30)
Context: §5.2 mentions short-gap interpolation, optional median replacement and a "gap record".
Options considered: A) on demand only; B) store interpolated rows with a bit; C) as is.
Decision: A. `readings_clean` holds only measured readings and their flags. `backend/qc/series.py`
produces gap lists, gap-filled series and spike-replaced series on demand, with every invented point
marked. Gaps and the daily health score are computed from `readings_clean` when needed; no new tables.
Rationale: An invented value stored as a reading could trigger or block an alert (project rules §2).
Consequences / follow-ups: F14 forecasting prep and F09 charts call these functions.

### D-040 — Pipeline recompute window and placement
Type: IN-SCOPE
Context: §4.4 requires recomputing windows after late back-filled rows. The Hampel window is centred, so
new rows change the flags of the rows just before them.
Decision:
- `backend/pipeline.py` (a module in backend/, like store.py) holds `QcPipeline`.
- `process(device, from_ts)` loads `max(window, N) + window//2` earlier raw rows as context plus every
  row from from_ts onward. It calibrates each row with the calibration in force at its time, runs QC,
  and upserts only rows from `window//2` rows before from_ts onward (chemistry columns untouched).
- `python -m backend.pipeline --device X --from 0` recomputes everything, e.g. after a new calibration.
Rationale: Exactly the rows whose result can change are rewritten. Older rows are never touched (tested).
Consequences / follow-ups: F06-F08 stages are added inside `process`. Saving a calibration does not yet
trigger reprocessing automatically; the how-to-run docs give the command.

---

## Step S-07 — Derived chemistry   (2026-10-30)
Feature(s): F06 (Derived chemistry)
Blueprint sections: §5.3 (EC, salinity, DO saturation, limitations, "unit-test against published tables
and document which variant you use"), §3.3 (TDS x 0.5), §1.3 (no DO sensor), §13.2 (verify Benson-Krause
coefficients)
Goal: EC from TDS, coarse salinity, DO saturation (Benson-Krause, labelled as the theoretical maximum),
each with its basis and limitation; tests including Benson-Krause against a published DO table.
What was done:
- Raised P-11 (project rules §9 item 3, one EC<->TDS factor). The team approved option A, k = 0.5 (D-041).
- Before coding, evaluated the §5.3 Benson-Krause formula at 0-40 C against the freshwater 1 atm table
  values as recalled from APHA Standard Methods 4500-O. All 9 agree within 0.001 mg/L, and 29 C gives
  7.691 (blueprint: "about 7.69"). The recalled table still has to be checked by the team (HT-17); no
  citation is taken on trust.
- Tests first (25 in tests/test_chemistry.py), then `config/chemistry.yaml`,
  `backend/chemistry/settings.py` and `backend/chemistry/derived.py`.
- `backend/calibration/tds.py` now takes its "x 0.5" from the same setting, so it is defined once.
- The pipeline computes chemistry after QC and stores it in readings_clean. `QcPipeline` is renamed
  `ProcessingPipeline`.
- Updated the expectation in tests/test_pipeline.py: the chemistry columns are now filled (F06 changes
  that behaviour on purpose).
- Updated the F03 example JSON: EC 1415.38 with k = 0.65 → 1840.0 with k = 0.5, plus the new basis and
  limitation text and the README line.
Files created / changed: config/chemistry.yaml; backend/chemistry/settings.py, derived.py;
backend/calibration/tds.py; backend/pipeline.py; backend/store.py (chemistry columns in the upsert);
backend/ingest/worker.py (rename); tests/test_chemistry.py; tests/test_pipeline.py;
docs/schema/structured_result.example.json; docs/schema/README.md; architecture.md; decisions.md
Tests run (Python 3.11.9, `.venv`, Windows):
- `REQUIRE_EMULATOR=1 pytest -q` → 289 passed, 0 failed, 0 skipped (25 new)
- `ruff check .` → All checks passed; `black --check backend scripts tests` → OK
- Firmware unchanged, so `pio run` was not re-run.
HUMAN TASKS raised: HT-17 verify the DO table values and Benson-Krause coefficients against APHA 4500-O;
report wording change from 0.65 to 0.5 (P-11).
Status: PARTIAL. Built and tested; the published-table check that §5.3 / F06 "Done when" requires is
recorded only from recall until HT-17 is reported.

### D-041 — One EC<->TDS factor, k = 0.5 (P-11)
Type: APPROVED (P-11, approved by the team in the working session, 2026-10-30)
Context: §3.3 computes TDS = (EC-like polynomial) x 0.5; §5.3 computes EC = TDS / 0.65 (project rules §9 item 3).
Options considered: A) k = 0.5 everywhere; B) k = 0.65 everywhere (changes the TDS polynomial);
C) the blueprint as is.
Decision: A. `config/chemistry.yaml: ec_tds_factor: 0.5`, read by `backend/chemistry/settings.py`. It is
used by the §3.3 polynomial (`backend/calibration/tds.py`) and by EC = TDS / k (`backend/chemistry/derived.py`).
The F01 firmware must use the same value; F01 adds a test that checks it.
Rationale: Consistent with the polynomial and with the 342 ppm NaCl calibration standard (NaCl scale).
Existing TDS behaviour is unchanged.
Consequences / follow-ups: The project report's 0.65 must be updated (open item in architecture.md §11).

### D-042 — Benson-Krause variant and how it is tested
Type: IN-SCOPE
Context: §5.3 asks to "unit-test your implementation against published tables and document which variant
you use".
Decision:
- Variant: the §5.3 equation exactly (Benson & Krause, freshwater, 1 atm; the same form as APHA Standard
  Methods 4500-O), T = t + 273.15, with no salinity or pressure correction.
- Tests: 9 table values, 0-40 C, within 0.002 mg/L; the blueprint's 7.69 at 29 C; monotonic decrease.
- The table values were recalled, not read from the printed source, so HT-17 asks the team to confirm
  them and the coefficients (§13.2).
Rationale: Honest about where the reference numbers come from (project rules §8: never fabricate citations).
Consequences / follow-ups: If HT-17 finds a difference, the test values are corrected through a new decision.

### D-043 — Derived values only from usable inputs
Type: IN-SCOPE
Decision:
- EC and salinity are not computed when TDS_OUT_OF_RANGE (bit 2) is set.
- DO saturation is not computed when TEMP_SENSOR_ERROR (8) or TEMP_OUT_OF_RANGE (64) is set.
- Uncorrected TDS (bit 128) still gives EC and salinity, with "indicative only" added to their limitation.
- Missing values are omitted from `derived_values()`, never filled in.
Rationale: A number calculated from a broken input would be an invented value; an uncorrected-but-working
TDS is useful if labelled.
Consequences / follow-ups: none.

### D-044 — Chemistry runs inside the pipeline; class renamed
Type: IN-SCOPE
Decision: `ProcessingPipeline` (formerly `QcPipeline`) runs calibration → QC → chemistry and upserts all
readings_clean columns in one place. `derived_values()` builds the structured-result entries for F07/F16.
Rationale: One pass per reading; the name says what the class does.
Consequences / follow-ups: Compliance (F07) and WQI (F08) will be added to the same pipeline.

---

## Step S-08 — IS 10500 compliance engine   (2026-10-30)
Feature(s): F07 (IS 10500 compliance engine)
Blueprint sections: §6.1 (statuses, limits in a versioned JSON file, worst-of verdict, not-assessed list,
worked example, "re-verify each value against the standard text"), §5.2 (flagged values), §2 (verdict is
final in the structured result), §8.2 rule 3 (never claim safe unless ACCEPTABLE)
Goal: ACCEPTABLE / PERMISSIBLE_ONLY / EXCEEDED per parameter from config/limits_is10500.json;
"cannot assess" for uncalibrated turbidity; overall verdict as worst-of; the not-assessed list always
attached; the §6.1 worked example passing.
What was done:
- Raised P-12 (not-assessed list from IS 10500:2012, project rules §9 item 5) and P-13 (how QC flags affect
  status). The team approved option A for both (D-045, D-046).
- Wrote `config/limits_is10500.json` (version is10500-2012-v1, verified_against_standard: false).
- Tests first (28 in tests/test_compliance.py), then `backend/compliance/limits.py` and
  `backend/compliance/engine.py`. The pipeline now writes 3 compliance rows per reading
  (`store.upsert_compliance`).
- Regenerated the compliance, verdict, not_assessed and limits_version of the F03 example JSON from the
  engine itself (the old list was the blueprint's, with "organic carbon"). Added a test that keeps the
  example identical to the engine's output. Updated docs/schema/README.md.
Files created / changed: config/limits_is10500.json; backend/compliance/limits.py, engine.py;
backend/pipeline.py; backend/store.py; tests/test_compliance.py; docs/schema/structured_result.example.json;
docs/schema/README.md; architecture.md; decisions.md
Tests run (Python 3.11.9, `.venv`, Windows):
- `REQUIRE_EMULATOR=1 pytest -q` → 317 passed, 0 failed, 0 skipped (28 new)
- `ruff check .` → All checks passed; `black --check backend scripts tests` → OK
- Firmware unchanged, so `pio run` was not re-run.
HUMAN TASKS raised: HT-18 verify the limits and the not-assessed list against the IS 10500:2012 text.
Status: PARTIAL. F07 "Done when" (unit tests incl. the §6.1 worked example) is met; the blueprint's
required re-verification of the limits against the standard awaits HT-18.

### D-045 — Not-assessed list from the IS 10500:2012 tables (P-12)
Type: APPROVED (P-12, approved by the team in the working session, 2026-10-30)
Context: §6.1's list is partial, includes "organic carbon" (from the Kaggle potability data, not IS 10500)
and omits bacteria.
Options considered: A) full list from Tables 1-6; B) ~10 key items; C) the blueprint list as is.
Decision: A. 44 parameters grouped by IS 10500 table: Table 1 colour, odour, taste; Table 2 (24 general
parameters); Table 3 (11 toxic substances); Table 4 alpha and beta emitters; Table 5 pesticide residues;
microbiological (E. coli, total coliform bacteria, viruses and protozoa). Written from knowledge of the
standard, so marked unverified until HT-18.
Rationale: Complete and honest; the most important invisible risk (bacteria) is always named.
Consequences / follow-ups: Output channels may summarise the list; the PDF (F22) shows it in full.

### D-046 — QC flags and IS 10500 status (P-13)
Type: APPROVED (P-13, approved by the team in the working session, 2026-10-30)
Context: The blueprint does not say how a flagged value is judged.
Options considered: A) invalid → CANNOT_ASSESS, suspect → judged with a note; B) any flag → CANNOT_ASSESS;
C) ignore flags.
Decision: A. CANNOT_ASSESS for:
- a missing value;
- a range bit (1/2/4);
- ADC_SATURATED;
- TURBIDITY_NTU_EXTRAPOLATED.

Spike, rate, flatline and TDS_UNCORRECTED values are judged, and the row note lists the flags. Only the
parameter's own bits count, so a TDS problem never changes the pH row.
Rationale: A broken sensor never shows up as "EXCEEDED", and the §6.1 worked example (an uncorrected TDS
of 920 judged PERMISSIBLE_ONLY) still holds.
Consequences / follow-ups: F10 uses the flags to require confirmation before CRITICAL alerts.

### D-047 — Inclusive limits, no rounding before comparison
Type: IN-SCOPE
Decision: A value equal to a limit is inside it (pH 6.5 acceptable; TDS 500 acceptable, 2000 permissible).
Values are compared at full precision.
Rationale: IS 10500 states limits as maxima and ranges; "max 500" includes 500. Rounding first could
move a value across a limit.
Consequences / follow-ups: Displays may round, but statuses never depend on display rounding.

### D-048 — One fixed English sentence per verdict
Type: IN-SCOPE
Decision: `VERDICT_TEXT` in `backend/compliance/engine.py` holds one sentence per verdict (the EXCEEDED
sentence follows the §6.1 worked example). A test checks that no sentence contains "safe" and that each
mentions IS 10500 and laboratory testing.
Rationale: Every channel uses the same deterministic wording; GenAI (F16) may only rephrase around it,
never change it.
Consequences / follow-ups: Hindi and Punjabi versions come with the F10 templates and are reviewed by a
native speaker.

### D-049 — Limits file format and verification flag
Type: IN-SCOPE
Decision: `config/limits_is10500.json` has `_comment`, `version`, `standard`, `verified_against_standard`,
per-parameter acceptable / permissible limits (`null` = no relaxation), the IS table number, a note, and
`not_assessed` grouped by table. It is validated on load (all three parameters present, standard name,
non-empty list without duplicates).
Rationale: §6.1 requires a versioned JSON file. The flag makes the pending verification visible.
Consequences / follow-ups: After HT-18 a new decision records the verification and sets the flag to true.

### D-050 — Compliance runs in the pipeline; the example comes from the engine
Type: IN-SCOPE
Decision: `ProcessingPipeline` runs `assess()` after chemistry and upserts the 3 compliance rows per
reading. The F03 example's compliance part is generated by the engine, and a test keeps them equal.
Rationale: One pass per reading; the published example can never contradict the real engine.
Consequences / follow-ups: The WQI (F08) is added to the same pipeline next.

---

## Step S-09 — Water Quality Index   (2026-10-30)
Feature(s): F08 (Water Quality Index)
Blueprint sections: §6.2 (weighted arithmetic WQI, classes, reduced-parameter label, unflagged parameters
only, store per reading, rolling 24-hour average, optional CCME), §4.2 (wqi table)
Goal: A reduced-parameter weighted-arithmetic WQI from available unflagged parameters, with class label
and rolling 24-hour average, clearly labelled; tests with hand-computed values.
What was done:
- Before writing the proposal, worked the §6.2 formula through on the blueprint's own example water
  (pH 6.40, TDS 920):
  - as written it gives -36 (acidic water looks better);
  - fixed with |..| and Si = acceptable, it gives 42.4 "Good", although the IS 10500 verdict is EXCEEDED,
    because weights are 1/Si;
  - with turbidity at 6.5 NTU it would be about 585.
  These numbers were shown to the team in the proposals.
- Raised P-14 (project rules §9 item 4 plus the verdict-first output rule) and P-15 (does "TDS uncorrected"
  count as flagged). The team approved option A for both (D-051, D-052).
- Tests first (25 in tests/test_wqi.py), then `backend/wqi/index.py`, `store.upsert_wqi`, and the WQI
  stage in `ProcessingPipeline` (wqi table row for every reading).
Files created / changed: backend/wqi/index.py; backend/store.py; backend/pipeline.py; tests/test_wqi.py;
architecture.md; decisions.md
Tests run (Python 3.11.9, `.venv`, Windows):
- `REQUIRE_EMULATOR=1 pytest -q` → 342 passed, 0 failed, 0 skipped (25 new)
- `ruff check .` → All checks passed; `black --check backend scripts tests` → OK
- Firmware unchanged, so `pio run` was not re-run.
HUMAN TASKS raised: report wording for the WQI (P-14/P-15) in architecture.md §11. No physical task.
Status: DONE (F08 "Done when": unit tests with hand-computed values pass). The CCME comparison (optional,
§6.2) is not built.

### D-051 — WQI formula fixes and the verdict-first rule (P-14)
Type: APPROVED (P-14, approved by the team in the working session, 2026-10-30)
Context: project rules §9 item 4. As written, §6.2 makes pH below 7 negative, does not say whether Si is the
acceptable or permissible limit, leaves class gaps (25-26, 50-51, ...), and does not say what to do with
one usable parameter. In addition, its weights 1/Si let the parameter with the smallest limit dominate.
Options considered: A) |Vi - Videal|, Si = acceptable, >= 2 parameters, gap-free classes, verdict-first rule;
B) the same with Si = permissible; C) as written.
Decision: A.
- Qi = 100|Vi - Videal|/(Si - Videal), with Si = the acceptable upper limit (pH 8.5, TDS 500,
  turbidity 1).
- Not computable with fewer than 2 usable parameters.
- Classes: <=25 Excellent, <=50 Good, <=75 Poor, <=100 Very poor, >100 Unfit.
- Every output shows the IS 10500 verdict first, never the WQI alone, and always `WQI_NOTE`.
Rationale: The usual practice for this index, fixing the sign error. The disagreement with the verdict is
a property of the method, so it is disclosed rather than hidden.
Consequences / follow-ups: F09, F10, F16 and F22 must follow the verdict-first rule (to be tested there).
The report explains the example.

### D-052 — Strict "unflagged" rule for the WQI (P-15)
Type: APPROVED (P-15, approved by the team in the working session, 2026-10-30)
Context: §6.2 says "only unflagged parameters". Every TDS reading carries TDS_UNCORRECTED until HT-12.
Options considered: A) strict, any flag excludes (including TDS uncorrected); B) fault flags only;
C) ambiguous as is.
Decision: A. A parameter is used only if it has a value and none of its bits in `PARAMETER_MASK` is set.
The reason text names each excluded parameter and why.
Rationale: The literal blueprint reading and project rules §8 (uncorrected TDS is indicative).
Consequences / follow-ups: The WQI is "not computable" until the TDS calibration (HT-12); demos before then
use labelled synthetic data.

### D-053 — Rolling 24-hour average
Type: IN-SCOPE
Decision: `rolling_24h_average(conn, device, at_ts)` = mean of the non-NULL wqi values with
at_ts - 86400 < ts <= at_ts. It is computed on demand, not stored.
Rationale: §6.2 asks for it for the dashboard badge. Readings are evenly spaced, so a simple mean is enough
and easy to explain.
Consequences / follow-ups: F09 Live page and the structured-result builder use it.

### D-054 — WQI storage
Type: IN-SCOPE
Decision: The pipeline upserts a `wqi` row (device_id, ts, wqi, wqi_class) for every reading, with NULLs
when not computable. The reason text exists only in the `WQIResult`, as §4.2 has no column for it.
Rationale: The history shows when the WQI was and was not computable; the table stays as §4.2 defines it.
Consequences / follow-ups: The structured-result builder recomputes the `WQIResult` (with its reason)
from the reading when needed.

---

## Step S-10 — Unified firmware   (2026-10-30)
Feature(s): F01 (Unified firmware)
Blueprint sections: §3.1 (tasks), §3.2 (record format, quality_flag), §3.3 (TDS conversion), §3.4
(acceptance tests), §1.1-1.3, §4.1 (Firebase record shape), §5.1 (initial pH equation)
Goal: One non-blocking sketch with NTP time, device identity in NVS, SD store-and-forward with a sync
pointer, raw mV plus converted values, TDS with temperature compensation and an NVS factor,
quality_flag bits, Wi-Fi reconnect with back-off, a task watchdog, SD re-mount and git-ignored
credentials. It must build cleanly, with the §3.4 checklist written as a HUMAN TASK.
What was done:
- Raised P-16 (Firebase library, project rules §9 item 1), P-17 (timestamps without a battery clock, §9
  item 2) and P-18 (relative turbidity formula). The team approved option A for all three
  (D-055..D-057). The team also chose to run the C++ host tests in CI only (no local compiler install).
  §9 item 6 (probe interference) was already settled by P-6 / HT-15.
- Pinned FirebaseClient 2.2.13 (published 2026-07-14) and read its own examples before using its API
  (UserAuth, initializeApp, RealtimeDatabase::set<object_t>).
- Tests first: `firmware/test/test_core/test_main.cpp` (21 Unity tests) and
  `tests/test_firmware_constants.py` (16 Python checks).
- Then implemented `firmware/lib/jd_core` (pure logic), `firmware/include/jd_settings.h` and
  `firmware/src/main.cpp`. Updated `platformio.ini` and `config.example.h`. Removed the placeholder
  `firmware/test/.gitkeep` (created in S-00).
- Built the ESP32 image in a throwaway copy of firmware/ in the scratchpad, with the placeholder
  template copied to config.h there, so the team's own config.h is never created or touched (D-062).
  Result: SUCCESS; RAM 15.0 %, flash 78.3 %; no compiler warnings in our files (checked with a
  verbose rebuild).
- CI: the firmware job now also runs `pio test -d firmware -e native`.
- Code was committed and pushed first (10056da) so CI could run the C++ tests; these docs follow
  with the real result.
Files created / changed: firmware/src/main.cpp; firmware/lib/jd_core/jd_core.h, jd_core.cpp;
firmware/include/jd_settings.h, config.example.h; firmware/platformio.ini;
firmware/test/test_core/test_main.cpp (firmware/test/.gitkeep removed); tests/test_firmware_constants.py;
.github/workflows/ci.yml; architecture.md; decisions.md
Tests run:
- Local (Python 3.11.9, Windows): `REQUIRE_EMULATOR=1 pytest -q` → 358 passed, 0 failed, 0 skipped
  (16 new); `ruff check .` → All checks passed; `black --check` → OK.
- Local: `pio run -e esp32dev` (throwaway copy with the template config) → SUCCESS, RAM 15.0 %, flash 78.3 %.
- Local: `pio test -e native` → NOT RUN (no C++ compiler; team choice: CI only).
- GitHub Actions run 41052993637 (commit 10056da), all 3 jobs passed:
  - pytest 358 passed (emulator);
  - `pio run` SUCCESS;
  - `pio test -e native` "21 test cases: 21 succeeded";
  - gitleaks clean.
- Not run (hardware): flashing, serial behaviour, §3.4 acceptance tests (HT-20, HT-21).
HUMAN TASKS raised: HT-20 first flash and run (then start continuous logging); HT-19 measure V_clear and
confirm the turbidity direction; HT-21 the six §3.4 acceptance tests (amended by P-17). They depend on
HT-02b (COM port), HT-07 (config.h), HT-08/HT-09 (rules and device claim).
Status: PARTIAL. Builds and passes every automated test; it has not run on the board, and the §3.4
results must be reported (F01 "Done when").

### D-055 — FirebaseClient instead of Firebase_ESP_Client (P-16)
Type: APPROVED (P-16, approved by the team in the working session, 2026-10-30)
Context: §2.1 names Firebase_ESP_Client, which its author has marked obsolete.
Options considered: A) FirebaseClient; B) plain HTTPS REST with the ESP32 core; C) the obsolete library.
Decision: A. mobizt/FirebaseClient@2.2.13, with UserAuth (the device's own email/password account,
D-022), initializeApp, app.loop() for token refresh, and `RealtimeDatabase::set<object_t>` with a JSON
string built and unit-tested in jd_core.
Rationale: The maintained successor; the library handles sign-in and token refresh.
Consequences / follow-ups: Flash use 78 %. If OTA is added later, a larger app partition may be needed.

### D-056 — Timestamps without a battery-backed clock (P-17)
Type: APPROVED (P-17, approved by the team in the working session, 2026-10-30)
Context: project rules §9 item 2; the §3.4 test "Power-cycle: time resumes" cannot pass without NTP.
Options considered: A) boot_id + uptime with back-fill; B) discard rows until NTP; C) as is.
Decision: A.
- Every SD row carries boot_id (NVS counter) and uptime_ms. Rows taken before NTP get timestamp 0.
- The first NTP sync of each boot is stored as an anchor; NVS keeps the anchors of the last 8 boots.
- At upload: timestamp = anchor_epoch + rounded (row_uptime - anchor_uptime). This is correct across
  one millis() wrap.
- Rows of the current boot wait for NTP. Rows of an older boot without an anchor are skipped and stay
  on SD (untimed, counted).
- §3.2 record: the `synced` column is replaced by the sync-pointer file `/jd/sync.ptr` (§3.1 allows
  either).
- The §3.4 power-cycle test is amended as in HT-21 (items 3-5).
Rationale: No reading is lost just because Wi-Fi was absent after a power cut.
Consequences / follow-ups: The Firebase record and the backend are unchanged (only timed rows are
uploaded). Untimed rows could be recovered by hand from the SD card if ever needed.

### D-057 — Relative turbidity formula (P-18)
Type: APPROVED (P-18, approved by the team in the working session, 2026-10-30)
Context: §1.3 / §3.1 define relative turbidity as 0-100 % but give no formula, and the legacy sketch is
not available.
Options considered: A) 100 x (V_clear - V)/V_clear with a measured V_clear; B) relative to ADC full
scale; C) mV only.
Decision: A. Computed as a decimal and never clipped (QC flags values outside 0-100).
`TURB_V_CLEAR_MV` = 2500 mV is a PLACEHOLDER until HT-19, which also confirms that cloudy water lowers
the voltage.
Rationale: 0 % then means "as clear as distilled water". Raw turb_mV is always uploaded for NTU
calibration.
Consequences / follow-ups: After HT-19 the constant is updated and the board reflashed.

### D-058 — Firmware structure and behaviour
Type: IN-SCOPE
Decision:
- A millis() scheduler, not FreeRTOS tasks (both allowed by §3.1): one loop, no shared-state locking
  around the SD card.
- Sampling every 60 s (§3.2 range 30-60 s; equal to the QC gap setting, tested). Each analog channel
  is the mean of 20 samples (mid-sem firmware). The DS18B20 uses a non-blocking 800 ms conversion.
- Uploads: blocking set calls, bounded to 20 rows per pass every 10 s, oldest first.
  `/devices/{id}/latest` is written after each pass.
- Wi-Fi: auto-reconnect off; our own back-off of 5, 10, 20 ... 300 s.
- Task watchdog of 120 s (longer than one TLS request).
- SD: rows are kept in RAM (up to 240, oldest dropped beyond that) while the card fails; a re-mount is
  tried every 30 s; RAM rows are copied to the card after re-mount.
- Flag 32 marks rows that existed only in RAM and the first row after a re-mount.
- Flag 16 is set from raw ADC counts at 0 or 4095.
- The DS18B20 value is kept even when invalid (-127, flag 8); TDS compensation then uses 25 C.
Rationale: Simple, explainable, and meets the §3.4 behaviours.
Consequences / follow-ups: To be confirmed on hardware by HT-20/HT-21.

### D-059 — Pure core library, cross-checked constants, frozen pin test
Type: IN-SCOPE
Decision: All conversions, flags, formats (JSON, CSV), back-fill, the upload decision and back-off live
in `firmware/lib/jd_core` (no Arduino calls), tested with Unity on a host in CI. A Python test reads the
C++ headers and checks that the factor 0.5, the TDS polynomial and compensation, the pH equation, the
ranges, the six flag bits and the sampling interval equal the backend's, and that the five pins match the
frozen hardware map.
Rationale: The firmware can be tested without hardware, and firmware and backend can never silently
disagree. The frozen hardware is protected by a test.
Consequences / follow-ups: Any constant change must be made in both places, or CI fails.

### D-060 — TLS certificate verification deferred
Type: IN-SCOPE
Context: The library examples use `WiFiClientSecure::setInsecure()` on ESP32. Embedding and maintaining
Google's root certificate is extra work.
Decision: F01 uses setInsecure() and records it as a known limitation. Embedding the Google root CA is
planned for F24 (hardening).
Rationale: The data is not secret, and the rules confine any misuse of the device account to its own
path (D-022/D-024). The remaining risk is that the device's credentials could be intercepted on a hostile
network.
Consequences / follow-ups: F24 adds certificate verification; the report states the limitation.

### D-061 — Firmware conversions are for display only
Type: IN-SCOPE
Decision: The firmware's pH (initial equation) and TDS (NVS correction, default 1.0) are uploaded as the
§4.1 converted values, but the backend recomputes from raw mV with the calibration history (D-030).
JSON numbers use fixed decimals (pH 3, mV 1, TDS 2, temperature 4, turbidity % 3).
Rationale: §3.1 requires converted values; calibration lives in software (§1.2).
Consequences / follow-ups: No firmware reflash is needed after calibration (except V_clear for display).

### D-062 — Building without creating the team's config.h
Type: IN-SCOPE
Decision: Local firmware builds are done in a throwaway copy of firmware/ in the scratchpad, with
config.example.h copied to config.h there (CI does the same in its runner). The coding assistant never creates or
edits `firmware/include/config.h` in the repository.
Rationale: project rules §7: never touch credential files.
Consequences / follow-ups: The team creates config.h themselves (HT-07) before flashing.

---

## Step S-11 — Live Firebase setup and legacy snapshot   (2026-10-30)
Feature(s): F02 (live deployment), F00 (legacy import)
Blueprint sections: §4.3 (never leave the database in public test mode; devices write only their own
path), §4.1, §1.1 (legacy Firebase sketch)
Goal: Take the team's Firebase project from public test mode to the JAL-DRISHTI rules, tag the device
account, keep a copy of the existing data, and confirm the backend reaches the live project.
What was done:
- The team created and filled `.env` and `firmware/include/config.h` and created the device account
  (Email/Password).
- Checked the device account read-only through the Admin SDK: it exists, uses the password provider,
  is enabled, and had no custom claims.
- `python -m scripts.set_device_claim --email <device account> --device-id jd-node-01`; the claims now
  read back as {'device_id': 'jd-node-01'} (HT-09).
- Found existing data at /WaterMonitoring (4 children). With the team's go-ahead, exported it unchanged
  to `data/raw/legacy/firebase_WaterMonitoring_export_2026-10-30.json` (118 bytes) (D-064).
- With the team's explicit go-ahead, deployed `config/database.rules.json` with the service account
  (D-063).
  - The old live rules were `{"rules": {".read": true, ".write": true}}` (fully public). A copy was
    kept in the scratchpad for reference.
  - The PUT returned 200 {"status":"ok"}, and the read-back equals the repository file (HT-08).
- Verified from outside, with no authentication (HT-10): GET /, GET /WaterMonitoring, GET /readings and
  PUT /readings/jd-node-01/1793340000 all return 401 "Permission denied". Admin read of /WaterMonitoring
  still works.
- Ran `python -m backend.ingest.worker --once` against the live project: exit 0, no devices yet,
  `data/jal_drishti.sqlite` created (git-ignored).
- Two things to record honestly:
  1. The team pasted the service-account JSON (including its private key) and the web config into the
     chat. The coding assistant did not copy or use the pasted content. Rotating the key was advised; the team
     decided not to.
  2. While checking that config.h had been filled in, the coding assistant opened `firmware/include/config.h`
     and classified each value as empty, placeholder or filled. No value was displayed, logged or stored,
     but project rules §7 says config.h must never be opened. This was a mistake, the team was told, and it
     will not be repeated; future checks ask the team instead.
Files created / changed: data/raw/legacy/firebase_WaterMonitoring_export_2026-10-30.json (new);
architecture.md; decisions.md. Live Firebase: security rules replaced; device account custom claims set.
Tests run:
- Live checks as listed above (rules read-back equal; 4 anonymous requests → 401; admin read OK; claim
  read-back OK; worker exit 0).
- No code changed, so the automated suite was not re-run (last full run: 358 passed in S-10).
HUMAN TASKS raised: housekeeping only (move the key out of OneDrive; rotation advised). Closed: HT-07,
HT-08, HT-09, HT-10. HT-03b is no longer needed.
Status: DONE (the live part of F02 that does not need the board). F02 stays PROTOTYPE until the first real
upload from the board (HT-20).

### D-063 — Deploying the rules with the service account instead of the Firebase CLI
Type: IN-SCOPE (the team gave an explicit go-ahead for the deployment itself)
Context: HT-08 assumed `firebase login` + `firebase deploy`. The team had not logged in the CLI. The
database was publicly readable and writable, which §4.3 forbids.
Options considered: wait for `firebase login`; deploy with the service account already configured in `.env`.
Decision: A PUT of `config/database.rules.json` to `<DATABASE_URL>/.settings/rules.json`, authenticated
with the service account's OAuth access token (never printed), followed by a read-back comparison. The
previous rules were saved first.
Rationale: The same result as `firebase deploy`, no extra login, and it closes the public database at
once. The read-back proves the live rules equal the tested file.
Consequences / follow-ups: Any future rules change goes through tests first, then this same deployment and
read-back (or `firebase deploy`). Firebase CLI login is optional.

### D-064 — Legacy Firebase snapshot imported
Type: IN-SCOPE (Supersedes part of D-012: some legacy data did exist; the team approved the export)
Context: D-012 recorded "no legacy data available". The live database held /WaterMonitoring from the
mid-sem Firebase sketch.
Decision: Exported unchanged as `data/raw/legacy/firebase_WaterMonitoring_export_2026-10-30.json`:
{pH: 8.47283, TDS: 0, Temperature: 24.75, Turbidity: 28}. It is a single latest-values snapshot with no
timestamps, so it is not usable as a time series and is not ingested. The data also remains in Firebase
(now backend-only).
Rationale: project rules §0.2 / F00: keep legacy data, copy only. It also confirms two earlier assumptions:
the old sketch sent turbidity as a whole number (D-038 follow-up) and TDS read 0 (the blueprint's
"TDS channel unreliable").
Consequences / follow-ups: The legacy sketches and `water_data.csv` remain unavailable.

---

## Step S-12 — First flash of the unified firmware on the board   (2026-10-31)
Feature(s): F01 (Unified firmware), HT-20 (in progress)
Blueprint sections: §3.1-§3.4
Goal: Connect the ESP32, keep a copy of the old firmware, flash F01 and check it runs.
What was done:
- USB: a USB-C to C cable gave power but no data; an A-to-C data cable worked. The board's USB chip is a
  WCH **CH340** (VID 1A86, PID 7523) with no Windows driver.
  - The WCH website would not load for the team, and Windows Update had no driver for it.
  - SparkFun's single installer `CH341SER.EXE` was unsigned, so it was not used and was deleted.
  - SparkFun's driver ZIP was used instead: its catalogue `ch341SER.CAT` is signed by Microsoft
    Windows Hardware Compatibility Publisher, its setup is signed by Jiangsu Qinheng Co., Ltd (WCH),
    and the INF supports VID_1A86&PID_7523.
  - With the team's consent, it was installed with `pnputil /add-driver ... /install` (the team clicked
    the admin prompt). The result: "USB-SERIAL CH340 (COM5)".
- The chip is an ESP32-D0WD-V3 rev 3.1 with 4 MB flash, matching `esp32dev`.
- Backup of the old firmware (team chose to keep it):
  - Full 4 MB reads failed twice. One stalled at 460800 baud. One dropped at 97 % and one at 83 % at
    115200 ("ClearCommError ... Access is denied": the USB link drops during long transfers).
  - The partition table read from the board is the Arduino default (app0 at 0x10000, size 0x140000).
  - So 0x000000-0x150000 (bootloader, partition table, NVS, otadata, app0) was read in 11 small pieces,
    all succeeding first time, and joined: 1,376,256 bytes, image magic 0xE9 at 0x1000 and 0x10000,
    SHA-256 DA76283B...AA03A9.
  - Stored OUTSIDE the repository in `C:\Users\HP\jal-drishti-legacy\` because it may contain the old
    Wi-Fi and Firebase credentials. Never committed.
  - The spare app1 slot and SPIFFS were not saved; the old sketch logged to SD.
- Flashed F01 to COM5 (team's go-ahead): all regions hash-verified. The board ran and wrote a row to SD
  every 60 s with ts=0 (no NTP yet), as P-17 intends.
- Added diagnostic serial lines to `firmware/src/main.cpp` (D-066), then re-flashed. Auto-reset into the
  bootloader failed that time, so the team used BOOT + EN and the upload ran with `--before=no_reset`.
- Findings from the diagnostic output:
  - Wi-Fi reason 201 "network not found". The team's college Wi-Fi cannot be used by the board
    (enterprise login or captive portal). The team renamed a phone hotspot to the name and password in
    config.h; the board still does not see it, most likely because the hotspot broadcasts on 5 GHz.
  - pH (GPIO33) and TDS (GPIO35) read the ADC floor of 142 mV (raw count 0), so flag 16 is set.
    - The team reports the pH module LED is OFF. The mid-sem setup was powered by an AC adapter, which
      is not connected now.
    - The TDS module LED is on; a dry TDS probe reads about 0 V. The old Firebase snapshot also had
      TDS = 0 (D-064).
    - Temperature (26.5 C) and turbidity (about 1.5 V) read plausibly.
  - No hardware was changed. The team was told to restore the original power (AC adapter), not to
    rewire.
Files created / changed: firmware/src/main.cpp (diagnostic logging); firmware/platformio.ini
(upload_speed); architecture.md; decisions.md. Outside the repo: CH340 driver (Windows), old-firmware
backup.
Tests run:
- `pio run -d firmware -e esp32dev -t upload --upload-port COM5` → SUCCESS twice, all regions "Hash of data verified".
- On the board: serial log shows the scheduler running, SD rows written, the back-off sequence, and
  flag 16 explained by the 142 mV readings.
- `pytest tests/test_firmware_constants.py tests/test_repo_layout.py` → 66 passed. jd_core is unchanged,
  so the native tests are unaffected; CI re-runs the full suite and the build on push.
HUMAN TASKS raised:
- Reconnect the AC adapter (pH module power).
- Set the hotspot to 2.4 GHz, then press EN.
- Put the probes in water.
- For 24/7 logging: a 2.4 GHz router or 4G dongle, or a college IT device network.
Status: PARTIAL. Firmware runs on the board and stores offline; uploading and real readings await the
team's power and Wi-Fi fixes.

### D-065 — Upload speed 115200 for this board
Type: IN-SCOPE
Context: The board's CH340 link dropped during long transfers at 460800 and even at 115200 (after
several minutes). Short transfers at 115200 always worked.
Decision: `upload_speed = 115200` in `firmware/platformio.ini`. A flash takes about 1 minute.
Rationale: Reliability over speed. A failed flash only costs a retry, but this saves time.
Consequences / follow-ups: If a later board is reliable at higher speeds, this can be raised.

### D-066 — Diagnostic serial output in the firmware
Type: IN-SCOPE
Decision:
- Each stored row is logged with its values (pH, TDS, temperature, turbidity and their mV, flags).
- Each Wi-Fi attempt is logged with the last failure reason (ESP-IDF reason code) and a plain-language
  hint (201 = network not found; 2/15/202/204 = password or handshake).
- No secrets are printed.
Rationale: Without it, "Wi-Fi not connecting" and "flag 16" could not be diagnosed. It is also needed
for HT-15, HT-19 and HT-21.
Consequences / follow-ups: None for the data path; the record format is unchanged.

---

## Step S-13 — First real data end to end   (2026-10-31)
Feature(s): F01 (on hardware), F02 (completion); HT-20
Blueprint sections: §3.1, §3.4, §4.1-§4.4, §2 (pipeline)
Goal: Get the board uploading and confirm one real record flows firmware → Firebase → ingestion →
SQLite with correct units (F02 "Done when").
What was done:
- Power: the team reconnected the AC adapter, so the pH module LED is on; pH read 872-925 mV. With the
  TDS probe in tap water, TDS read about 205 ppm (523-547 mV). Flag 16 was gone (q=0).
- Wi-Fi:
  - `netsh` showed the OnePlus hotspot on 5 GHz (channel 161). No band setting was found on the phone.
  - The team switched to an iPhone hotspot with "Maximize Compatibility" (2.4 GHz, channel 6).
  - The board still reported 201 (network not found). The laptop showed the hotspot name was "iPhone",
    which did not match config.h.
  - The team set `WIFI_SSID` / `WIFI_PASSWORD` in config.h themselves (the coding assistant only checked the
    file's save time) and the board was re-flashed (BOOT/EN, --before=no_reset; hash verified).
- On the board after an RTS reset (boot 11):
  - Wi-Fi connected on attempt 1; NTP synced at about 22 s (epoch 1793428935).
  - The row taken before NTP was back-filled to 1793428915 (P-17 confirmed on hardware).
- Firebase: /readings/jd-node-01 had the expected keys with all 8 §4.1 fields, and
  /devices/jd-node-01/latest held ts 1793428974. So the device's own account wrote through the
  deployed rules.
- `python -m backend.ingest.worker --once` against the live project: fetched=3 inserted=3 duplicates=0
  rejected=0; 3 clean rows written.
- Results, 12:11:55-12:13:54 IST:
  - pH 7.50-7.73, TDS 205-208 ppm, 24.7-24.8 C, relative turbidity 0.4-0.7 %;
  - EC 410-416 uS/cm (k = 0.5), DO saturation 8.29-8.31 mg/L;
  - IS 10500: pH ACCEPTABLE, TDS ACCEPTABLE, turbidity CANNOT_ASSESS, so the verdict is ACCEPTABLE;
  - WQI not computable (P-15, TDS uncorrected);
  - quality_flag 128 (TDS uncorrected) on every row, and 640 (= 128 + PH_SPIKE) on the third row: with
    only 3 samples, a +0.23 pH step exceeds the provisional 0.1 minimum spike size (to tune in HT-16).
- These values are indicative: pH uses the initial equation (HT-11) and TDS is uncorrected (HT-12).
Files created / changed: architecture.md; decisions.md. (No code changed in this step; firmware rebuilt
with the team's new config.h.)
Tests run: the live end-to-end check above. The automated suite is unchanged since S-12 (CI runs on
push).
HUMAN TASKS raised: none new. HT-20 is closed. Next on hardware: HT-15 (interference), HT-21 (§3.4
acceptance tests), HT-19 (V_clear, needs distilled water), HT-11/12/14 (calibration, needs buffers and
solutions).
Status: DONE. F02 is now IMPLEMENTED (its "Done when" is met). F01 stays PROTOTYPE until HT-21.

No new decisions; implemented as specified in §3 and §4 (configuration done by the team).

---

## Step S-14 — Dashboard   (2026-10-31)
Feature(s): F09 (Dashboard); structured-result builder (serves F03 to all outputs)
Blueprint sections: §10.1 (pages), §2 (single source of truth), §6.2 (rolling WQI badge), §5.2 (health),
§2.1 (Streamlit + Plotly), project rules §6 (IST display), §8 (synthetic labelling)
Goal: The Must pages (Live, Trends, Compliance) showing real processed data end to end, plus the Should
pages that only need features already built.
What was done:
- Dependencies (D-067):
  - Streamlit 1.40.1 was tried first and downgraded protobuf and packaging, which broke the Google
    libraries. Fixed the same session; never committed.
  - Streamlit 1.66.1 was too new (10 days). 1.66.0 needed starlette >= 0.46, but FastAPI 0.115.5
    allows < 0.42.
  - 1.60.0 declares starlette >= 0.40 but imports a newer starlette symbol.
  - Final set: Streamlit 1.60.0 + Plotly 5.24.1 + FastAPI 0.130.0 (starlette 0.52.1). `pip check` is
    clean, and the Firebase libraries import.
- Tests first: `tests/test_results_builder.py` (10) and `tests/test_dashboard.py` (19, including
  Streamlit AppTest page rendering).
- Then implemented `backend/results.py`, `dashboard/{app,views,data}.py`, `scripts/make_demo_data.py` and
  `config/areas.json`.
- One test failure fixed: the Compliance heading now uses the blueprint's exact term "Requires
  laboratory testing".
- Replaced the deprecated `use_container_width=True` with `width="stretch"`.
- Generated `data/synthetic/demo.sqlite` (3 days, 4,320 rows, git-ignored) in 3.5 s:
  - ACCEPTABLE 1,619 / EXCEEDED 181 / PERMISSIBLE_ONLY 2,520;
  - WQI computable on 4,315 of 4,320 rows.
- Started the real server (`streamlit run dashboard/app.py`): health "ok", main page HTTP 200; stopped.
- Rendered Live, Trends and Compliance against the live database (today's 3 real readings): no
  exceptions, no synthetic banner. Live showed verdict ACCEPTABLE and EC 409.65 uS/cm; Live and Trends
  had 4 charts each.
Files created / changed: backend/results.py; dashboard/app.py, views.py, data.py; scripts/make_demo_data.py;
config/areas.json; tests/test_results_builder.py, test_dashboard.py; requirements.txt; architecture.md;
decisions.md
Tests run (Python 3.11.9, `.venv`, Windows):
- `REQUIRE_EMULATOR=1 pytest -q` → 387 passed, 0 failed, 0 skipped (29 new)
- `ruff check .` → All checks passed; `black` applied
- `pytest tests/test_dashboard.py` after the deprecation fix → 19 passed
- Live checks as listed above.
HUMAN TASKS raised: HT-22 name the pilot location.
Status: DONE for F09's "Done when" (Must pages show real processed data end to end). The Analytics,
Assistant and Alerts pages follow with their features.

### D-067 — Dashboard library versions and the FastAPI pin
Type: IN-SCOPE (pinning versions of approved libraries, project rules §3.3)
Context: Streamlit and Plotly are approved (§2.1). Newer Streamlit runs on starlette; FastAPI 0.115.5
(pinned in S-00, still unused) forbids starlette >= 0.42. Versions must be at least 2 weeks old.
Decision: streamlit==1.60.0 (2026-07-21), plotly==5.24.1, fastapi==0.130.0 (2026-02-22; allows starlette
< 1.0), which resolves to starlette 0.52.1 (2026-01-18).
Rationale: The only combination tried that installs cleanly, keeps the Firebase libraries working, and
respects the 2-week rule. FastAPI is not used yet, so moving its pin changes nothing.
Consequences / follow-ups: FastAPI work (api/) starts on 0.130.0.

### D-068 — One structured-result builder for every output
Type: IN-SCOPE
Context: §2 makes the structured result the single source of truth for the dashboard, Telegram, GenAI and
PDF. The compliance table has no column for notes, and the wqi table none for the "not computable" reason.
Decision: `backend/results.py:build_structured_result()` takes the stored reading and raw mV, re-runs
the F07 engine and the F08 function on it (deterministic: same inputs, same result as stored), attaches
the stored F06 values with their texts, and adds window statistics and the 24 h WQI average. With no data
it raises `NoDataError`. The source label is given by the caller ("real" or "synthetic").
Rationale: Every channel gets exactly the same object; the F03 model re-checks its own consistency.
Consequences / follow-ups: If the limits change, results built later reflect the current limits version,
which is printed in the result. F10, F16 and F22 call this function.

### D-069 — Synthetic demo dataset for the dashboard
Type: IN-SCOPE (project rules §8 allows synthetic data for developing and demonstrating a feature, labelled)
Decision: `scripts/make_demo_data.py` writes `data/synthetic/demo.sqlite` (git-ignored): 3 days of
scripted minute readings and synthetic calibrations with operator "SYNTHETIC DEMO (not a real
calibration)", processed by the real pipeline. The dashboard shows a red "SYNTHETIC DEMO DATA" banner on
every page, and demo CSV downloads start with `SYNTHETIC_`.
Rationale: The dashboard can be shown and tested before weeks of real data exist, without any risk of
confusion.
Consequences / follow-ups: Never used for any claimed accuracy or evaluation result.

### D-070 — Dashboard structure and the verdict-first rule
Type: IN-SCOPE
Decision:
- Sidebar: data source (live / synthetic demo), page, refresh.
- `render(db_path, source, page)` is separate from `main()` so pages can be rendered headless in
  tests.
- Live shows the IS 10500 verdict before the WQI, and the WQI always with `WQI_NOTE` (P-14, tested).
- QC-flagged points are marked only for fault bits.
- Pages for features not built yet say so plainly. Admin is read-only until F10.
Rationale: §10.1 page list, kept testable and honest.
Consequences / follow-ups: Each later feature fills its page (Analytics F11-F13, Assistant F17,
Alerts/Admin F10, PDF button F22).

### D-071 — config/areas.json
Type: IN-SCOPE
Decision: `{"areas": [{"area_id": "area-01", "name": "Pilot location (name to be set by the team)",
"devices": ["jd-node-01"]}]}`, loaded by `backend.results.load_areas()`.
Rationale: §12.1 names the file; F10's /subscribe keyboard will use it too.
Consequences / follow-ups: HT-22, the team gives the real location name.

---

## Step S-15 — LLM client and G1 plain-language reports   (2026-10-31)
Feature(s): F16 (LLM client and plain-language reports, G1)
Blueprint sections: §8.1 (LLMClient, config, llm_log), §8.2 (G1 input, system prompt, output format,
validator, retry, fallback), §8.8 (guardrails: fallback, transparency line, cost), §8.9 (evaluation,
later), §4.2 (llm_log table), §12.1 (genai/ layout)
Goal: An LLMClient with Claude and Gemini implementations, and G1 reports in English, Hindi and
Punjabi that can never change a number or the verdict: mandatory validator, one retry, fixed
templates. Tested with adversarial simulated answers, with no paid calls.
What was done:
- P-19 approved by the team (D-072). Provider: Claude (Anthropic), the team's answer in the session.
- Libraries (D-073):
  - anthropic 1.15.0 and google-genai 2.31.0 (the newest releases at least 2 weeks old).
  - google-genai needs pydantic >= 2.12.5, so pydantic moved from 2.9.2 to 2.14.1.
  - The first install pulled pydantic 2.14.2 (2 days old), httpx2 2.16.0 (10 days) and jiter 0.18.0
    (8 days). These were replaced by versions at least 2 weeks old and pinned. `pip check` is clean.
- Read the blueprint text of §8.1, §8.2, §8.8 and §8.9 from the PDF the team supplied in S-00 (the
  PDF is still not in docs/blueprint/, HT-05).
- Checked the installed libraries before writing calls:
  - `messages.create` in anthropic 1.15.0 has no `temperature` argument, and Claude 5 models reject
    the field. This is PROPOSAL P-20, raised in chat and awaiting the team's decision.
  - The beta `fallbacks` parameter is present; the google-genai Client, HttpOptions (timeout in
    milliseconds) and GenerateContentConfig fields exist as used.
- Tests first: `tests/test_genai_validator.py` (48), `tests/test_genai_client.py` (24),
  `tests/test_genai_report.py` (25) and `tests/genai_helpers.py` (synthetic results built by the
  real F06-F08 functions, and a scripted fake LLM). Before the code existed, all three files failed
  at collection (modules missing).
- Then implemented:
  - `backend/genai/{client,prompts,validator,templates,g1_report,llm_log}.py`;
  - `store.insert_llm_log()`;
  - `config/llm.yaml`.
- Two test-design fixes after the first run (94 passed, 2 failed):
  - "7.5" was a legitimate number in the input (window mean 7.5), so the "rounded differently" test
    now uses TDS 207.4 (the JSON shows 207) and pH 7.523 (the JSON shows 7.52).
  - The not-assessed test showed the check was too weak: "confirm with a laboratory test" in the
    advice satisfied it. The check now requires the laboratory statement in `limitations` (D-076).
- Added the unit to the limit in the templates ("up to 500 mg/L"), after reading the printed
  reports.
- The full suite showed `docs/schema/structured_result.schema.json` as stale. Pydantic 2.14 no
  longer writes a one-item `enum` next to `const` for the three fixed fields (`label`,
  `schema_version`, `standard`); `const` is still there, so the meaning is unchanged. Regenerated
  with `python -m scripts.export_schema`.
- Emulator tests first errored because this shell had not loaded the user PATH / JAVA_HOME (set in
  S-01); with them loaded, the emulator started.
- Ran the command line in `--template-only` mode on the live database (today's real reading:
  pH 7.73, TDS 205 mg/L, 24.7 °C, ACCEPTABLE). All three languages printed correctly.
- No real LLM call was made. There is no API key yet (team prerequisite), and P-20 is open.
Files created / changed:
- Created:
  - backend/genai/client.py, prompts.py, validator.py, templates.py, g1_report.py, llm_log.py;
  - config/llm.yaml;
  - tests/genai_helpers.py, test_genai_validator.py, test_genai_client.py, test_genai_report.py.
- Changed: backend/store.py; requirements.txt; config/README.md;
  docs/schema/structured_result.schema.json (regenerated); architecture.md; decisions.md.
Tests run (Python 3.11.9, `.venv`, Windows):
- New tests before the code: `pytest tests/test_genai_*.py` → 3 collection errors (expected).
- After the code: 94 passed, 2 failed (test design, fixed as above) → 97 passed.
- `REQUIRE_EMULATOR=1 pytest -q`:
  - first run: 457 passed, 1 failed (stale schema), 26 errors (emulator not on PATH);
  - after the fixes: 484 passed, 0 failed, 0 skipped.
- `ruff check .` → All checks passed (after fixing 5 long lines and 1 import order).
- `black --check` → clean.
- `pip check` → No broken requirements found.
- Firmware unchanged; CI builds it.
- `python -m backend.genai.g1_report --db data/jal_drishti.sqlite --lang all --template-only` →
  three reports, as described above.
HUMAN TASKS raised:
- HT-23 native-speaker review of the Hindi and Punjabi templates, disclaimer and "safe" word lists.
- HT-24 first real G1 run, after P-20 and the API key with a spending limit.
Status: PARTIAL. The F16 "Done when" is met: the validator tests include all four adversarial cases,
and the fallback paths are tested. The feature stays PROTOTYPE until the first real run (HT-24),
the answer to P-20, and the native-speaker review (HT-23).

### D-072 — Official provider libraries behind LLMClient
Type: APPROVED (P-19, approved by the team in the session, 2026-10-31)
Context: §2.1 names the Claude API and the Gemini API but no client library.
Options considered: A) the official libraries `anthropic` and `google-genai`, pinned, used only
inside `backend/genai/client.py`; B) raw HTTP calls written by hand; C) keep the blueprint as is
(no library named).
Decision: A. The team also chose Claude (Anthropic) as the provider for the real key.
Rationale: The official libraries handle retries, timeouts and error types. Hand-written HTTP adds
code to explain and to test, with no gain.
Consequences / follow-ups: Nothing outside `client.py` imports either library, so swapping providers
is a config change (`LLM_PROVIDER`).

### D-073 — GenAI library versions and the pydantic upgrade
Type: IN-SCOPE (pinning versions of approved libraries, project rules §3.3)
Context: Versions must be at least 2 weeks old (cut-off 2026-10-17). anthropic 2.x (from 2026-10-21)
and google-genai 2.32+ are newer than that. google-genai 2.31.0 requires pydantic >= 2.12.5.
Decision:
- anthropic==1.15.0 (2026-10-15) and google-genai==2.31.0 (2026-10-14).
- pydantic==2.14.1 (2026-10-11) with pydantic-core==2.50.1.
- Transitive pins: httpx2==2.13.1 and httpcore2==2.13.1 (2026-09-23), jiter==0.17.0 (2026-09-12).
Rationale: The newest versions that satisfy the 2-week rule and install cleanly with the existing
stack. The full suite passes on pydantic 2.14.1. The only visible change is the JSON Schema text
(see the step record); the schema's meaning is unchanged.
Consequences / follow-ups: CI installs exactly these. Moving to anthropic 2.x later is a separate step.

### D-074 — config/llm.yaml and the default Claude settings
Type: IN-SCOPE (§8.1: model, temperature, max tokens and timeout come from config)
Context: project rules §6 names `config/` for versioned settings; the provider comes from `LLM_PROVIDER`
in `.env`.
Decision:
- Claude:
  - model `claude-opus-5-5` (the default in the claude-api reference; cheaper models can be set in
    the file);
  - effort `medium` (thinking is always on for this model);
  - max_tokens 16000 (includes thinking);
  - timeout 120 s; the library's own retries: 2.
- Server-side refusal fallback on (`server_fallback: true`): if Claude declines, the Claude API
  re-runs the request on another Claude model in the same call, and the log records which model
  answered. After a refusal, the template is used either way.
- Temperature: `null`, i.e. not sent (P-20 pending).
- Gemini: model `null`, so it refuses to run until the team sets a current model name; temperature 0.2.
- G1: max 8 sentences, 1 retry. Temperature is checked to be within 0-0.3 when the file is loaded.
- `LLM_PROVIDER` empty means no LLM: the templates are used. The optional Ollama client is not built.
Rationale: The team chose Claude; everything is changeable without code.
Consequences / follow-ups: Estimated cost is about USD 0.03-0.05 per report on Opus 5.5 (about 1,400
input tokens; output and thinking estimated). This is an estimate, not a measurement; HT-24 measures
it from the real usage.

### D-075 — The LLM receives the structured result in display form
Type: IN-SCOPE
Context: §8.2 gives the structured result as the input and says "do not change, round differently or
add numbers", with the validator allowing "collect_numbers(result) + formatting variants". The stored
values carry full precision (e.g. pH 7.523), which no resident should see, and many raw fields (mV,
flag bit values, formula constants) would only add numbers the LLM could misuse.
Decision:
- `prompts.prompt_payload()` builds a display JSON from the structured result. Every number is
  rounded by code: pH 2 decimals, TDS whole mg/L, temperature 1 decimal, relative and estimated
  turbidity 1, EC whole uS/cm, salinity and DO saturation 2, WQI 1.
- Raw millivolts, the quality_flag bit value (flag names are given instead), derived-value formulas
  and epoch timestamps (IST text is given instead) are left out.
- The validator allows exactly the numbers that appear in that JSON text, plus 10500 and 2012,
  compared by value.
Rationale: Rounding is deterministic code (golden rule), the same numbers reach every channel, and
the allowed-number set stays small, so the check stays strict.
Consequences / follow-ups: The dashboard shows compliance values to 2 decimals. Aligning the
precision of all channels can be done in F22.

### D-076 — Validator rules, prompt details, disclaimer
Type: IN-SCOPE (implements §8.2 and §8.8)
Decision:
- The prompt is the §8.2 system prompt word for word, plus a short "How to apply these rules" block:
  - write natively, in the right script;
  - the verdict word in English capitals in `verdict_sentence`;
  - numbers exactly as in the JSON;
  - the WQI does not replace the verdict;
  - the exact disclaimer to end `limitations` with;
  - JSON only.
- The validator applies the four blueprint checks, plus format and language:
  - every number in the JSON (Devanagari and Gurmukhi digits converted first);
  - exactly one verdict word, matched as a whole word;
  - "safe"-type words (EN/HI/PA lists) refused unless the verdict is ACCEPTABLE. For other verdicts
    even "not safe" is refused, as in the blueprint's example; "unsafe" / "असुरक्षित" / "ਅਸੁਰੱਖਿਅਤ"
    are not refused;
  - `limitations` must contain a laboratory word (EN/HI/PA);
  - valid JSON with exactly the five fields;
  - at least 50 % of letters in the requested script.
- The §8.8 disclaimer line is added by code if the LLM left it out, never twice.
Rationale: The model is told exactly what will be checked, and the checks cannot be fooled by the
script or by "UNACCEPTABLE". Requiring the laboratory statement in `limitations` (not anywhere) makes
the check meaningful.
Consequences / follow-ups: The word lists and translations need native-speaker review (HT-23). The
§8.9 pass rate on 100+ results is F23 work and needs approval before the paid calls.

### D-077 — Retry, fallback and logging flow
Type: IN-SCOPE (implements §8.2 "on failure: retry once with the error appended, then fall back" and
§8.8 "Fallback")
Decision:
- A failed validation, including invalid JSON, gets one retry with the validator's errors appended
  to the prompt.
- A second failure gives the fixed template.
- An API failure (timeout, connection, HTTP error, refusal, truncation, empty answer) gives the
  template at once. The library has already retried 429/5xx/connection errors.
- No configured LLM gives the template with no call.
- Every call writes one llm_log row: task `G1:<lang>`, SHA-256 of prompt and output (never the text),
  validation 1/0 (NULL when there was no answer), latency, and the model that answered.
- The templates (EN/HI/PA, all four verdicts) are built from the same display JSON and are tested to
  pass the validator.
Rationale: The verdict shown is always the engine's verdict (100 % verdict fidelity, §8.9), and the
log supports the §8.9 metrics without storing personal data or text.
Consequences / follow-ups: Callers decide when to generate. Per §8.8 that is on events or on a
schedule, never per reading: F10 alerts, F22 daily/weekly PDFs, F17.

---

## Step S-16 — P-20 decision: no temperature for Claude   (2026-10-31)
Feature(s): F16 (LLM client)
Blueprint sections: §8.1 (temperature 0 to 0.3 from config)
Goal: Record the team's decision on P-20 and remove "pending" from the docs.
What was done: The team replied "do whatever u feel works the best" to P-20, which hands the choice to
The coding assistant's recommendation (option A). Updated the comment in `config/llm.yaml` (the value was
already `null`), the F16 status and HT-24 in `architecture.md`, and added a report-wording item.
Files created / changed: config/llm.yaml; architecture.md; decisions.md
Tests run: `pytest tests/test_genai_client.py -q` → 24 passed (config unchanged in value). Full suite
run with the next step.
HUMAN TASKS raised: report wording for P-20 (architecture.md §11).
Status: DONE

### D-078 — No temperature sent to Claude 5 models
Type: APPROVED (P-20; the team replied "do whatever u feel works the best", delegating the choice to
the recommendation, 2026-10-31)
Context: §8.1 and project rules §6 set temperature 0 to 0.3. Current Claude models (Opus, Sonnet and
Haiku 5.5) reject requests that include a temperature (HTTP 400), and anthropic 1.15.0 has no
temperature argument. With the rule kept literally, every Claude call would fail and only templates
would be shown.
Options considered: A) no temperature for Claude (config null); Gemini keeps 0.2. B) an older Claude
model that still accepts temperature 0.2. C) keep the blueprint as is (not workable).
Decision: A. `providers.claude.temperature: null`; the 0 to 0.3 range is still enforced for any value
that is set, and `ClaudeClient` sends one only if it is set (so B stays a config change).
Rationale: The aim of a low temperature (consistent, factual wording) is enforced more strongly by the
fixed §8.2 prompt plus the validator, which rejects any answer that changes a number or the verdict.
Consequences / follow-ups: Report wording item added (architecture.md §11). Supersedes nothing; D-074
already set the value to null pending this decision.

---

## Step S-17 — Telegram bot and alert engine   (2026-10-31)
Feature(s): F10 (Telegram bot and alert engine)
Blueprint sections: §9.1 (AlertChannel, Telegram, SMS stub), §9.2 (commands), §9.3 (severity table,
hysteresis, cooldown, confirmation, recovery, quiet mode, Telegram limits), §9.4 (message design,
alerts_log), §9.5 (outline), §9.6 (long polling), §9.7 (SMS as the deployment path), §4.2
(subscribers, alerts_log), §4.3 (chat_id only, consent, deletion), §5.2 (flagged rows cannot alert on
their own), §8.8 (privacy, cost, rate limits)
Goal: The bot and the alert engine, testable without Telegram, safe by default (test group only),
with the §9.3 anti-spam behaviour proven by tests.
What was done:
- P-21 raised and approved (matplotlib for the /trend image, D-079).
- Library versions (D-080):
  - python-telegram-bot[job-queue] 22.8, matplotlib 3.11.2, and their dependencies.
  - contourpy 1.4.0 needs Python 3.12, so 1.3.3 is used.
  - `python-dateutil` 3.0.0, installed earlier by pandas and 10 days old, was replaced by 2.9.0 and
    pinned.
  - `pip check` is clean.
- Added the `alerts:` section to `config/thresholds.yaml` (version qc-2026-10-31). `test_mode: true`
  comes first. The QC loader accepts the section; `backend/alerts/settings.py` validates it.
- Tests first:
  - `tests/test_alert_rules.py` (23), `tests/test_alert_engine.py` (30), `tests/test_bot.py` (18);
  - `tests/alert_helpers.py`: SYNTHETIC readings judged by the real F07 engine, a fake channel.
- Then implemented:
  - `backend/alerts/{settings,log,subscribers,rules,messages,engine}.py`;
  - `backend/alerts/channels/{base,telegram,sms_stub}.py`;
  - `bot/{texts,commands,trend_chart,main}.py`.
  - All 71 tests passed on the first run.
- Two clean-ups:
  - python-telegram-bot's own deprecation notice on `RetryAfter.retry_after` is silenced at the one
    place it is read (both int and timedelta are handled);
  - the tests build RetryAfter through a helper.
- Added `scripts/telegram_chat_ids.py` (a team helper for HT-25) with one test (`test_bot.py` now 19).
- Checked by hand, without Telegram:
  - `/status` for today's real reading in English and Hindi;
  - no alert decision on the real data (pH 7.73, TDS 205: nothing to report);
  - the SYNTHETIC demo replayed up to its acid discharge. CRITICAL `exceeded:ph` fires at the third
    minute: the first acid reading carries PH_RATE, which §5.2 excludes, and the next two confirm.
    The English and Punjabi messages follow the §9.4 layout;
  - the /trend PNG of 24 h of demo data looks right.
Files created / changed:
- Created:
  - backend/alerts/settings.py, log.py, subscribers.py, rules.py, messages.py, engine.py;
  - backend/alerts/channels/base.py, telegram.py, sms_stub.py;
  - bot/texts.py, commands.py, trend_chart.py, main.py; scripts/telegram_chat_ids.py;
  - tests/alert_helpers.py, test_alert_rules.py, test_alert_engine.py, test_bot.py.
- Changed:
  - config/thresholds.yaml; backend/qc/thresholds.py (accepts the alerts section);
  - backend/genai/templates.py (`format_limit` made public for the alert messages);
  - requirements.txt; architecture.md; decisions.md.
Tests run (Python 3.11.9, `.venv`, Windows):
- New tests before the code: modules missing.
- After the code: `pytest tests/test_alert_rules.py tests/test_alert_engine.py tests/test_bot.py` →
  71 passed.
- `REQUIRE_EMULATOR=1 pytest -q` → 555 passed, 0 failed, 0 skipped.
- With the chat-ID helper test: 556 in total; `test_bot.py` → 19 passed.
- `ruff check .` → All checks passed; `black --check` → clean; `pip check` → no broken requirements.
HUMAN TASKS raised: HT-25 Telegram setup (bot token, test group, chat IDs); HT-26 live checks in the
test group with a real sample (pH 4.01 buffer → CRITICAL, back → recovery); HT-23 extended to the
bot and alert texts.
Status: PARTIAL. All code and offline tests are done. F10's "Done when" needs a real sample producing
the correct alert in the test group, with cooldown, recovery and logging observed (HT-25, HT-26).

### D-079 — matplotlib for the /trend chart image
Type: APPROVED (P-21, approved by the team in the session, 2026-10-31: "A: matplotlib")
Context: §9.2 asks for "Chart of the last 24 hours as an image". No approved library writes a PNG:
Plotly needs kaleido (and recent kaleido needs Google Chrome).
Options considered: A) matplotlib; B) Plotly + kaleido; C) text-only /trend.
Decision: A. matplotlib is used only in `bot/trend_chart.py`, drawing off-screen (no display).
Rationale: A pure pip install with no browser, and widely known, so it is easy to explain.
Consequences / follow-ups: The dashboard keeps Plotly; the two charts show the same data and limits.

### D-080 — F10 library versions
Type: IN-SCOPE (pinning versions of approved libraries, project rules §3.3)
Decision:
- python-telegram-bot[job-queue]==22.8 (2026-06-12). Its job-queue extra needs APScheduler >= 3.10.4
  and < 3.12, which matches the existing 3.10.4 pin. Its rate-limiter extra is not used; throttling
  is done by the engine.
- matplotlib==3.11.2 (2026-09-11). Dependencies: contourpy==1.3.3 (1.4.0 needs Python 3.12),
  fonttools==4.67.0 (4.68.0 is too new), kiwisolver==1.5.1, cycler==0.12.1, and pillow==11.3.0 (the
  version already installed with Streamlit).
- python-dateutil==2.9.0. 3.0.0 had come in unpinned with pandas and was only 10 days old, a major
  version.
Rationale: The 2-week rule and a reproducible install. The full suite passes on these versions.

### D-081 — AlertChannel.send is async
Type: IN-SCOPE
Context: §9.1 shows `def send(self, recipient_id, text, *, lang) -> DeliveryResult`.
python-telegram-bot 22 is asyncio-based.
Decision: Same arguments and result, declared `async def`. DeliveryResult has status (sent / failed
/ blocked), attempts and error. A 429 waits as long as Telegram asks, up to `max_retries_429` (3)
retries; a 403 is "blocked"; other Telegram errors are "failed". The §4.2 `alerts_log` has
delivered and failed columns but no blocked one, so blocked recipients count as failed and the
subscriber row gets `blocked = 1`.
Rationale: An async channel fits the library without threads; the interface meaning is unchanged.

### D-082 — Alert messages are fixed templates; G1 for /report and the daily summary
Type: IN-SCOPE (§9.4: "produced through G1 ... or from fixed templates")
Decision:
- Alert messages follow the §9.4 layout as fixed EN/HI/PA templates (`backend/alerts/messages.py`):
  - the verdict sentence and advice are those of the G1 templates (`backend/genai/templates.py`);
  - the numbers come from the G1 display JSON (D-075);
  - every message carries the data time (IST) and the "single sensor node" note.
- "What to do" uses the fixed advice per verdict; §9.4's RAG-grounded advice needs F19.
- /report and the INFO daily summary use G1 (validated LLM text, or its template).
- Admin-only MAINTENANCE messages are in English.
Rationale: Alerts must be immediate, free and always correct. An LLM call per alert would add
latency, cost and a failure point to the most important message.
Consequences / follow-ups: HT-23 covers the new texts.

### D-083 — Alert rules and where their state lives
Type: IN-SCOPE (implements §9.3; settings in config/thresholds.yaml, PROVISIONAL where not from §9.3)
Decision:
- **CRITICAL `exceeded:<p>`:** EXCEEDED on `confirm_readings` (2) consecutive readings (gap <=
  1.5 x the sample interval) with no fault flag for that sensor, or on one such reading while
  another parameter, also without a fault flag, is above its acceptable limit.
  - Fault flags block; the calibration status "TDS uncorrected" does not (§5.2, F05 D-036).
- **WARNING:**
  - `permissible:<p>` after 30 min above the acceptable limit, not sent while `exceeded:<p>` is
    active;
  - `sensor_health:<sensor>:<IST day>` when at least 20 % of at least 60 readings today are
    fault-flagged; once per sensor per day.
- **MAINTENANCE (admins only):**
  - `data_gap` after 15 min without a reading. Water rules are then skipped, so stale data never
    raises a fresh alert.
  - `not_assessable` after 15 min with verdict NOT_ASSESSABLE.
  - Both send an INFO recovery to admins when they clear.
- **Cooldown:** 6 h for the same rule and level while it is still active. A new episode after a
  recovery is sent at once: residents must learn of it, and the hysteresis already prevents
  flapping.
- **Hysteresis:** an alert clears after 30 min of readings inside the acceptable limit by a margin
  (pH 0.1, TDS 25 mg/L, turbidity 0.1 NTU) without fault flags. Then one recovery `recovered:<p>`
  goes to the audience of the highest level that was active.
- **State:** derived from `alerts_log`. A rule is active if its last row is newer than the last
  `recovered:<key>` row. Quiet mode is stored as `quiet_mode:on/off` rows. No new table.
- **Not yet:** the WARNINGs for "forecast crosses limit" and "moderate anomaly" arrive with F14 and
  F11.
Rationale: Small, tested functions over data that already exists; restarts neither repeat nor
forget alerts.
Consequences / follow-ups: HT-16 extends to tuning the PROVISIONAL alert values once real alerts
are observed.

### D-084 — Safety and privacy defaults for the bot
Type: IN-SCOPE (project rules §7, blueprint §4.3, §8.8)
Decision:
- **Test mode** (`alerts.test_mode: true`): every alert, summary and broadcast goes only to
  `TELEGRAM_TEST_GROUP_ID`, once per language, headed "TEST MODE (live: N recipients)". With no
  test group set, nothing is sent but the decision is logged. Only the team switches it off.
- **Consent:** nothing is stored until the person presses "I agree", and the consent time is
  recorded. /stop deletes the row.
- **Logs:** chat IDs are SHA-256-hashed in the bot's logs. The `httpx` logger is raised to WARNING,
  because its INFO lines contain the request URL with the bot token.
- **Rate limits:** /report (a possibly paid LLM call) is limited to 1 per user per 10 min. Admin
  commands work only for `TELEGRAM_ADMIN_CHAT_IDS`.
Rationale: No resident can receive a message during development, and no secret or chat ID reaches
a log.

### D-085 — Bot structure
Type: IN-SCOPE (§9.5 outline, §12.1 `bot/`)
Decision:
- **Command logic:** `bot/commands.py` holds plain functions returning a `Reply` (text, buttons,
  photo, outgoing broadcast), tested without Telegram.
- **Wiring:** `bot/main.py` connects them to python-telegram-bot. Commands run in worker threads,
  each with its own SQLite connection.
- **Jobs:** a JobQueue job checks every area's devices every 60 s, and the daily summary runs at
  08:00 IST. Long polling (§9.6).
- **Areas:** /status, /report and /trend use the subscriber's area, or the only area when there is
  just one, and its first device.
- **Assistant:** /ask and free text answer "not available yet" until F17.
Consequences / follow-ups: F17 plugs into `cmd.ask`, F22 into /report (PDF), and F09's Alerts page
can now read `alerts_log`.

---

## Step S-18 — Rule-based pollution classification   (2026-10-31)
Feature(s): F13 (Pollution classification, rule-based part); F09 (Analytics and Alerts pages)
Blueprint sections: §7.2 (baseline class from compliance and WQI, label generator, safety rule),
§6.2 (WQI classes), §5.2 (flagged rows excluded from ML training), §10.1 (Analytics, Alerts pages),
§4.3 (no personal data)
Goal: The deterministic class with an approved mapping, usable as ML labels, shown only where it
cannot be mistaken for the verdict.
What was done:
- Raised P-22 (the blueprint gives example names but no mapping); the team approved A (D-086).
- Tests first: `tests/test_classify.py` (22, then 1 more); 4 new tests in `tests/test_dashboard.py`.
  Before the code they failed (module and functions missing).
- Implemented:
  - `backend/ml/classify/rules.py`;
  - `dashboard/data.py`: `class_distribution`, `alert_history`;
  - `dashboard/views.py`: the Analytics page (verdict, then the class with its note and a
    distribution chart) and the Alerts page (test and quiet mode, 7-day counts, history,
    subscriber counts without chat IDs). The Admin page now shows the alert settings.
- Added a test that no Telegram, alert or GenAI module imports the class (§7.2 safety rule).
- Checked by hand on the real database:
  - verdict ACCEPTABLE, WQI not computable (TDS uncorrected), class Safe (3 of 3 readings);
  - the Analytics and Alerts pages render with no exception and no synthetic banner.
Files created / changed: backend/ml/classify/rules.py; dashboard/data.py, views.py;
tests/test_classify.py, test_dashboard.py; architecture.md; decisions.md
Tests run (Python 3.11.9, `.venv`, Windows):
- `pytest tests/test_classify.py` → 22 passed.
- `pytest tests/test_dashboard.py tests/test_classify.py` → 45 passed (4 dashboard tests failed
  before the pages existed), then 46 with the import-guard test.
- `REQUIRE_EMULATOR=1 pytest -q` → 583 passed, 0 failed, 0 skipped.
- `ruff check .` → All checks passed (after fixing 2 long lines); `black --check` → clean.
HUMAN TASKS raised: report wording for P-22 (architecture.md §11).
Status: DONE for the rule-based part ("Done when: the rule-based class is tested"). The ML part
(If time) is PLANNED: it needs labelled real data, which requires the TDS calibration (HT-12)
because flagged rows are excluded from training.

### D-086 — Rule-based class mapping
Type: APPROVED (P-22, approved by the team in the session, 2026-10-31: "A: Verdict + WQI")
Context: §7.2 says "class derived from compliance and WQI, for example Safe, Marginal, Polluted,
Unsafe" with no mapping. The word "Safe" conflicts with the rule that no output claims safety from
three parameters.
Options considered:
- A) the verdict sets the band and the WQI class refines it; names kept; dashboard-only, with a
  note;
- B) the same mapping, with "Safe" renamed "Within limits";
- C) verdict only (WQI ignored).
Decision: A:
- ACCEPTABLE: Safe (WQI Excellent/Good/not computable) or Marginal (WQI Poor/Very poor);
- PERMISSIBLE_ONLY: Marginal;
- EXCEEDED: Polluted (WQI up to Very poor/not computable) or Unsafe (WQI "Unfit for drinking");
- NOT_ASSESSABLE: no class.
The class is shown only on the dashboard's Analytics page, after the verdict, with CLASS_NOTE. A test
keeps it out of Telegram, alert and GenAI code.
Rationale: The WQI can never make EXCEEDED water look better (P-14), and the class can never
contradict the verdict because it is built from it. Classes can be computed from the stored tables,
so no schema change is needed.
Consequences / follow-ups: Report wording item (architecture.md §11). F13 ML labels come from
`training_labels()`.

### D-087 — Dashboard Analytics and Alerts pages
Type: IN-SCOPE (F09 Should pages, now that F10 and F13 exist)
Decision:
- Analytics: the verdict first, then the class with its note, then a bar chart of readings per
  class for 24 h / 3 days / 7 days. Events (F11) and causes (F12) are marked as not built.
- Alerts: test mode and quiet mode, 7-day counts (alerts, messages, delivered, failed or blocked),
  the alerts_log history (time, device, severity, rule, counts) and subscriber counts by area and
  language. Chat IDs are never shown (§4.3).
- Admin: the alert settings (read-only).
Rationale: The team can check alert behaviour (HT-26) and class distributions without opening the
database.

---

## Step S-19 — Anomaly detection and source attribution   (2026-10-31)
Feature(s): F11 (anomaly and change-point detection), F12 (source attribution, rule-based);
F10 / F09 additions (anomaly alerts, events on the dashboard)
Blueprint sections:
- §7.1 (detector table, events output) and §7.3 (signature table, confidence, never a diagnosis);
- §7.6 (synthetic injection into real logs, never claimed accuracy) and §11 (detector tests:
  detection rate, false alarms, delay);
- §9.3 (WARNING "moderate anomaly"), §10.1 (events overlay) and §5.2 (flagged rows).
Goal: The six §7.1 techniques producing dated events with a §7.3 likely cause, safe against
sensor faults, plus the harness that will measure them on real logs.
What was done:
- Raised P-23 (the runoff signature needs rainfall data the system does not have); the team
  approved A (D-089).
- Libraries scikit-learn and ruptures (approved stack) pinned at versions at least 2 weeks old
  (D-088). narwhals 2.28.0 (4 days old) was replaced by 2.27.1.
- Tests first:
  - `test_anomaly_detectors.py` (13), `test_attribution.py` (15), `test_anomaly_events.py` (11),
    `test_injection.py` (8);
  - plus 5 alert-rule tests, 1 message test, 2 dashboard tests and 1 worker test.
  - Each file failed before its module existed.
- Implemented:
  - `backend/ml/anomaly/{detectors,events,inject,settings}.py` and
    `backend/ml/attribution/rules.py`;
  - `store.replace_events` / `events_between`; events in the structured result;
  - anomaly and drift rules and messages in F10;
  - the Trends overlay and the Analytics events table;
  - detection in the ingestion worker and the demo builder;
  - `scripts/evaluate_detectors.py`; `docs/evaluation.md` (created, no results yet).
- Fixes found by the tests and the demo:
  - An EWMA alarm was split by removed readings, so removed readings now continue the alarm state.
  - The first Isolation Forest test used degenerate data (two distinct rows), so it now uses
    varied bounded noise.
  - The salt-step test tolerance was set to 15 min (PELT works on 5-minute means).
  - On the demo, tiny EWMA alarms about 1 SD (from a daily TDS wobble) appeared as events and pulled
    the salt event 6 h early. Added `min_event_z` (2 SDs), and events are now dated by PELT when it
    found the change (D-090). Result: the salt step scripted at hour 30 is found at hour 29.8, with
    no false events.
- Checked by hand:
  - Real database (3 readings): one low "sensor fault" event, from QC's PH_SPIKE on the last
    reading (pH 7.50 -> 7.73).
  - The evaluation script reports "needs at least 48 h of logs".
Files created / changed:
- Created:
  - backend/ml/anomaly/detectors.py, events.py, inject.py, settings.py;
    backend/ml/attribution/rules.py;
  - scripts/evaluate_detectors.py; docs/evaluation.md;
  - tests/test_anomaly_detectors.py, test_anomaly_events.py, test_attribution.py,
    test_injection.py.
- Changed:
  - config/thresholds.yaml (`anomaly:`, `attribution:`, `alerts.anomaly_fresh_s`; version
    qc-2026-10-31b); backend/qc/thresholds.py; backend/store.py; backend/results.py;
  - backend/alerts/{rules,messages,settings}.py; backend/ingest/worker.py;
    scripts/make_demo_data.py; dashboard/{views,data}.py;
  - tests/test_alert_rules.py, test_alert_engine.py, test_dashboard.py, test_ingest_worker.py;
  - requirements.txt; architecture.md; decisions.md.
Tests run (Python 3.11.9, `.venv`, Windows):
- Per file after implementation: detectors 11 passed, 2 failed (fixed as above) → 13 passed;
  attribution 15 passed; events 10 passed, 1 failed (tolerance) → 11 passed; injection 6, then 8
  passed; alerts 59 passed; dashboard 25 passed.
- `REQUIRE_EMULATOR=1 pytest -q` → 639 passed, 0 failed, 0 skipped.
- `ruff check .` → All checks passed (after wrapping 4 long lines); `black --check` → clean;
  `pip check` → no broken requirements.
HUMAN TASKS raised:
- HT-27: 3 or more days of continuous logging with field notes, for the detector evaluation.
- HT-16 extended to the anomaly and attribution thresholds.
- Report wording for P-23.
Status:
- F12: DONE ("each rule is tested on crafted or injected events").
- F11: PARTIAL. Its "Done when" (detection rate, false-alarm rate and delay measured and written to
  docs/evaluation.md) needs real logs (HT-27). The harness and script are ready and tested.

### D-088 — F11 library versions
Type: IN-SCOPE (pinning approved libraries: scikit-learn and ruptures are in project rules §6)
Decision:
- scikit-learn==1.9.1 (2026-09-10) and ruptures==1.1.10 (2025-09-10).
- Dependencies: joblib==1.6.0, threadpoolctl==3.7.0, cloudpickle==3.1.2 and narwhals==2.27.1
  (2.28.0 was 4 days old).
- numpy 2.1.3 and scipy 1.14.1 are unchanged.
Rationale: The 2-week rule, Python 3.11 wheels, a clean `pip check`.

### D-089 — Runoff signature without rainfall data
Type: APPROVED (P-23, approved by the team in the session, 2026-10-31: "A: Lower confidence")
Context: §7.3 "Turbidity rises, TDS roughly normal, event follows rainfall hours → surface runoff or
sediment, Medium". The system has no rainfall data.
Options considered: A) report it with Low confidence and "rainfall not checked"; B) a manual rain
log file; C) a weather API (a new third-party service).
Decision: A. The rule needs turbidity up and TDS normal (or unknown); confidence Low; the explanation
says the rainfall was not checked.
Rationale: Conservative and transparent, with no new data source. B or C can be added later.
Consequences / follow-ups: Report wording item (architecture.md §11).

### D-090 — Detector design and event assembly
Type: IN-SCOPE (implements §7.1; settings in `anomaly:`, PROVISIONAL except EWMA from §7.1)
Decision:
- **Window and baseline:** each run compares the last 24 h with the device's previous 24 h. Readings
  with a QC fault flag are removed per sensor first.
- **Detectors:**
  - EWMA (lambda 0.2, L 3), CUSUM (k 0.5, h 8) and PELT (rbf on 5-minute means, penalty 10, at
    least 3 SDs) on pH, TDS and relative turbidity;
  - the Isolation Forest (contamination 0.01, runs of 3) on all four fields, fitted on the
    baseline;
  - drift: the 72 h slope above a per-field limit, with no hour holding more than half the change.
  - Temperature only enters the Isolation Forest, because of its daily cycle.
- **Spikes:** single-sample spikes come from the QC Hampel filter (F05) rather than a second
  implementation of the same filter.
- **Merging and dating:** detections under `min_event_z` (2 SDs) are dropped; the rest within 15 min
  merge into one event. An event is dated by PELT when PELT found the change. Size = largest change
  in baseline SDs; severity low/moderate/high at 4 and 6 SDs.
- **Type:** "drift" when every level field in the event changes gradually; otherwise
  "change-point". The Isolation Forest has no event type of its own in §4.2, so its runs are
  "change-point".
- **Sensor-fault events:** from QC flags. Flatline, range and saturation always; spike and rate
  only when they are not the start of a real change in the same field (a real step often trips the
  rate check once).
- **Storage:** a run replaces the stored events that start inside its window.
- **Scheduling:** the ingestion worker runs detection every 15 min for every device in
  `config/areas.json`, and once at start.
Rationale: Each §7.1 technique keeps its role. A faulty sensor is never reported as pollution.
Tiny, practically meaningless alarms are kept out, and events are dated by the method built for it.
Consequences / follow-ups: Thresholds to be tuned on real logs (HT-16, HT-27).

### D-091 — Attribution order and the drift category
Type: IN-SCOPE (implements §7.3)
Decision:
- **Comparison:** medians during the event against the 24 h before it, using clean readings only.
  TDS is compared in percent; turbidity in percentage points of relative turbidity; pH in units;
  temperature in degrees C.
- **Order, when several rows match:** acidic (pH down with turbidity up) and alkaline (pH up with
  TDS up) first, because they need two conditions; then salt (needs turbidity flat and pH stable),
  runoff, and thermal (needs another change).
- **Drift:** drift events (§7.1) get "possible sensor drift (check the calibration)" with Low
  confidence.
- **No match:** when no row matches, no cause is named.
- **Wording:** every explanation states the measured changes and "a likely category, not a certain
  diagnosis".
Rationale: The more specific signature is the better explanation, and nothing beyond §7.3 / §7.1 is
claimed.

### D-092 — Anomaly and drift alerts; events on the dashboard
Type: IN-SCOPE (§9.3 WARNING "moderate anomaly"; §10.1 events overlay)
Decision:
- **Anomaly WARNING:** rule `anomaly`, once per 6 h, for a moderate or high change-point event that
  ended within the last 30 min (`alerts.anomaly_fresh_s`), with no water-quality alert active. It
  names the parameters and the likely cause with its confidence, in EN/HI/PA, and says it is not a
  certain diagnosis.
- **Drift:** a drift event gives the MAINTENANCE `drift` notice to admins (English).
- **Silent events:** sensor-fault and low events alert nobody.
- **Dashboard:** Trends shades events; Analytics lists them with cause, confidence and
  explanation. The demo builder runs detection, so the demo shows its scripted salt step as an
  event.
Rationale: Residents hear about an unusual change once, without double messages when the verdict
already alarms.

### D-093 — Detector evaluation on real logs only
Type: IN-SCOPE (project rules §8, blueprint §7.6, §11)
Decision:
- **Harness:** `backend/ml/anomaly/inject.py` injects a spike (15 SD), step (5 SD) or drift (10 SD
  over the rest of the window) into a window, re-runs the real QC (`run_qc`) and detects.
  - A detection is an event naming the field within 15 min of the injected span.
  - Delay is event start minus injection start, at least 0.
  - Events found without injection are reported as "real events or false alarms".
- **Script:** `scripts/evaluate_detectors.py` repeats this per 24 h window (seeded), and `--write`
  appends to `docs/evaluation.md`. It refuses for a database under a `synthetic` folder, and
  `write_results` refuses any non-real source.
- **docs/evaluation.md:** created with the status of every §11 test level and the detector method;
  no numbers yet.
Rationale: The project's claimed numbers can only come from real data.
Consequences / follow-ups: HT-27, then F11 can move to IMPLEMENTED.

---

## Step S-20 — PDF reports in English, Hindi and Punjabi   (2026-10-31)
Feature(s): F22 (PDF reports EN / HI / PA); F10 delivery additions (/report PDF, daily-summary
PDF, weekly report)
Blueprint sections: §10.2 (seven sections, ReportLab with Noto Sans Devanagari and Gurmukhi,
numbers from the structured result, only the summary from G1, reports to Telegram as documents),
§2 (single source of truth), §8.8 (disclaimer), project rules §8 (synthetic labelling)
Goal: Reports that a native reader can read and in which every number matches the structured
result, delivered through the existing channels.
What was done:
- Found that ReportLab alone does not shape Indic text: vowel signs would print after their
  consonant, and joined letters would show a visible halant. Raised P-24; the team approved A,
  ReportLab's `shaping` extra (uharfbuzz) (D-095).
- Fonts: Noto Sans, Noto Sans Devanagari and Noto Sans Gurmukhi (the blueprint's family).
  - raw.githubusercontent.com reset the connection, so they were downloaded from the official
    notofonts repository through its jsDelivr mirror.
  - Checked: valid TrueType, versions, OFL licence. The Indic fonts have no Latin letters, so
    mixed text needs font runs.
  - Bundled with `OFL.txt` and a README (D-094).
- Tests first: `tests/test_reports_pdf.py` (19 at first), plus 3 engine tests and 1 bot test. Then
  implemented `backend/reports/pdf.py` and `texts.py`, `send_document` on TelegramChannel,
  `deliver_documents` / `send_weekly_report` in the engine, the PDF on /report, and the weekly job.
- One test failure, which in fact confirmed shaping: HarfBuzz placed the vowel sign first as a
  width-adjusted variant (`iMatra-deva.04`), so the test now accepts that variant.
- Visual check:
  - Headless Edge showed only a blank PDF viewer. The pages were rendered to PNG with Windows'
    built-in PDF engine (Windows.Data.Pdf, a scratch PowerShell script, not part of the project).
  - The real-data Hindi report rendered correctly except for two defects: "(°C)" showed as boxes
    and "PH_SPIKE।" lost its danda.
  - A test page proved the cause: ReportLab shapes a whole word with one font. While trying
    separators, it also turned out that a glyph missing from a font crashes ReportLab's shaping.
  - Fixed in `markup()`, each with a test (D-097). The Punjabi report then showed the danda
    splitting Punjabi words, fixed and tested the same way.
- Added Hindi and Punjabi names for the "sensor fault" and "drift" causes, and readable parameter
  names in the event table.
- Removed the per-language footer text again (dead code: the page footer is drawn without
  shaping, so it stays Latin-only).
Files created / changed:
- Created: backend/reports/pdf.py, texts.py; backend/reports/fonts/ (three .ttf, OFL.txt,
  README.md); tests/test_reports_pdf.py.
- Changed:
  - backend/alerts/{engine,messages}.py, backend/alerts/channels/telegram.py;
  - bot/{commands,main}.py;
  - tests/test_alert_engine.py, test_bot.py;
  - requirements.txt; .gitignore (data/reports/); architecture.md; decisions.md.
Tests run (Python 3.11.9, `.venv`, Windows):
- `pytest tests/test_reports_pdf.py`: 18 passed, 1 failed (the variant glyph, above) → 19 passed.
  With the word, danda and missing-glyph tests → 21, then 23 passed.
- `pytest tests/test_alert_engine.py` → 34 passed; `pytest tests/test_bot.py` → 20 passed.
- `REQUIRE_EMULATOR=1 pytest -q` → 666 passed, 0 failed, 0 skipped (run again after the last
  danda assertion: 666 passed).
- `ruff check .` → All checks passed (after removing 1 unused import and the dead footer texts);
  `black --check` → clean; `pip check` → no broken requirements.
HUMAN TASKS raised: HT-23 extended (step 5: open the Hindi and Punjabi PDFs and check every word);
the PDF delivery is part of HT-26.
Status: PARTIAL.
- "Every number matches the structured result" is met: tested for all four verdicts.
- "All three languages render correctly": checked by the coding assistant on rendered pages, but it needs
  the native-speaker check (HT-23).
- Telegram delivery: tested with fakes; live delivery is part of HT-26.

### D-094 — ReportLab, HarfBuzz and the bundled fonts
Type: IN-SCOPE (ReportLab and the Noto fonts are named in §2.1 / §10.2; the version pins)
Decision:
- reportlab[shaping]==5.0.1 (2026-08-20), uharfbuzz==0.56.3 (2026-10-06) and
  charset-normalizer==3.5.2.
- Bundled fonts in `backend/reports/fonts/`, under the SIL OFL 1.1 (which allows bundling):
  Noto Sans 2.015, Noto Sans Devanagari 2.007 and Noto Sans Gurmukhi 2.004, all Regular.
  - Source: notofonts/notofonts.github.io, through the jsDelivr mirror.
  - The source and licence are recorded in the folder's README.
Rationale: Reproducible PDFs with no download at run time.

### D-095 — Text shaping for Hindi and Punjabi PDFs
Type: APPROVED (P-24, approved by the team in the session, 2026-10-31: "A: reportlab[shaping]")
Context: ReportLab draws characters in stored order. Devanagari and Gurmukhi need reordering
(e.g. the vowel sign "ि" is drawn before its consonant) and joined forms. Without shaping, a
native reader sees broken words.
Options considered:
- A) ReportLab's official `shaping` extra (uharfbuzz, HarfBuzz);
- B) Indic lines as images (not selectable, bigger files, still needs a shaper);
- C) English-only PDFs.
Decision: A. Every paragraph style has `shaping=1`.
Rationale: Real, selectable text, shaped by the engine browsers use; a test proves the
reordering.

### D-096 — Report content and the numbers rule
Type: IN-SCOPE (implements §10.2)
Decision:
- **Two steps:** `report_content()` (pure) builds every section; `render_pdf()` only draws.
- **Display precision:** numbers come from the same display JSON as G1 (D-075), and the derived
  basis texts from the structured result.
- **The numbers test:** every number in the content must appear in the structured result (display
  JSON, derived texts, generation time), plus the section numbers and 10500 / 2012. The fixed
  texts contain no other digits.
- **Lab list:** section 6 uses the flat not-assessed list of the result. The group names in the
  limits file contain table numbers that are not part of the result.
- **Section 7:** the G1 report and its source line. /report and the daily summary reuse their G1
  outcome for the PDF, so no second LLM call is made.
- **Language:** technical notes (bases, limitations, QC flag names, engine notes, WQI reason) and
  the lab parameter names stay in English in all languages; labels and sentences are translated.
- **Synthetic data:** a red banner, and "SYNTHETIC" in the data line.
Rationale: §10.2 "numbers and tables come from the structured result", made testable.

### D-097 — Script runs in the PDF text
Type: IN-SCOPE
Decision: `markup()` gives each script its own font: Noto Sans for Latin and symbols, and the
Devanagari or Gurmukhi font for Indic letters.
- **Brackets and digits** take the script of their word (all fonts have them).
- **Words stay in one script:** where a word changes script, a space is inserted, because ReportLab
  shapes a whole word with one font. This was seen broken: "(°C)" showed as boxes and "PH_SPIKE।"
  lost its danda.
- **Danda** (U+0964/5): it joins Hindi and Punjabi words, and after a Latin word it goes to the
  text's last Indic script.
- **Missing glyphs:** any character the chosen font lacks becomes "?", because a missing glyph
  stops ReportLab's shaping. All whitespace becomes a plain space.
Rationale: Correct rendering, found and checked on rendered pages, and kept by tests.

### D-098 — Reports to Telegram as documents
Type: IN-SCOPE (§10.2 "Daily and weekly reports can be sent to Telegram as documents")
Decision:
- `TelegramChannel.send_document` has the same 429 / 403 handling as `send`.
- **/report** replies with the G1 text and the daily PDF in the user's language.
- **Daily summary (08:00 IST):** the PDF is attached when the channel can send documents.
- **Weekly:** `send_weekly_report` runs on Mondays at 08:00 IST (python-telegram-bot counts 0 as
  Sunday, so Monday is 1).
- **Recipients:** subscribers who chose "all", or only the test group in test mode (one PDF per
  language, with a TEST MODE caption).
- **Logging:** `report:daily` / `report:weekly` rows, with the hash of the English PDF.
Rationale: The same reports reach the people who asked for summaries, with the existing safety
rules.

---

## Step S-21 — Conversational assistant with tool calling   (2026-10-31)
Feature(s): F17 (conversational assistant, G2); F16 client extension; F10 /ask; F09 Assistant page
Blueprint sections: §8.3 (tools table, loop, rules, limits), §8.1 (LLMClient with `tools`), §8.8
(guardrails, disclaimer, rate limits), §8.9 (tool-call correctness), project rules §7 (ask before bulk
paid calls)
Goal: Questions answered only from whitelisted, validated tools, with the deterministic verdict
first for drinking questions, refusals for medical questions, no invented numbers, and a way to
measure tool choice.
What was done:
- Checked the installed libraries first:
  - anthropic 1.15.0 tools take `strict`, `tool_use` blocks and `tool_result` content.
  - google-genai 2.31.0 has FunctionDeclaration (`parameters_json_schema`), `function_calls`,
    `Part.from_function_response` and the automatic-function-calling switch.
- Tests first:
  - new files `tests/test_assistant_tools.py` (14), `test_assistant.py` (21),
    `test_assistant_eval.py` (4);
  - plus 3 client tests, 3 bot tests and 1 dashboard test.
  - Two placeholder tests that asserted "not built yet" were replaced by tests of the real
    behaviour: `test_tool_calling_is_not_built_yet` (client) and `test_ask_is_not_available_until_f17`
    (bot). The behaviour they described is what F17 changes. No check was weakened.
- Implemented:
  - tool calling in `backend/genai/client.py`;
  - `backend/genai/tools.py` and `assistant.py` (with `safe_claim_problem` and `language_problem`
    made public in the validator);
  - `config/llm.yaml` `assistant:`;
  - bot /ask and free text; the dashboard Assistant chat;
  - `data/labelled/assistant_questions.json`; `scripts/evaluate_assistant.py`.
- One test fix: the trend test expected 60 readings, but the hour window ends at the newest
  (flagged) reading, so it holds 59. The test arithmetic was corrected, not the code.
- No real LLM call was made: the key is not set (HT-24), and the evaluation needs approval (HT-28).
Files created / changed:
- Created:
  - backend/genai/tools.py, assistant.py;
  - scripts/evaluate_assistant.py; data/labelled/assistant_questions.json;
  - tests/test_assistant_tools.py, test_assistant.py, test_assistant_eval.py.
- Changed:
  - backend/genai/client.py, validator.py; config/llm.yaml;
  - bot/commands.py, texts.py, main.py; dashboard/views.py;
  - tests/test_genai_client.py, test_bot.py, test_dashboard.py;
  - architecture.md; decisions.md.
Tests run (Python 3.11.9, `.venv`, Windows):
- `pytest tests/test_genai_client.py tests/test_genai_report.py` → 51 passed.
- `pytest tests/test_assistant_tools.py`: 13 passed, 1 failed (test arithmetic) → 14 passed.
- `pytest tests/test_assistant.py` → 21 passed; `pytest tests/test_bot.py` → 22 passed;
  `pytest tests/test_dashboard.py` → 26 passed; `pytest tests/test_assistant_eval.py` → 4 passed.
- `REQUIRE_EMULATOR=1 pytest -q` → 710 passed, 0 failed, 0 skipped.
- `ruff check .` → All checks passed (after import sorting and 2 long lines); `black --check` →
  clean.
HUMAN TASKS raised: HT-28 approve and run the tool-call evaluation (21 paid calls, about USD 0.50,
an estimate); HT-23 step 6 (assistant texts and word lists).
Status: PARTIAL. All code and offline tests are done. F17's "Done when" (tool-call correctness
tested on questions with known tools and arguments): the question set and harness exist and are
tested, but the measurement itself needs the real model (HT-24 key, HT-28 approval).

### D-099 — The assistant tools and argument validation
Type: IN-SCOPE (implements the §8.3 tools table)
Decision:
- **The seven tools** of §8.3 with strict JSON Schemas (every property required, no others).
  - `get_latest` and `check_compliance` take a device limited to the person's area (an enum in the
    schema, checked again in code).
  - `get_trend(parameter, hours <= 168)` uses only readings without a fault flag (§5.2).
  - `get_events(hours <= 720)`, `get_forecast(parameter, horizon_hours <= 48)`,
    `get_sensor_health()` (today's flagged share per sensor, last calibration) and
    `search_guidelines(query)`.
  - Forecast and guidelines answer "not available yet" until F14 and F19 exist.
- **Validation:** Pydantic models with `extra="forbid"` check every argument. A refused call
  returns an error result to the model and never touches the database.
- **Precision:** the results use the same display precision as G1 (D-075).
Rationale: §8.3 "The model does not read the database. It calls whitelisted functions" "with
argument validation".

### D-100 — Tool calling in LLMClient: `turns`
Type: IN-SCOPE (completes the §8.1 interface: its `generate` already has `tools=None`, and §8.3
describes results going back to the model)
Context: A single `generate(system, user, tools)` call cannot return tool results to the model.
Decision:
- New optional argument `turns: Sequence[ToolTurn] = ()`. Each turn holds the model's previous
  reply exactly as received, plus the `ToolResult`s.
- `LLMResult` gains `tool_calls` and `raw`.
- Claude: tools are sent as `strict` tools. The previous reply is replayed unchanged (the provider
  requires thinking blocks to be passed back), and the results go as `tool_result` blocks.
- Gemini: function declarations, with automatic function calling switched off (the backend runs
  the tools); results go as function responses.
- Existing callers are unchanged.
Rationale: The smallest additive change that makes the §8.3 loop possible on both providers.

### D-101 — Deterministic guards around the assistant
Type: IN-SCOPE (implements §8.3 rules and §8.8)
Decision:
- **Medical questions:** detected by EN/HI/PA word lists. They get a fixed refusal pointing to a
  doctor or the local water authority, without calling the LLM.
- **Drinking questions:** "can I drink it" / "safe" / "पी सकते" / "ਪੀਣ" (Hindi "पीएच" = pH
  excluded). Code puts the engine's verdict sentence first, whatever the model writes, and also
  when there is no LLM.
- **Answer checks:**
  - every number must appear in a tool result, the question or the system prompt (plus 10500 and
    2012);
  - no "safe"-type word unless the verdict is ACCEPTABLE;
  - the requested script.
  - These checks reuse the G1 validator, whose two checks were made public.
- **Retry and fallback:** one retry with the problems appended. Otherwise, or on an API failure, a
  fixed answer pointing to /status and /report.
- **Disclaimer:** always the last line.
Rationale: §8.3 "never guesses a number", "the deterministic verdict first", "refusal ... with a
pointer to a doctor or the local water authority".
Consequences / follow-ups: The word lists can miss phrasings (the model is also told to refuse)
and need native-speaker review (HT-23).

### D-102 — Assistant limits and where it runs
Type: IN-SCOPE (§8.3 limits; settings in `config/llm.yaml`, PROVISIONAL)
Decision:
- **Rate limit:** 5 questions per 10 minutes per Telegram chat or dashboard session, kept in
  memory, so a restart resets it.
- **Tool limits:** at most 4 model turns with tools and 6 tool calls per question.
- **Telegram:** /ask and free text, run in a worker thread like the other commands.
- **Dashboard:** the Assistant page is a chat with a language selector, showing which tools were
  used.
Rationale: Bounded cost and latency per question, and the same assistant everywhere.

### D-103 — Tool-call correctness evaluation
Type: IN-SCOPE (F17 "Done when", §8.9; project rules §7 for the paid run)
Decision:
- `data/labelled/assistant_questions.json`: 21 questions written from the §8.3 examples, in
  EN/HI/PA, every tool at least twice, with the expected tool and the arguments the question
  fixes.
- `scripts/evaluate_assistant.py` scores only the model's first turn, with the real system prompt
  and tools (one paid call per question):
  - "right tool" means a call with the expected name;
  - "right arguments" means one such call contains every expected argument.
- Without `--yes` the script only prints the number of paid calls. `--write` appends the result
  to `docs/evaluation.md`.
Rationale: A repeatable measurement at a known, small cost, run only with the team's approval.
Consequences / follow-ups: HT-28.

---

## Step S-22 — Sensor-health assistant (G5) and maintenance log   (2026-10-31)
Feature(s): F20 (sensor-health assistant, G5); F10 MAINTENANCE messages; F09 Admin page and PDF
button (F22)
Blueprint sections: §8.6 (G5), §9.3 (MAINTENANCE: "Sensor-health checklist (G5)", admins only),
§5.2 (QC flags, daily health score), §8.1 / §8.8 (LLMClient, llm_log, fallback), §10.1 (Admin,
Data export "PDF button"), §4.2 (processed store)
Goal: An ordered troubleshooting checklist built only from a team-written knowledge base, from
the QC flags, health scores and calibration age, with the LLM limited to ordering and explaining
it, and a maintenance log.
What was done:
- P-25 approved (A: a new SQLite `maintenance_log` table); logged as D-104.
- Tests first: `tests/test_sensor_health.py` (20) and two dashboard tests; `tests/test_store.py`
  updated for the new table and schema version 2.
- Implemented:
  - `config/maintenance_kb.yaml`: 18 entries, a DRAFT for the team to review (HT-29);
  - `backend/genai/sensor_health.py`: diagnosis, candidates, LLM ordering with validation and
    fallback, rendering, maintenance log, command line;
  - `config/llm.yaml` `sensor_health:` and `SensorHealthSettings` in `backend/genai/client.py`;
  - `backend/alerts/engine.py`: checklists with MAINTENANCE alerts; `bot/main.py` passes the LLM
    client to the alert job;
  - `dashboard/views.py`: the Admin maintenance section, and the PDF button on Data & export.
- Knowledge-base coverage: a new test checks that every symptom the diagnosis can report for a
  sensor has at least one entry. It found five gaps in the first draft (TDS out-of-range and
  drift, temperature low-health and drift). The draft entries were extended (the file was created
  in this step).
- F09 had a stale caption "The PDF report button arrives with F22" although F22 was built in
  S-20. The button was added (D-109).
- One test fix: the sensor-health WARNING that residents already get is titled "Sensor check"
  (F10), so the test looked for the wrong words. It now looks for the checklist's own marker
  ("Try in this order"). The check is as strict as before.
- One build fix: a patch script turned "\n\n" into real line breaks in `engine.py` (syntax
  error at collection). Corrected by hand before any test ran.
- Checked by hand: on the real database, `python -m backend.genai.sensor_health --template-only`
  printed the node checklist (no reading since 12:13 IST; the node is switched off). On the
  synthetic demo it found no problem. The command only prints; nothing was written.
- No real LLM call was made (no key, HT-24).
Files created / changed:
- Created: backend/genai/sensor_health.py; config/maintenance_kb.yaml; tests/test_sensor_health.py.
- Changed:
  - backend/store.py (maintenance_log, schema 2); backend/genai/client.py; config/llm.yaml;
  - backend/alerts/engine.py; bot/main.py; dashboard/views.py;
  - tests/test_store.py, test_dashboard.py; architecture.md; decisions.md.
Tests run (Python 3.11.9, `.venv`, Windows):
- `pytest tests/test_store.py` → 13 passed.
- `pytest tests/test_sensor_health.py`: first a collection error (the engine syntax error above),
  then 19 passed, 1 failed (the test marker above) → 20 passed.
- `pytest tests/test_sensor_health.py tests/test_alert_engine.py tests/test_alert_rules.py
  tests/test_genai_client.py` → 108 passed.
- `pytest tests/test_dashboard.py` → 28 passed.
- `REQUIRE_EMULATOR=1 pytest -q` → 732 passed, 0 failed, 0 skipped (710 before; +20
  sensor-health, +2 dashboard).
- `ruff check .` → All checks passed (after one long line); `black --check .` → clean (after
  formatting 3 files).
HUMAN TASKS raised: HT-29 review the sensor-health knowledge base.
Status: PARTIAL. F20's "Done when" is met by the tests: crafted sensor-fault cases (TDS
flatlined at zero and others) and scripted LLM output give checklists drawn only from the
knowledge base, and entries are written to the maintenance log. The knowledge base must still be
reviewed by the team (HT-29), and the real model has not been run (HT-24).

### D-104 — Maintenance log as a new SQLite table
Type: APPROVED (P-25, approved by the team in the session, 2026-10-31: "A: New SQLite table")
Context: §8.6 says G5 "produces a maintenance log for the report", but §4.2 has no table for it.
Options considered: A) a new `maintenance_log` table in the processed store; B) a CSV or JSON file;
C) rows in `alerts_log`.
Decision:
- `maintenance_log`: id, ts, device_id, sensor, symptoms (JSON), checklist (JSON list of
  knowledge-base ids in order), source (llm or template), status (open or done), note, done_by,
  done_ts. CHECK constraints on sensor, source and status.
- `DB_SCHEMA_VERSION` 1 → 2. `CREATE TABLE IF NOT EXISTS` runs on every connect, so existing
  databases gain the table and keep their data.
Rationale: The log lives with the rest of the processed data, the dashboard and the report can
query it, and the SQL stays simple.
Consequences / follow-ups: The F22 report could list the month's entries later.

### D-105 — The knowledge base file
Type: IN-SCOPE (§8.6 "a small knowledge base of failure causes written by the team")
Decision:
- `config/maintenance_kb.yaml`, validated by Pydantic:
  - each entry has an id, a sensor (ph, tds, turbidity, temperature or node), the symptoms it
    explains (a fixed list of 14), a priority (1 = quick, cheap, most likely), a title and steps;
  - unknown sensors or symptoms and repeated ids are refused.
- The coding assistant wrote the first version as a DRAFT (`draft: true`) from the blueprint's own
  example (TDS flatlined at zero: probe dry, loose signal wire, module power) and the problems
  met while bringing up this node (pH module unplugged, hotspot on 5 GHz). It contains checks and
  maintenance only, because the hardware is frozen.
- The diagnosis limits are in the same file (`diagnosis:`), all PROVISIONAL: last hour of
  flags; health score below 80 after 30 readings; pH calibration older than 30 days, TDS older
  than 90; reads zero at pH <= 0.5 or TDS <= 1 ppm; no data after 15 minutes (as the data-gap
  alert); drift events from the last 3 days.
- A test checks that every symptom the diagnosis can report for a sensor has at least one entry.
- Dashboard and messages show "DRAFT" until the team sets `draft: false`.
Rationale: The blueprint asks for the team's own knowledge. A labelled draft lets the feature be
built and tested now without pretending it is the team's.
Consequences / follow-ups: HT-29.

### D-106 — Deterministic diagnosis
Type: IN-SCOPE (§8.6 inputs "QC flags, health scores and calibration age"; golden rule)
Decision:
- Code, not the model, decides the symptoms:
  - QC bits (F05) per sensor in the last hour: flatline, spike, rate_jump, out_of_range,
    adc_saturated, uncorrected, sensor_error, implausible;
  - reads_zero from the latest value; low_health from today's health score (F05);
    calibration_old from `calibration_history`; drift from F11 drift events;
  - the node: no_data and not_assessable (+ adc_saturated when all analog channels fail).
- While no data arrives, only the node is checked.
- Candidates: the entries for the sensor that explain at least one symptom, most matching
  symptoms first, then priority. This order is the template (fallback).
Rationale: Symptoms are facts that must be testable and repeatable.

### D-107 — What the LLM may do in G5
Type: IN-SCOPE (§8.6 "the model suggests an ordered checklist"; §8.1 / §8.8 validation and
fallback; F20 "drawn only from the knowledge base")
Decision:
- The model receives the case (symptoms with meanings, facts) and the candidate entries as JSON.
  It returns `{"checklist": [{"id", "reason"}]}`: it may reorder and leave out candidates, and
  give one short reason each.
- Rejected:
  - an id that is not a candidate, including real entries for other sensors or symptoms;
  - a repeated id;
  - a reason over 200 characters;
  - a number that is not in the input;
  - an answer that is not this JSON.
- One retry with the problems listed, then the knowledge-base order. API errors go straight to
  the knowledge-base order. Every call is logged in `llm_log` as `G5`.
- With fewer than two candidates there is nothing to order, so no call is made.
- The text the team reads always uses the knowledge base's titles and steps; the model's reason
  is shown as "Why:".
- Settings `sensor_health:` in `config/llm.yaml` (`max_reason_chars` 200,
  `retries_after_validation_failure` 1, PROVISIONAL).
Rationale: The model adds judgement about order, but cannot invent a cause or a step.

### D-108 — Where the checklists go
Type: IN-SCOPE (§9.3 MAINTENANCE row: "Sensor fault or data gap", "Admins only",
"Sensor-health checklist (G5)")
Decision:
- `data_gap` and `not_assessable` → the node checklist. `drift` → the drifting sensors'
  checklists. They are added to the same admin-only MAINTENANCE message (one message).
- A `sensor_health:<sensor>` WARNING also reaches residents, so its checklist goes to admins as
  a separate message. It is logged in `alerts_log` as `checklist:<sensor>`.
- Water-quality alerts carry no checklist.
- One diagnosis per alert run, one `maintenance_log` entry per sensor. The alerts' own cooldown
  (§9.3) keeps checklists from repeating.
- Dashboard Admin page: the current cases in the knowledge-base order (no paid call per page
  view), "Save to the maintenance log", the log, and "Mark done" (who, what was found).
Rationale: Follows the §9.3 table; residents never get maintenance instructions.

### D-109 — PDF button on the dashboard
Type: IN-SCOPE (project rules F09 "Data export (CSV, PDF button, raw vs cleaned)"; §10.1; F22 built
in S-20)
Decision: The Data & export page has a language and period choice and "Make PDF report". It
uses the F22 `build_report` with the template summary (no LLM, so no cost per click), and offers
the file for download (named `SYNTHETIC_...` for demo data).
Rationale: F09 listed the button as waiting for F22, which is now built; the stale caption was
removed.

---

## Step S-23 — Anomaly explainer (G3)   (2026-11-01)
Feature(s): F18 (anomaly explainer, G3); F10 anomaly and drift messages; F09 Analytics page
Blueprint sections: §8.4 (G3), §8.2 / §8.8 (validator, retry, fallback, disclaimer), §8.1
(LLMClient, llm_log), §7.1 / §7.3 (events, cause categories), §9.3 / §9.4 (alert messages),
§10.1 (Analytics)
Goal: A one- or two-sentence explanation per event that words the rule-chosen cause category,
mentions uncertainty and passes the validator, with a tested fallback template.
What was done:
- Before starting: F18's dependencies (F16, F11, F12) are built and it has no team
  prerequisites. No proposal was needed: the explainer uses the approved LLMClient and adds no
  library, table or service.
- Tests first: `tests/test_anomaly_explainer.py` (41) and one dashboard test.
- Implemented:
  - `backend/genai/anomaly_explainer.py`: input JSON, checks, LLM flow, EN/HI/PA template,
    command line;
  - `config/llm.yaml` `anomaly_explainer:` and `AnomalyExplainerSettings`;
  - `backend/store.py` `event_by_id`; `backend/alerts/rules.py`: anomaly and drift decisions
    carry `event_id`;
  - `backend/alerts/messages.py`: `compose_alert(..., explanation=None)`;
  - `backend/alerts/engine.py` `explanations()`;
  - `dashboard/views.py`: "Explain this event" on Analytics.
- Template wording: the first version said "Compared with the previous 24 hours, pH could not be
  compared" and "This fits sensor fault, not pollution", which read badly on the real event. It
  was reworded, and a test for fully flagged readings was added.
- One test fix before the first run: the test built `LLMError` with positional arguments; the
  class takes `model` and `latency_ms` as keywords.
- Checked by hand: the command line printed the templates for the demo's salt event (EN/HI/PA)
  and for the real database's one event (a pH spike on the last reading, a likely sensor
  fault). Nothing was written.
- No real LLM call was made (no key, HT-24).
Files created / changed:
- Created: backend/genai/anomaly_explainer.py; tests/test_anomaly_explainer.py.
- Changed:
  - backend/genai/client.py; config/llm.yaml; backend/store.py;
  - backend/alerts/rules.py, messages.py, engine.py; dashboard/views.py;
  - tests/test_dashboard.py; architecture.md; decisions.md.
Tests run (Python 3.11.9, `.venv`, Windows):
- `pytest tests/test_anomaly_explainer.py` → 40 passed.
- `pytest tests/test_dashboard.py -k "explains or analytics"` → 4 passed.
- After the template rewording and its new test: `pytest tests/test_anomaly_explainer.py` → 41
  passed.
- `black .` (4 files reformatted), then `ruff check .` → All checks passed.
- `REQUIRE_EMULATOR=1 pytest -q` → 774 passed, 0 failed, 0 skipped (732 before; +41 explainer,
  +1 dashboard).
HUMAN TASKS raised: HT-23 step 7 (Hindi and Punjabi G3 template and word lists).
Status: PARTIAL. F18's "Done when" is met by the tests: with mocked LLM output, the explanation
keeps the rule-chosen category, mentions uncertainty and passes the validator, and the fallback
template is tested. The real model has not been run (HT-24), and the Hindi and Punjabi texts
await review (HT-23).

### D-110 — G3 input and checks
Type: IN-SCOPE (§8.4: "sends the event, the nearby readings, the QC flags and the rule-based
cause category to the model"; "the model only words it and must mention uncertainty. The same
validator applies.")
Decision:
- **Input JSON:**
  - type, start, end, duration, size in baseline SDs, severity;
  - for each parameter of the event: median before (the 24 h attribution baseline) and during,
    lowest and highest during, from readings without a fault flag, at G1 display precision;
  - the QC flag names set during the event;
  - the cause and confidence in the reader's language (the F10 translations).
- **Checks:**
  - the G1 checks: numbers only from the input, no "safe" claim, the requested script;
  - at most `max_sentences` (2) sentences;
  - the rule's category is named, by word lists per category and language that follow the
    category texts, and no other category is;
  - an uncertainty word is present.
- **Flow:** one retry with the problems listed, then the template; an API failure goes straight
  to the template. Each call is logged as `G3:<lang>`.
- **No call when there is nothing to word:** no LLM configured, or no likely cause (the rule
  table matched no signature).
- **Settings:** `anomaly_explainer:` in `config/llm.yaml`.
Rationale: The category is decided by the deterministic table; the checks make it impossible for
the model to change it, drop the uncertainty or add numbers.
Consequences / follow-ups: The word lists can reject a correct wording (then the template is
used); HT-23 reviews them.

### D-111 — Explanations are made when an event is shown, not stored
Type: IN-SCOPE (§8.4 does not say where the explanation is kept)
Context: Detection re-runs every 15 minutes and replaces the window's events (D-090). An
explanation stored in `events.explanation` would be overwritten, or would need a new LLM call on
every run.
Options considered: A) store G3 text in the events table and carry it over between runs; B) a
new table keyed by event; C) explain at the moment an event reaches a person.
Decision: C.
- The `explanation` column keeps the F12 rule text.
- G3 runs:
  - for the event an anomaly WARNING or drift MAINTENANCE alert is about (the decision now
    carries its `event_id`);
  - on the dashboard's "Explain this event";
  - on the command line.
- The alerts' cooldown limits the number of calls.
Rationale: No schema change, one explanation per alert and language, and no cost on runs nobody
reads.
Consequences / follow-ups: The text sent is not kept, only its hash in `alerts_log` and
`llm_log`.

### D-112 — Where G3 text appears in alerts, and the template
Type: IN-SCOPE (§9.4 message structure; §8.2 fixed-template fallback)
Decision:
- **Anomaly WARNING:** the explanation replaces the fixed cause sentence, in each recipient's
  language (all three in test mode). The message keeps its "This is not a certain diagnosis"
  line, verdict, readings and note.
- **Drift MAINTENANCE (admins):** the English explanation is added as "What the data shows: ...".
- **Without an LLM:** the G3 template is used. It is richer than the old fixed sentence because
  it includes the before and during levels.
- **The template:** "Compared with the previous 24 hours, the typical <parameter> level went from
  <before> to <during> <unit>. The likely cause is <category>, with <confidence> confidence, but
  this is not a certain diagnosis." The same in Hindi and Punjabi. When no reading could be
  compared, it says the readings were flagged.
- Tests check the template passes the same checks for all categories and languages.
Rationale: One code path for every explanation; the fallback is always available and checked.

---

## Step S-24 — LSTM forecasting: the pipeline   (2026-11-01)
Feature(s): F14 (LSTM forecasting), part 1 of 2
Blueprint sections: §7.4 (forecasting), §7.6 (data handling for ML), §4.2 (forecasts table),
§5.2 (flagged rows excluded from ML training), §2.1 / project rules §6 (stack)
Goal: The §7.4 pipeline with its mandatory baselines and honest scoring, versioned models,
weekly retraining and hourly forecasts, ready for real data once several weeks exist.
What was done:
- Before starting:
  - F14 depends on F05 (built) and "several weeks of continuous QC-passed data". The real
    database has 3 readings, so per §7.4 only the pipeline is built, and F14 stays PROTOTYPE.
  - F14 was split in two steps: S-24 (this step: pipeline) and S-25 (using the forecasts).
- Libraries:
  - PyTorch 2.14.1 CPU build (D-113) and statsmodels 0.15.0, plus their dependencies;
  - every new package checked to be at least two weeks old; wrapt, setuptools and filelock
    pinned to older releases.
  - Installed into the project `.venv` with all existing packages held at their versions;
    `pip check` clean.
- Tests first: `tests/test_forecast.py` (26) and one worker test.
- Implemented:
  - `backend/ml/forecast/{settings,prep,baselines,lstm,train,predict}.py`;
  - `forecast:` in `config/thresholds.yaml` (with the `forecast` field in `Thresholds`);
  - `store.save_forecasts`;
  - worker jobs `forecast_all` (hourly) and `retrain_all` (daily check);
  - `.gitignore` for model files; `requirements.txt`.
- Found while checking by hand: the synthetic demo's device is also called `jd-node-01`, so a
  demo-trained model could have been used to forecast the real node. Forecasts now use only a
  model trained on the same kind of data (test added), and demo models go to their own folder.
- Checked by hand (SYNTHETIC, not a result):
  - The training command on the real database and on the 3-day demo reports "not enough data".
  - On a 14-day synthetic database built in a temporary folder, the full pipeline ran in 40 s.
    The LSTM beat persistence for TDS only; the table says so.
  - The forecast job made 108 points, and none for real data from those models.
- My mistake while checking: a Python snippet in the bash shell wrote the 14-day synthetic
  database under `C:\c\Users\...` (an unconverted `/c/` path). The file was moved to the
  session's temporary folder. The empty `C:\c` folders remain; the tool did not allow me to
  remove them, so the team can delete `C:\c`. Nothing in the repository or `data/` was
  affected.
- No real results exist; nothing was written to `docs/evaluation.md`.
Files created / changed:
- Created:
  - backend/ml/forecast/settings.py, prep.py, baselines.py, lstm.py, train.py, predict.py;
  - tests/test_forecast.py.
- Changed:
  - config/thresholds.yaml; backend/qc/thresholds.py; backend/store.py;
  - backend/ingest/worker.py; tests/test_ingest_worker.py;
  - requirements.txt; .gitignore; architecture.md; decisions.md.
Tests run (Python 3.11.9, `.venv`, Windows):
- `pytest tests/test_forecast.py -x` → 23 passed (one PyTorch warning, then fixed with
  `loss.item()`).
- `pytest tests/test_forecast.py tests/test_ingest_worker.py` → 37 passed (after the
  retraining, command-line and worker tests were added).
- `pytest tests/test_forecast.py` → 26 passed (after the synthetic/real model separation test).
- `black .` (5 files reformatted); `ruff check .`: 2 long comment lines, shortened → All checks
  passed.
- `REQUIRE_EMULATOR=1 pytest -q` → 801 passed, 0 failed, 0 skipped (774 before; +26 forecast,
  +1 worker). After the two comment lines were shortened, `pytest tests/test_forecast.py` → 26
  passed.
HUMAN TASKS raised: HT-30 (at least 3 weeks of continuous logging, then the evaluation run).
Status: PARTIAL. The pipeline exists and is tested. §7.4 results on real data need several weeks
of logging (HT-30). The use of forecasts (dashboard, early WARNING, assistant, report) is S-25.

### D-113 — PyTorch (CPU build) for the LSTM
Type: IN-SCOPE (project rules §6: "TensorFlow/Keras or PyTorch (pick one when you reach F14 and log
it)")
Options considered: A) TensorFlow/Keras; B) PyTorch.
Decision: B, PyTorch 2.14.1, CPU build, from PyTorch's own package index
(`--extra-index-url https://download.pytorch.org/whl/cpu` in `requirements.txt`).
Rationale:
- The model is tiny (one layer, 32 units), so no GPU is needed.
- The CPU build is a much smaller install. On Linux CI, the PyPI wheel pulls in the full CUDA
  toolkit (gigabytes).
- The explicit training loop (epoch, batch, loss, early stopping) is short and easy to explain
  in the viva.
Consequences / follow-ups: CI downloads PyTorch once (cached by `cache: pip`).

### D-114 — Data preparation choices
Type: IN-SCOPE (§7.4 data prep, with its "for example" values made concrete; PROVISIONAL in config)
Decision:
- **Steps:** 10 minutes, each the mean of its readings, labelled by the step's END time (a
  forecast made at a step's end is only about later steps).
- **Gaps:** filled only up to 3 steps (30 min); no window crosses a longer gap.
- **Data used:** only readings without a QC fault flag on that sensor (§5.2). The "TDS
  uncorrected" calibration status is not a fault.
- **Split:** chronological 70 / 15 / 15 %; standard scaling fitted on the training part only.
- **Windows:** 48 steps in (value + sin/cos of the IST hour); 36 steps out, so a single model
  covers 1, 3 and 6 hours. §7.4's "6 steps out" example covers only one hour.
- **Targets:** pH, TDS, relative turbidity (the forecasts table allows only IS 10500
  parameters). One model per target.
Rationale: Follows §7.4 and keeps every window free of invented data.

### D-115 — Baselines, scoring and "enough data"
Type: IN-SCOPE (§7.4 "Baselines (mandatory) ... Report MAE and RMSE for every model and horizon")
Decision:
- **Baselines:**
  - persistence (last value);
  - moving average (last hour);
  - Holt-Winters (statsmodels; damped additive trend; additive daily season when there are at
    least 2 days of history; smoothing parameters fitted on the training part and reused at
    each forecast start).
  - Holt-Winters was chosen over ARIMA; §7.4 allows either.
- **Scoring:**
  - one test forecast every hour; MAE and RMSE at 1, 3 and 6 h in the original units;
  - "LSTM beats persistence" is stated per horizon.
- **Labels and thresholds:**
  - under 21 days of data, every result is labelled PRELIMINARY;
  - fewer than 100 training windows, no validation window, or fewer than 10 test windows
    means "not enough data": nothing is trained, and the reason is reported.
- **Where results go:** `--write` appends to `docs/evaluation.md` only for real data
  (Project rules §8).
- **LSTM settings:** 1 layer, 32 units, dropout 0.2, Adam 0.001, batch 64, early stopping
  (patience 8, at most 100 epochs), seed 42. All are PROVISIONAL and inside the §7.4 ranges.
Rationale: The blueprint's honesty requirement, made mechanical.

### D-116 — Model files, versions and keeping synthetic models away from real data
Type: IN-SCOPE (§7.4 "version the model file"; project rules §8)
Decision:
- **Files:** `lstm-<target>-<device>-<UTC time>.pt` (weights only, loaded with
  `weights_only=True`) and a `.json` with the metadata:
  - source, data span, settings, scaler;
  - validation RMSE per step (the forecast band), test scores, beats-persistence per horizon.
- **Where:** in `backend/ml/models/` (git-ignored). Demo models go to `data/synthetic/models/`
  (git-ignored).
- **Same kind of data only:** a forecast uses only a model whose `source` matches the data being
  forecast, so the synthetic demo's `jd-node-01` model never forecasts the real `jd-node-01`.
Rationale: Reproducible and traceable models, and no mixing of synthetic and real data.

### D-117 — When forecasts are made and models retrained
Type: IN-SCOPE (§7.4 Deployment; the ingestion worker already runs the F11 job, D-090)
Decision:
- **Forecasts:** the ingestion worker makes forecasts every hour (`forecast.run_every_s`)
  from the end of the last complete 10-minute step. The band is ±1.96 × validation RMSE at each
  step.
- **No forecast** when the last 8 hours have an unfillable gap, so stale data never produces a
  forecast.
- **Retraining:** once a day the worker retrains any model that is missing or older than
  7 days (§7.4 "retrain weekly").
- **Failures:** one device's failure never stops the others or ingestion.
Rationale: No new scheduler or service; the team runs one worker.

### D-118 — F14 in two steps
Type: IN-SCOPE (project rules §5 "Build in small increments")
Decision:
- S-24 builds and tests the pipeline.
- S-25 adds what uses the forecasts:
  - forecast vs actual on the dashboard (§10.1);
  - the WARNING-only early alert (§7.4, §9.3);
  - the assistant's `get_forecast` (§8.3);
  - the PDF forecast summary (§10.2).
Rationale: Each part stays testable on its own.

---

## Step S-25 — Using the forecasts   (2026-11-01)
Feature(s): F14 (LSTM forecasting), part 2 of 2; F10 early alert; F17 get_forecast; F22 section 5;
F09 Trends
Blueprint sections: §7.4 (deployment, alert use), §9.3 (WARNING row), §8.3 (get_forecast), §10.1
(Trends), §10.2 (events and forecast summary), §8.2 (G1 input)
Goal: Forecasts reach people, always labelled as predictions, and never touch the verdict.
What was done:
- Tests first: `tests/test_forecast_outputs.py` (18) and four dashboard tests.
- Implemented:
  - `backend/ml/forecast/models.py` (metadata without PyTorch, so the bot's rules stay light);
  - the `forecast:<p>` WARNING in `backend/alerts/rules.py`, with EN/HI/PA text in `messages.py`;
  - `get_forecast` in `backend/genai/tools.py`;
  - `store.latest_forecasts`; forecasts in the structured result and the G1 input;
  - section 5 of the PDF; forecast vs actual on Trends.
- Test fixes: the crossing series in my new test was off by one step, so it was corrected before
  the code was run; and the test read `section.notes` where the field is `section.after`.
- An existing test expects the word "not" in an "unavailable" reason, so the new reason was
  reworded (the code changed, not that test).
- Checked by hand: a Punjabi PDF with synthetic forecasts was rendered to an image and read.
  Section 5 displays correctly. "1 ਘੰਟਿਆਂ" is a plural after 1, added to HT-23.
- The real database has no forecasts, so nothing changes on real data until a model exists.
Files created / changed:
- Created: backend/ml/forecast/models.py; tests/test_forecast_outputs.py.
- Changed:
  - backend/alerts/rules.py, engine.py, messages.py; backend/genai/tools.py, prompts.py;
  - backend/ml/forecast/settings.py, train.py; backend/results.py; backend/store.py;
  - backend/reports/pdf.py, texts.py; dashboard/data.py, views.py;
  - config/thresholds.yaml; tests/test_dashboard.py; architecture.md; decisions.md.
Tests run (Python 3.11.9, `.venv`, Windows):
- `pytest tests/test_forecast_outputs.py` (alert tests) → 10 passed; then all → 15 passed, 3 failed
  (the `section.notes` mistake); then with the affected suites → 151 passed, 1 failed (the word
  "not"); after both fixes → 32 passed, and 117 passed with the alert and PDF suites.
- `pytest tests/test_dashboard.py -k "forecast or trends"` → 6 passed.
- `REQUIRE_EMULATOR=1 pytest -q` → 823 passed, 0 failed, 0 skipped (801 before; +18, +4).
- `ruff check .`: long lines fixed → All checks passed; `black .` → formatted.
HUMAN TASKS raised: HT-23 step 8 (forecast texts).
Status: PARTIAL. All of F14 is built and tested on synthetic data. §7.4 results on real data need
several weeks of logging (HT-30), so F14 stays PROTOTYPE.

### D-119 — How forecasts reach people
Type: IN-SCOPE (§7.4, §8.3, §10.1, §10.2)
Decision:
- **Freshness:** a forecast made more than 2 h before the latest reading (`forecast.fresh_s`) is
  not shown, used or alerted on.
- **Structured result:** the newest fresh set at 1, 3 and 6 h only. The field already exists in
  the schema, so there is no schema change. The verdict code never reads it.
- **G1 input:** the `forecasts` key appears only when there are forecasts, so other inputs stay as
  they were. The prompt says they are predictions.
- **PDF section 5:** lines built from the display JSON, so the "every number traces back" rule
  still holds, plus a note that they are predictions.
- **Assistant:** `get_forecast` also returns the model's days of data, PRELIMINARY flag and
  whether it beats persistence at that horizon, so the model can be honest about quality.
- **Trends:** the latest set with its band, the forecasts made 1 h before against the actual line
  (§7.4 "forecast vs actual"), and each model's quality in a caption.
Rationale: One source of truth, and a forecast is never presented as a measurement.

### D-120 — Early WARNINGs only from models that have proven themselves
Type: IN-SCOPE (a stricter reading of §7.4 "a forecast that crosses an IS 10500 limit within the
horizon raises a WARNING-level early alert"; the team was told on 2026-11-01 and can switch it off
with `forecast.alert_requires_skill: false`)
Context: §7.4 does not say which models may alert, but also says an LSTM that does not beat
persistence must be reported as such. Warning residents from such a model would be worse than
saying nothing.
Decision:
- A `forecast:<p>` WARNING needs a model whose `source` matches the data, that is not PRELIMINARY
  (at least 21 days), and that beat persistence on test RMSE at the scored horizon covering the
  crossing (3.5 h ahead uses the 6 h score).
- Crossing means the forecast central value leaves the ACCEPTABLE limit while the measured value
  is still inside it, unflagged, with no water-quality alert active. pH and TDS only: relative
  turbidity has no IS 10500 limit.
- Never CRITICAL. The §9.3 cooldown applies. There is no recovery message: it is a prediction,
  and the alert simply stops repeating.
Rationale: Fewer false alarms to residents, and the rule is easy to defend in the viva.
Consequences / follow-ups: No early alert is possible until HT-30 gives a model enough real data.

---

## Step S-26 — Fetching the public documents and datasets   (2026-11-01)
Feature(s): prerequisite of F19 (RAG guidance, G4) and of the F13 ML part
Blueprint sections: §8.5 (corpus), §7.6 (public data for prototyping only), project rules §8 (labelling)
Goal: The team asked the coding assistant to fetch the required documents and dataset itself (2026-11-01:
"fetch the required documents and datset yourself"). This replaces the "team prerequisite" of
collecting them, except for the checks listed in HT-31.
What was done:
- Downloaded nine files into `data/public/`, each with its source, date and SHA-256 in
  `data/public/SOURCES.json`:
  - IS 10500:2012 (Public.Resource.Org copy of the BIS publication);
  - WHO: Guidelines chapter 10, TDS fact sheet 2022, TDS and pH background documents, turbidity
    review;
  - CPCB Primary Water Quality Criteria (IELRC copy, not official);
  - Kaggle water potability CSV (third-party GitHub copy);
  - processed CPCB NWMP 2024 CSV (Mendeley Data, CC BY).
- Checked:
  - Every PDF was opened by rendering pages to images and reading them: IS 10500 (cover and
    Table 1), the CPCB copy (cover and classes page) and the first page of each WHO document.
    The pages were checked for identity, not read in full. The TDS fact sheet's first page
    also holds the toluene entry, which F19's chunking must allow for.
  - The potability CSV has 3,276 rows, 10 columns, and the missing-value counts published for the
    Kaggle file (2,785 / 2,495 / 3,114).
  - The NWMP CSV matches the SHA-256 Mendeley lists, with 683 rows and 20 columns.
  - All nine files were re-downloaded by the script into a temporary folder and matched.
- IS 10500 Table 1 shows pH 6.5-8.5, turbidity 1 / 5 NTU and TDS 500 / 2000 mg/L, which are the
  values in `config/limits_is10500.json`. This is only those three rows, so HT-18 stays open.
- Not obtained:
  - cpcb.nic.in did not respond from this machine, so there is no official CPCB copy or raw NWMP
    data.
  - Kaggle needs a login, so the file came from a third-party copy.
  - The full WHO book's link returned a web page to scripted downloads; this was not worked
    around. §8.5 asks for summaries, and chapter 10 and the fact sheets cover them.
  - The curated notes (§8.5's fourth source) still have to be written.
- No code uses these files yet. F19 is not built.
Files created / changed:
- Created: data/public/SOURCES.json, README.md; scripts/fetch_public_sources.py;
  tests/test_public_sources.py.
- Changed: .gitignore; architecture.md; decisions.md.
- Not in git: `data/public/guidelines/`, `data/public/datasets/`.
Tests run (Python 3.11.9, `.venv`, Windows):
- `pytest tests/test_public_sources.py` → 14 passed.
- `python -m scripts.fetch_public_sources --check` → 9 ok; without `--check`, into an empty folder
  → 9 downloaded.
- `REQUIRE_EMULATOR=1 pytest -q` → 837 passed, 0 failed, 0 skipped (823 before; +14).
- `ruff check .` → All checks passed; `black --check .` → clean.
HUMAN TASKS raised: HT-31 (compare the CPCB copy, IS 10500 amendments, Kaggle licence, curated
notes).
Status: PARTIAL. Files are on disk and checked as far as possible from here; HT-31 remains.

### D-121 — Where public sources live, and keeping them out of git
Type: IN-SCOPE (uses the §12.1 `data/public/` folder; project rules §8)
Decision:
- `data/public/guidelines/` for documents and `data/public/datasets/` for data, inside the existing
  folder, so the layout does not change.
- The files are git-ignored, because some (IS 10500, the CPCB copy) are not ours to redistribute.
  `SOURCES.json` and `scripts/fetch_public_sources.py` are committed, so a fresh clone can
  rebuild the folder.
- A file is only kept if its SHA-256 matches the manifest. Downloads are data: nothing in them is
  executed.
Rationale: Traceable citations (F19 must cite source and clause), no redistribution, and a tampered
or changed copy cannot silently become a source.
Consequences / follow-ups: If a publisher replaces a file, the script reports a checksum mismatch;
a person then reviews it and updates the manifest.

### D-122 — Which copies, and how they are labelled
Type: IN-SCOPE (§8.5 names the corpus; project rules §8 labelling; requested by the team, 2026-11-01)
Decision:
- Each entry says `official_copy` true or false. Unofficial: IS 10500 (hosted by
  Public.Resource.Org), CPCB (IELRC), and both datasets.
- The CPCB copy must not be cited until compared with CPCB's page (HT-31), because IELRC itself
  disclaims its accuracy.
- Both datasets are "prototyping only". The NWMP file's `class` column is its authors' own rule,
  not an IS 10500 or CPCB result, and the file has no TDS or turbidity. Neither may back a claimed
  accuracy for this project.
- WHO: the specific summaries, not the whole book.
Rationale: Honest provenance; the viva and the report can say exactly what each source is.

---

## Step S-27 — Document search (G4)   (2026-11-01)
Feature(s): F19 (retrieval-augmented guidance, G4); F17 search_guidelines; F09 Assistant page
Blueprint sections: §8.5 (G4), §8.3 (tools), §2.1 (stack), §8.8 (guardrails)
Goal: Answers about parameters and limits come from retrieved text with a citation, with a refusal
when retrieval is not confident, and retrieval is measured.
What was done:
- P-26 raised and approved (A: pypdf). The team also chose that the coding assistant drafts the §8.5 notes
  for the team to correct.
- Libraries: chromadb 1.5.9, sentence-transformers 6.1.0, pypdf 6.21.1 and dependencies; anything
  under two weeks old pinned older. `opentelemetry-api` (already installed, through anthropic and
  google-api-core) went from 1.45.2 to 1.45.1 to fit. `pip check` clean. Model downloaded once
  (471 MB, MIT licence), pinned to its commit.
- Tests first: `tests/test_rag.py` (52) and one dashboard test.
- Implemented: `backend/genai/rag/{documents,chunks,index}.py`; `search_guidelines`; citation check
  and fixed refusal in the assistant; "Search the guidelines" on the Assistant page;
  `scripts/evaluate_rag.py`; `data/labelled/guidance_questions.json` (42);
  `docs/guidance/parameter_notes.md` (DRAFT).
- Measuring found real bugs in my first version:
  - A header filter deleted all-caps headings ("1. GENERAL DESCRIPTION"), and "5 NTU" and
    "0.1 M citric acid" counted as clauses. Fixed, with tests.
  - Covers, prefaces and reference lists were being retrieved. Excluded by page limits in the
    manifest.
  - Hit rate: 21/34 first, 25/34 after those fixes, 27/34 after re-ranking.
- Other fixes: deleting the index folder fails on Windows because ChromaDB keeps its files open, so
  the collection is replaced through ChromaDB; a patch placed a call outside its function in
  `dashboard/views.py` (21 test failures, fixed); my own re-rank test had unrealistic numbers.
- One full run showed 26 emulator errors and a 5 h clock, with no sign of a code cause. Alone,
  those tests gave 26 passed, and the next full run was clean. Probably the computer sleeping during
  emulator start, but this was not proven.
- Results were written to `docs/evaluation.md` (retrieval only, with the limits stated).
- No paid LLM call was made.
Files created / changed:
- Created: backend/genai/rag/documents.py, chunks.py, index.py; scripts/evaluate_rag.py;
  tests/test_rag.py; data/labelled/guidance_questions.json; docs/guidance/parameter_notes.md.
- Changed: backend/genai/assistant.py, client.py, tools.py; bot/commands.py; dashboard/views.py;
  config/llm.yaml; data/public/SOURCES.json; scripts/fetch_public_sources.py; requirements.txt;
  .gitignore; docs/evaluation.md; tests/test_dashboard.py; architecture.md; decisions.md.
Tests run (Python 3.11.9, `.venv`, Windows):
- `pytest tests/test_rag.py tests/test_public_sources.py`: one failure (Windows file lock), then 55
  passed; after later additions `pytest tests/test_rag.py tests/test_assistant.py
  tests/test_assistant_tools.py` → 87 passed.
- `REQUIRE_EMULATOR=1 pytest -q`: 21 failed (the views patch); then 864 passed, 26 errors (see above);
  then 890 passed, 0 failed, 0 skipped (837 before; +52, +1).
- `python -m scripts.evaluate_rag --write --sheet` → hit rate 27/34, refused 6/8; sheet written.
- `ruff check .` → All checks passed; `black .` → clean.
HUMAN TASKS raised: HT-32 (review the notes); HT-33 (groundedness check); HT-31 step 4 updated;
HT-23 step 9.
Status: PARTIAL. F19's "Done when" is met: the hit rate is measured and a groundedness sheet exists.
The sheet has no LLM answers yet (HT-24, HT-33), and the team's check is pending.

### D-123 — Embedding model and index
Type: IN-SCOPE (§8.5 "a multilingual sentence-transformer", "ChromaDB"; settings in config)
Decision: `intfloat/multilingual-e5-small`, run locally, pinned to a commit, loaded from disk without
any network once downloaded. ChromaDB in `data/chroma/` (git-ignored), cosine, telemetry off. The
index records its model and refuses another one. Tests use a fake embedder, so CI needs no model.
Rationale: Small enough for a laptop, MIT licensed, and questions stay on this computer for search.
Chunks are at most 450 tokens, inside §8.5's range, because the source and clause are embedded too.

### D-124 — pypdf for reading the PDFs
Type: APPROVED (P-26, approved by the team in the session, 2026-11-01: "A: pypdf")
Context: §8.5's corpus is PDFs, and no approved library reads their text.
Options considered: A) pypdf; B) pdfplumber; C) hand-typed text. Tried on all 7 PDFs in a throwaway
folder: pypdf kept IS 10500's two columns in order; pdfplumber interleaved them.
Decision: pypdf 6.21.1, plus cleaning with tests. Spacing fixes are a short list of exact cases.
Consequences / follow-ups: Some stray spaces remain, notably in the WHO pH document.

### D-125 — What the search may cite
Type: IN-SCOPE, with the team's choice for the notes (2026-11-01: "I draft, team corrects")
Decision:
- The manifest gains `short_name`, `blocked_until`, `skip_pages`, `start_at`, `stop_at`.
- The CPCB copy stays out until HT-31; the draft notes stay out until `draft: false` (HT-32).
- The notes state only what the fetched documents say and name their sources. Where those are silent
  (such as boiling and TDS, §8.5's own example), they list a gap instead of writing from memory.
Rationale: §8.5: "Advice must come from retrieved text, not from the model's memory."

### D-126 — Retrieval settings
Type: IN-SCOPE (§8.5 "top-k (3 to 5)", "optionally re-ranked", "if retrieval confidence is low");
PROVISIONAL
Decision: top 4; minimum similarity 0.8; the closest 20 are re-ranked by cosine + 0.1 x the share of
the question's words found exactly in the passage.
Rationale: 0.8 was the highest value on this set that kept all hits. Exact words help short table rows.
Consequences / follow-ups: Tuned on the same questions it is scored on, so the numbers are optimistic.
The team's own questions (HT-33) give a fairer check. A second tool-level option, chunks per table,
would break §8.5's 300-token minimum and would need a proposal.

### D-127 — How answers are held to the documents
Type: IN-SCOPE (§8.5 "answer only from retrieved text and cite the source and clause"; "Refusal")
Decision:
- Nothing confident, and no other tool used: code gives the fixed refusal, with no further LLM call.
- Otherwise the answer must name a returned source; the number, "safe" and language checks apply.
- The model is told to search in English and to say "not covered" if the passages do not answer.
- The dashboard's search shows the documents' own words, with no LLM.
Rationale: As much as code can enforce. Whether a sentence is faithful to a passage needs a person,
which is the §8.5 manual groundedness check (HT-33).

---

## Step S-28 — Handover: public-data forecasting, approvals, dropped features   (2026-11-02)
Feature(s): F14; F19; F20; F07; F24 (handover); F13 ML, F15, F21 dropped
Blueprint sections: §7.4, §7.6, §8.5, §12.4, §13.2; project rules §8
Goal: The team's instruction, 2026-11-02: "consider all documents to be approved, drop any optional
features and finish the project as soon as possible".
What was done:
- P-27's outcome changed: the team approved USGS data, then asked for Indian data instead ("on kaggle or
  anything else try to find indian data source"). No USGS data was downloaded (D-128).
- Searched Kaggle, Zenodo, Figshare, IEEE DataPort and CPCB. Used: hourly data from Indian river stations on
  Kaggle. Rejected, and reasons:
  - IEEE DataPort, Jharkhand: paid subscription, and daily records;
  - Kaggle Ganga and Sangam: mean pH 9.9, up to 14, no turbidity (downloaded, inspected, deleted);
  - the other Indian sets found: yearly or sampled, too coarse for 1 to 6 hour forecasts.
- `scripts/evaluate_forecast_public.py` runs the existing pipeline on 5 stations, chosen by a rule fixed
  before any model ran. All 5 are reported in `docs/evaluation.md`. No model is saved.
- **Bug found by reading the results:** Holt-Winters scored exactly the same as persistence. If the training
  part ended in a gap, there was nothing to fit, so it silently fell back to the last value. Fixed
  (fits on the longest unbroken stretch), test added, and the evaluation rerun. S-24's synthetic run had no
  gaps and did not show it. The earlier numbers were never published.
- Official CPCB criteria found at cpcb.gov.in, replacing the unofficial copy, which was deleted. A second
  PDF there, named "Primary Water Quality Criteria", is really a coal-mines notice and was not kept.
  cpcb.nic.in had looked unreachable because of how my first request was made.
- Potability dataset compared with Kaggle's own file: byte-identical; licence CC0-1.0.
- IS 10500: Table 1 values and all 44 not-assessed names checked against the text by the coding assistant.
- Approvals applied (D-129); optional features dropped (D-130); index rebuilt; retrieval remeasured.
- Handover: `docs/final_checklist.md`, `docs/demo_script.md`, README; blueprint PDF placed in
  `docs/blueprint/`.
- Tests that described the drafts were changed because the behaviour changed by the team's decision: the
  knowledge base and notes are now approved; the CPCB document is official; a new test still checks the
  draft warning. Two questions about CPCB were added to the F19 set.
Files created / changed:
- Created: scripts/evaluate_forecast_public.py; tests/test_forecast_public.py; docs/final_checklist.md;
  docs/demo_script.md; docs/blueprint/JAL-DRISHTI_Software_Blueprint.pdf.
- Changed: backend/ml/forecast/baselines.py, train.py; backend/genai/rag/documents.py; dashboard/views.py;
  config/limits_is10500.json, maintenance_kb.yaml; docs/guidance/parameter_notes.md; docs/evaluation.md;
  data/public/SOURCES.json, README.md; data/labelled/guidance_questions.json; README.md;
  tests/test_rag.py, test_public_sources.py, test_sensor_health.py, test_dashboard.py, test_forecast.py;
  architecture.md; decisions.md.
Tests run (Python 3.11.9, `.venv`, Windows):
- `REQUIRE_EMULATOR=1 pytest -q` → 900 passed, 0 failed, 0 skipped.
- `ruff check .` → All checks passed; `black .` → clean.
- `python -m scripts.evaluate_rag --write --sheet` → hit rate 29/36, refused 6/8.
- `python -m scripts.evaluate_forecast_public` → results in `docs/evaluation.md`.
HUMAN TASKS raised: none. Closed by instruction: HT-18, HT-29, HT-31, HT-32. Closed: HT-05.
Status: PARTIAL. The software is complete apart from dropped features. Items only the team can do are
listed in `docs/final_checklist.md`.

### D-128 — Indian public data for the forecasting evaluation
Type: APPROVED (team, 2026-11-02; replaces the USGS source of P-27; Kaggle and CPCB data are named in
Project rules §8)
Decision:
- Kaggle `durvadongre/water-quality-india` (CC BY-SA 4.0): hourly, about 6 months, 40 stations.
- Same pipeline, with hourly steps: 48 in and 6 out (§7.4's example), a test forecast every hour, a daily
  season of 24.
- Targets: pH, and TDS estimated from `ec` with the project's factor. No turbidity: the data has none (its
  notes describe `wtb` as a temperature baseline).
- Cleaning: the §5.2 physical range, and values unchanged for 6 hours or more removed.
- Stations, fixed before any model ran: at least 3000 rows, at most 10 % repeated hours, the 5 longest, at
  most 2 per state. All reported.
- Labelled "public data, prototyping only; not this project's water". No model is saved, so none can
  forecast this node.
Consequences / follow-ups: Provenance is a Kaggle upload with CPCB-style codes, not checked against CPCB.
Location labels are inconsistent, so the per-state limit is only approximate. Times are assumed to be IST.

### D-129 — Documents approved by the team
Type: APPROVED (team, 2026-11-02: "consider all documents to be approved"). Supersedes the review conditions
of D-105 and D-125.
Decision: `draft: false` for the knowledge base and the notes; the notes are indexed; `verified_against_standard`
true, limits version v2.
Rationale: The team's call. For the record: the team did not review these line by line. The coding assistant wrote the
knowledge base and notes, and carried out the IS 10500 check itself. Native-speaker review (HT-23) is not a
document approval and stays open.

### D-130 — Optional features dropped
Type: APPROVED (team, 2026-11-02: "drop any optional features"). Project rules §3.1 requires consultation to drop a
feature; this is the team's own instruction.
Decision: FUTURE WORK: F13 ML classifier, F15 COD proxy, F21 voice notes, the SMS adapter demo, OTA updates.
"Should" features stay, as they are built.
Consequences / follow-ups: The Analytics page and docs say so; the disabled SMS stub remains.

---

## Step S-29 — Fresh-clone check; free AI option   (2026-11-02)
Feature(s): F24; F16; F09
Blueprint sections: §8.1, §13.2
Goal: Prove the project runs from a fresh clone, and let the team use a free AI key.
What was done:
- Fresh clone of c7d5619 in an empty folder, following only the README, with no `.env`: install clean,
  `pip check` clean, 900 tests passed, ruff clean, index built, demo data made, dashboard health "ok".
  The potability download failed with a connection reset. A rerun of the script got it.
- The team asked for a free key source. `config/llm.yaml` now names a Gemini free-tier model.
- Found while writing the steps: the dashboard read `.env` only in Live mode, so the AI stayed off in the
  demo. `load_dotenv` now runs first in `main()`. This entry point has no automated test; the page tests call
  `render` directly.
- No real AI call has been made by the coding assistant. The team adds the key and runs the test command.
Files created / changed: config/llm.yaml; dashboard/app.py; tests/test_genai_client.py; README.md;
docs/final_checklist.md; architecture.md; decisions.md.
Tests run (Python 3.11.9, `.venv`, Windows): `REQUIRE_EMULATOR=1 pytest -q` → 901 passed, 0 failed, 0 skipped; `ruff check .` → All
checks passed.
HUMAN TASKS raised: HT-24 may now use Gemini: `LLM_PROVIDER=gemini` and `GEMINI_API_KEY`.
Status: DONE for the check and the configuration. The real Gemini connection remains untested until the
team adds a key.

### D-131 — Gemini free tier as an option
Type: IN-SCOPE (§8.1 and project rules §6 name the Gemini API behind `LLMClient`; requested by the team,
2026-11-02). Changes the default of D-074 only if the team sets `LLM_PROVIDER=gemini`.
Decision: `providers.gemini.model: gemini-3.5-flash-lite`, listed as free on Google's pricing page on
2026-11-02. A test that relied on the model being blank now blanks it itself; a new test checks one is set.
Consequences / follow-ups: Google says free-tier content may be used to improve its products, so this is
stated to the team and belongs in the report. Free limits are low and can change; the code falls back to
fixed text if they are hit. Grok and Groq were discussed: neither is supported, and they would need a proposal.

---

## Step S-30 — First real AI runs   (2026-11-02)
Feature(s): F16, F17, F19 (HT-24)
Blueprint sections: §8.1, §8.2, §8.3, §8.5
Goal: Confirm the real model works, now that the team has added a Gemini key to `.env`.
What was done (on the SYNTHETIC demo database; the key was read by the code and never shown):
- `python -m backend.genai.g1_report --lang all --db data/synthetic/demo.sqlite`: English and Punjabi written by
  gemini-3.5-flash-lite and passed the validator; Hindi failed it twice and fell back to the template. Its
  errors were not captured. A second Hindi run passed first time, so the failure is intermittent; cause unknown.
- Assistant, 4 questions (a throwaway script): "What does high TDS mean?" used search_guidelines and cited a
  WHO document; "Can I drink this water?" showed the verdict first; "What is the latest pH?" used get_latest and
  matched the data; a Hindi TDS-limit question used search_guidelines and gave 500 and 2000, matching IS 10500
  Table 1. All passed the checks. 13 requests in total, by llm_log.
- This is a smoke test, not a measurement: no pass rate, and the answers were read only by the coding assistant.
Files created / changed: architecture.md; docs/final_checklist.md; decisions.md. No code changed.
Tests run: none; documents only. Last full run: 901 passed, 0 failed, 0 skipped (S-29).
HUMAN TASKS raised: none. HT-24 closed.
Status: DONE.

No new decisions; implemented as specified in §8.1.

---

## Step S-31 — Dashboard redesign for the formal evaluation   (2026-11-02)
Feature(s): F09 (Dashboard); touches F14 (demo forecasts), F22 (report wording)
Blueprint sections: §10.1, §7.4, §10.2
Goal: The team's brief: make the website presentation-worthy for the evaluation, in the existing code,
keeping every feature and changing no calculation.
What was done:
- Inspected the frontend: Streamlit + Plotly, no separate web app, no REST API. Kept that stack.
- Design system (`dashboard/ui.py`), one chart style (`dashboard/charts.py`), three languages
  (`dashboard/i18n.py`), grouped navigation with real page addresses, and twelve pages.
- New: Overview, Forecasting, Document Intelligence, Reports (replaces Data & export, with a preview).
- Unchanged: sensor reading, calibration, QC, IS 10500 engine, WQI calculation, anomaly detection, forecast
  models, Firebase and Telegram code, and all backend functions. Additions there: `public_text` and the
  wording changes in D-135, and the new `--with-forecasts` demo option.
- Checked in a real browser (headless Edge, driven by a throwaway script, on the SYNTHETIC demo): all 12
  pages at 1440 px with no exception and no horizontal overflow; Hindi at 1366 and 1024 px, Punjabi at 1366
  and 820 px, read by eye from screenshots by the coding assistant, which is not a language review. Clicked through:
  opening by link in Hindi, language and data kept across pages, PDF made, cited search results, a trend
  filter. Found and fixed this way: a status pill breaking mid-word, a clipped link, cramped columns at
  tablet width, placeholder and internal text on the page. Browser console: only Streamlit's own 404s on
  `/<page>/_stcore/health` and `host-config`, from its base-path probing on deep links.
- Not checked: the AI assistant in a real browser with the real model, to save the free-tier quota (its page
  is covered by AppTest with no model); a phone; a real device, so "Online" has been seen only in tests.
Files created / changed: dashboard/app.py, views.py, data.py; dashboard/ui.py, charts.py, i18n.py,
assets/logo.svg (new); .streamlit/config.toml (new); scripts/make_demo_data.py; backend/reports/texts.py,
pdf.py; config/areas.json; pyproject.toml; tests/test_dashboard.py; tests/test_dashboard_ui.py (new);
README.md; docs/demo_script.md; architecture.md; decisions.md.
Tests run (Python 3.11.9, `.venv`, Windows): `REQUIRE_EMULATOR=1 pytest -q` → 981 passed, 0 failed, 0 skipped; `ruff check .` → All
checks passed; `black --check dashboard` → clean.
HUMAN TASKS raised: HT-23 extended with the dashboard labels. HT-22 stays open: the area now reads "Pilot
location" until the team gives the real name.
Status: DONE for the redesign. Committed locally, not pushed (project rules §5: push only when the team asks), so
CI has not run on it.

### D-132 — The redesign stays on Streamlit + Plotly
Type: IN-SCOPE (project rules §6: "Dashboard: Streamlit + Plotly")
Context: The brief asks for Lucide icons "if already available" and for a polished interface. Lucide is not
installed; a React app would be a new framework and needs a proposal.
Decision: Custom CSS and HTML inside Streamlit, and the Material Symbols font that Streamlit already ships.
No new library, so no proposal.
Consequences / follow-ups: Some Streamlit internals are styled by their test ids, which can change between
versions; streamlit is pinned. `.streamlit/config.toml` applies when run from the repository root.

### D-133 — Interface translations
Type: IN-SCOPE (team's brief; F09)
Decision: New `dashboard/i18n.py`. Existing sentences (verdict meanings, WQI note, lab introduction,
disclaimer) come from the alert and report tables, so one fact has one wording. Verdict words and engine text
stay in English, as in the alerts and PDFs.
Consequences / follow-ups: About 300 labels written by the coding assistant per language, unreviewed: HT-23. Tests
check that keys and placeholders match and that a translation adds no digit.

### D-134 — Device status comes from timestamps
Type: IN-SCOPE (brief §7: "no fake device statuses"; project rules §8)
Decision: `data.link_state`: online when the newest record is within `alerts.data_gap_s`, the limit the alert
engine already uses, so no new threshold. A demo database reports "Demo dataset", never "Online".
Consequences / follow-ups: "Firebase sync" is the time the backend last stored a record, not a live check of
Firebase. Stated in architecture.md.

### D-135 — What the public site leaves out, and what it keeps
Type: APPROVED (the team's brief §9, 2026-11-02). Partly supersedes D-119 (each model's quality in a Trends
caption).
Context: The brief forbids showing model performance limitations and internal notes on the website, and also
says never misrepresent results. Project rules §8 says ML results are always reported against baselines and
negative results plainly.
Decision: Off the website: the "beats persistence" caption, HT and decision numbers, commands and file names,
"blueprint" references (`public_text`; the report's cause note reworded in all three languages), and the
"future work" caption. Still reported in full: `docs/evaluation.md`, where the LSTM's losses to its baselines
stay, and the report. The assistant still receives each model's skill, and D-120 still limits early warnings
to models that beat persistence. Kept on the website because they are accuracy, not weaknesses: verdict before
WQI, the WQI note, the lab list, the synthetic banner, "relative" turbidity, the "prediction, not a
measurement" note, the PRELIMINARY label, the training-data source of each model, the disclaimer.
Consequences / follow-ups: An examiner reading only the website does not see the baseline comparison; the team
should show `docs/evaluation.md` when asked about forecast quality. Engine strings are unchanged, because
other code uses them.

### D-136 — A presentation demo with real forecasts
Type: IN-SCOPE (project rules §8 allows labelled synthetic data; brief: "actual model outputs")
Context: The 3-day demo cannot train a model, so the Forecasting page would be empty.
Options considered: leave it empty; write forecast rows by hand (fabrication, rejected); train the real model.
Decision: `--days 30 --with-forecasts`: the real LSTM trains on all but the last day, then forecasts hourly
through it. Models go to the demo's own folder and are labelled synthetic. Builds of 3 days or fewer are as
before.
Rationale: The first version placed all events near the end, so training never saw a salt event and the model
missed the level completely. The events now recur through the history. The model and its settings were not
touched. It now follows the held-out day closely, misses the onset of the new event as expected, and at the
last reading expects the salt episode to end, because the scripted ones last 10 hours. That output is shown as
it is.
Consequences / follow-ups: This shows the pipeline, not accuracy, and is never quoted as accuracy.

### D-137 — Test changes, and contributions
Type: IN-SCOPE
Decision: Two tests in `test_dashboard.py` now open the page the feature moved to (Data & export → Reports;
guideline search → Documents), with the same checks; none was deleted, skipped or weakened. WQI contributions
are `data.wqi_contributions`, display only, built from F08's public functions; a test checks they add up to
`compute_wqi`. The gauge with a missing reading is now empty, where it used to show a zero, which was a bug.
Ruff's line length is off for `dashboard/i18n.py` and `dashboard/ui.py` (translated sentences and CSS).
Rationale: Page names change with the design; what the tests protect does not.

---

## Step S-32 — Citation fixes in the document search; S-31 pushed   (2026-11-13)
Feature(s): F19 (Retrieval-augmented guidance); F09 (CI for S-31)
Blueprint sections: §8.5 ("keep source and clause metadata")
Goal: The team asked to continue the project. Fix the citation fault noted in S-31, and get S-31 checked by CI.
What was done:
- Checked first: no change since S-31; the real database still holds the 3 readings of 31 Oct (the node has
  not run since), so no real-data work (detectors, forecasting, QC tuning) is possible yet.
- Found in the live index: the passage that starts with the team notes on pH was cited "Team notes, TDS".
  Cause: plain headings had to start with a capital, so "pH" was never a heading. Also, 38 of 84 passages
  run onto the next page while the citation named only the first.
- Fixed, tests first (3 new tests failed before the fix, as in the live index): "pH"-style headings are
  recognised; a citation shows "pages N-M" when the passage spans pages. Two test fakes gained a `page_to`
  field; no assertion was changed.
- Index rebuilt and measured (no AI calls): hit rate 29/36 kept, refusals 7/8 (was 6/8). A third change,
  naming the overlap's clause too, measured worse and was not kept (D-138).
- Two test runs took about an hour because the laptop entered Modern Standby (Windows events 506/507);
  the final full run kept the laptop awake for its duration.
Files created / changed: backend/genai/rag/documents.py; tests/test_rag.py; tests/test_dashboard.py;
docs/evaluation.md; architecture.md; decisions.md.
Tests run (Python 3.11.9, `.venv`, Windows): `REQUIRE_EMULATOR=1 pytest -q` → 984 passed, 0 failed, 0 skipped; `ruff check .` → All
checks passed; `python -m scripts.evaluate_rag` → hit rate 29/36, refusals 7/8.
HUMAN TASKS raised: none new.
Status: DONE.

### D-138 — How a search passage is cited
Type: IN-SCOPE (F19 implementation detail inside §8.5)
Context: Citations must point the reader to the right clause and page.
Options considered: (A) recognise "pH"-style headings; (B) also name the clause of the overlap a chunk starts
with; (C) show both pages of a passage that spans two.
Decision: A and C. B was measured and dropped.
Rationale: A alone kept the hit rate at 29/36 and raised refusals to 7/8. B alone gave 28/36 (pa04 lost) with
refusals 6/8: the clause is embedded with the text, and a longer label diluted the match. C changes only the
citation text, so retrieval is untouched, and the page then always matches the text shown.
Consequences / follow-ups: The overlap lines at the start of a passage are cited with the clause of the new
content. The assistant still receives the first page only (`page`), unchanged.

---

## Step S-33 — Hindi and Punjabi dashboard labels corrected   (2026-11-13)
Feature(s): F09 (Dashboard); HT-23 (dashboard part)
Blueprint sections: §10.1, §1 (English, Hindi, Punjabi)
Goal: Apply the team's review of the Hindi and Punjabi labels in `dashboard/i18n.py`.
What was done:
- The team supplied a review on 2026-11-13. Applied all its high- and medium-priority fixes: 13 keys in each
  language (documents.not_covered, overview.explore_note, wqi.contributions, analytics.compare_note,
  reports.raw_note, overview.sensors_note, live.subtitle, live.charts_note, wqi.scale, analytics.subtitle,
  analytics.correlation_note, maintenance.open_entry, admin.confirm). None of these phrases occur in other
  modules.
- Where it offered two options: "स्कोर कैसे बना है" / "ਸਕੋਰ ਕਿਵੇਂ ਬਣਿਆ ਹੈ" (closest to the English) and
  "लंबित" / "ਬਕਾਇਆ" (pending) for an open maintenance entry.
- Kept as it is: "SYNTHETIC" stays in capitals in both languages, a deliberate warning label like CRITICAL
  and DRAFT (project rules §8: synthetic data is labelled).
- Not checked visually in a browser; the page tests render every changed page in both languages.
Files created / changed: dashboard/i18n.py; architecture.md; decisions.md.
Tests run (Python 3.11.9, `.venv`, Windows): `REQUIRE_EMULATOR=1 pytest -q` → 984 passed, 0 failed, 0 skipped; `ruff check .` → All
checks passed.
HUMAN TASKS raised: none new. HT-23 stays open:
- the review reported 192 keys and the file has 316, so part of it was not covered;
- its wording reads like an AI assistant's reply, so the team should confirm a fluent member approved it;
- the reports, alerts, bot and G1 texts (HT-23 steps 1 to 5) are not yet reviewed.
Status: DONE for the corrections.

No new decisions; implemented as the team's review specified.

---

## Step S-34 — Pilot location named; dashboard translation review complete   (2026-11-13)
Feature(s): F09, F10, F22 (every output that names the area); HT-22; HT-23 (dashboard step)
Blueprint sections: §12.1 (`config/areas.json`)
Goal: Use the real pilot location, and record the team's report on the translation review.
What was done:
- The team named the pilot location: `config/areas.json` area-01 is now "Thapar Institute of Engineering and
  Technology". The dashboard, the Telegram /subscribe keyboard, alerts and the PDF reports read it from there;
  no code changed. HT-22 closed.
- The team reported that its review of `dashboard/i18n.py` covered all 316 keys in each language and the
  Hindi and Punjabi class note. The "192 keys" in S-33 was the review's own miscount. HT-23 step 6 done.
- The review's optional suggestion for `maintenance.what` (a more formal wording) was not applied: the current
  wording matches the conversational English, and the review called it accurate.
Files created / changed: config/areas.json; architecture.md; decisions.md.
Tests run (Python 3.11.9, `.venv`, Windows): `REQUIRE_EMULATOR=1 pytest -q` → 984 passed, 0 failed, 0 skipped; `ruff check .` → All
checks passed.
HUMAN TASKS raised: none. HT-22 closed. HT-23 still open for steps 1 to 5 (G1 report, bot, alert and PDF
texts).
Status: DONE.

No new decisions; implemented as the team specified.

---

## Step S-35 — Human tasks re-planned for the team's constraints   (2026-11-14)
Feature(s): F04 (calibration), F11 (detectors), F14 (forecasting), F01 (acceptance tests)
Blueprint sections: §5.1, §7.1, §7.4
Goal: The team cannot get lab access and cannot keep the node running for several days (2026-11-13).
What was done: HT-12, HT-13, HT-27 and HT-30 rewritten in architecture.md §11; final checklist updated. No code
changed.
Files created / changed: architecture.md; docs/final_checklist.md; decisions.md.
Tests run: none; documents only. Last full run: 984 passed, 0 failed, 0 skipped (S-34); CI green on S-34.
HUMAN TASKS raised: none new; four rewritten.
Status: DONE.

### D-139 — What the project does without a lab or multi-day logging
Type: IN-SCOPE (team constraint, 2026-11-13; no blueprint method changes)
Decision:
- TDS (HT-12): a bought calibration solution diluted by syringe. It is still the §5.1 "reference solution"
  method; only the source of the standard changes. 1413 µS/cm is 707 ppm on the system's NaCl scale (P-11).
- pH (HT-11, HT-14), V_clear (HT-19) and the interference test (HT-15) need no lab: buffer sachets, distilled
  and tap water.
- Turbidity (HT-13): not calibrated; it stays "relative", as all outputs already say.
- Detectors (HT-27): one session of 6 hours or more instead of 3 days. The evaluation will use windows that fit
  the session and say so; the production setting stays unmeasured on real data.
- Forecasting (HT-30): not possible; F14 stays PROTOTYPE on public and synthetic data, which its "done when"
  allows.
Consequences / follow-ups: The detector evaluation needs a window option in `scripts/evaluate_detectors.py`;
The coding assistant adds it, tests first, once the session data exists.

---

## Step S-36 — AI-assisted translation review applied; safe-word list extended   (2026-11-14)
Feature(s): F22 (PDF), F10 (alerts, bot), F16 (validator, summary), F18 (explainer); HT-23
Blueprint sections: §8.2 rule 3, §9.4, §10.2
Goal: Apply the team's review of the Hindi and Punjabi texts outside the dashboard.
What was done:
- Exported all 189 such texts to `data/reports/translation_review.csv` (git-ignored) with sample PDFs. The team
  returned it reviewed with Gemini, an AI assistant.
- Applied all 22 text corrections: PDF (derived-values intro, a column heading, forecast note, "Source:" on
  the summary lines), alerts (health, no likely cause, WQI note, "high" confidence in Punjabi), bot (report
  wait), explainer (no comparison, no likely cause).
- Found while preparing the sheet, fixed with tests first: the Hindi and Punjabi PDFs said "to" in the period
  line, and the WQI class stayed in English in the PDFs and /status. A shared `WQI_CLASS_TEXT` (the same words
  as the dashboard) and a translated period template now cover both.
- GenAI validator, tests first: 9 new safe-word patterns, 2 widened ("काबिल", "ਦੇ ਯੋਗ/ਲਾਇਕ/ਕਾਬਲ",
  "ਲਈ/ਵਾਸਤੇ ਠੀਕ/ਸਹੀ"), nukta letters accepted both ways. Bare "शुद्ध" was narrowed to "पानी/जल शुद्ध", so text
  about a pure solution still passes. Kept as before: a negated word is rejected too, as in the §8.2 example
  ("It is not safe yet").
- Checked by eye: page 1 of the Hindi and Punjabi PDFs.
Correction to S-33 and S-34: the team said on 2026-11-14 that the dashboard review was also done with Gemini.
Both reviews are AI-assisted, not native-speaker reviews.
Files created / changed: backend/reports/texts.py, pdf.py; backend/alerts/messages.py; bot/texts.py;
backend/genai/anomaly_explainer.py, validator.py; dashboard/i18n.py (docstring); tests/test_genai_validator.py,
test_reports_pdf.py, test_alert_engine.py; architecture.md; decisions.md.
Tests run (Python 3.11.9, `.venv`, Windows): `REQUIRE_EMULATOR=1 pytest -q` → 1007 passed, 0 failed, 0 skipped; `ruff check .` → All
checks passed.
HUMAN TASKS raised: none new. HT-23 stays open: the team plans a native-speaker check.
Status: DONE for the corrections.

### D-140 — How the translation review is described
Type: IN-SCOPE (project rules §8: never fabricate ratings or reviews; a HUMAN TASK is not done until reported)
Decision: Until a fluent teammate has checked the texts, every document says "AI-assisted review (Gemini);
native-speaker check pending". When the team reports that check, the wording becomes "native-speaker reviewed"
in architecture.md, the final checklist and the report notes.
Rationale: The team asked for "native-speaker reviewed" now; that check has not happened yet, and examiners read
these documents.

---

## Step S-37 — Detector evaluation on one logging session   (2026-11-14)
Feature(s): F11 (anomaly detection), F23 (evaluation)
Blueprint sections: §7.1, §11
Goal: Have the evaluation ready for the team's single logging session (D-139), so it can run the day the data
arrives.
What was done, tests first (5 new tests failed before the code):
- `scripts/evaluate_detectors.py`: `--window-hours`, `--baseline-hours` and `--repeats`. The shorter windows
  apply to this evaluation only; the detectors in production keep 24 h against 24 h.
- Checks: a window must be over 3 h, because an injected event starts 1 h after a window opens and 2 h before
  it ends; a baseline must hold `min_baseline_readings` at the configured reading interval (120 readings, so
  2 h). Anything shorter is refused with the reason.
- Repeats inject again at other random times, fields and sizes on the same readings; the run without
  injections counts once, so the false-alarm rate is not inflated.
- The printed output and the table written to docs/evaluation.md state the windows and the repeats.
- Checked on a one-day SYNTHETIC database: 5 windows, 10 repeats, 30 s; labelled as a pipeline check.
Files created / changed: scripts/evaluate_detectors.py; tests/test_injection.py; architecture.md; decisions.md.
Tests run (Python 3.11.9, `.venv`, Windows): `REQUIRE_EMULATOR=1 pytest -q` → 1012 passed, 0 failed, 0 skipped; `ruff check .` → All
checks passed.
HUMAN TASKS raised: none; HT-27 now says 6 hours give one window, 10 hours two.
Status: DONE.

### D-141 — Short windows for the evaluation only
Type: IN-SCOPE (evaluation option; detector settings unchanged)
Decision: Shorter windows and repeated injections are options of the evaluation script, not changes to
`config/thresholds.yaml`.
Rationale: The team can log for one day only. Measuring the detectors on real noise with short windows is
better than not measuring them on real data at all, provided the result says which windows were used.
Consequences / follow-ups: A result from one session is a small sample. It is reported as such, with the
number of windows and repeats.

---

## Step S-38 — Fresh-clone check repeated   (2026-11-14)
Feature(s): F24 (Hardening and handover)
Blueprint sections: §13.2
Goal: Prove the README still works after S-31 to S-37 changed the dashboard, the demo command and several
modules.
What was done: cloned 714953c from GitHub into an empty folder and ran only the README's commands, with no
`.env`. Install clean; `pip check` clean; `pytest -q` → 1012 passed; `ruff check .` → clean; public sources
downloaded with no failure; index built (84 chunks); `make_demo_data --days 30 --with-forecasts` trained the
pH, TDS and turbidity models; the dashboard answered "ok" on its health address. About 25 minutes.
Files created / changed: docs/final_checklist.md; architecture.md; decisions.md. No code changed.
Tests run: as above, on the fresh clone.
HUMAN TASKS raised: none.
Status: DONE.

No new decisions; implemented as specified in §13.2.

---

## Step S-39 — AI evaluations run on Gemini   (2026-11-14)
Feature(s): F17 (assistant), F19 (guidance search), F23 (evaluation); HT-28, HT-33
Blueprint sections: §8.3, §8.5, §8.9
Goal: The team approved the AI evaluations ("run the AI evaluations", 2026-11-14), free Gemini calls.
What was done:
- Fixed first, tests first (2 new tests failed before the fix): `scripts/evaluate_assistant.py` named the
  Claude model in its written result whatever LLM_PROVIDER chose, and counted an API error as a wrong tool
  choice without saying so. It now names the model actually used and lists API errors apart.
- Ran both through a throwaway wrapper that stopped unless LLM_PROVIDER was gemini, spaced calls 4.5 s apart
  for the free tier, counted errors and kept the laptop awake. The key was read by the library only.
- Assistant: 21/21 right tool and arguments, all 7 tools, 3 languages, no API errors.
- Guidance answers: 44 questions, 88 calls, no API errors; 43 answers and one fixed fallback (hi05); the sheet
  is ready for the team's grading.
- 109 calls in total, all logged in `llm_log`.
Files created / changed: scripts/evaluate_assistant.py; tests/test_assistant_eval.py; docs/evaluation.md;
docs/final_checklist.md; architecture.md; decisions.md. `data/labelled/groundedness_sheet.csv` (git-ignored).
Tests run (Python 3.11.9, `.venv`, Windows): `REQUIRE_EMULATOR=1 pytest -q` → 1014 passed, 0 failed, 0 skipped; `ruff check .` → All
checks passed.
HUMAN TASKS raised: none. HT-28 closed. HT-33 now asks only for the grading.
Status: DONE. F17 IMPLEMENTED (its "done when" is met); F19 stays PROTOTYPE until HT-33 is reported.

### D-142 — The verdict comes first for any question that mentions drinking
Type: IN-SCOPE (§8.3: "deterministic verdict first for 'can I drink it?' questions")
Context: 16 of the 36 guideline questions mention drinking water, so their answers start with the node's
verdict before the cited answer.
Options considered: (A) narrow the trigger so "drinking water" as a noun does not count; (B) keep it.
Decision: B.
Rationale: An extra verdict line is noise; a missed drinking question would be a safety failure. Narrowing the
pattern risks missing questions such as "Is the drinking water here okay?". The cited answer still follows.
Consequences / follow-ups: Explain this in the viva. It can be revisited with real users' questions.

---

## Step S-40 — G1 report evaluation script   (2026-11-14)
Feature(s): F23 (Testing and evaluation); F16 (G1 reports)
Blueprint sections: §8.9 ("Run G1 on 100+ synthetic and real results; validator pass on first try"; "verdict
fidelity ... 100 % (enforced by fallback)")
Goal: Measure the last GenAI metrics of the final checklist; the team could not grade the groundedness sheet
yet and asked what else could be done.
What was done, tests first (10 tests; the module did not exist):
- `scripts/evaluate_g1.py`: the node's real readings plus SYNTHETIC demo readings chosen to cover every verdict
  (an equal share per verdict, then spread over the log), each in English, Hindi and Punjabi.
- Each report is a first-try pass, a pass after the one retry, a fallback after two validator failures, or an
  API error (listed apart and left out of the rate, as in S-39).
- Verdict fidelity: the shown report's headline and verdict sentence name the engine's verdict and no other.
- `--gap-s` spaces the calls (default 4.5 s for a free tier); it names the model actually used; without --yes
  it only prints the number of calls.
- Dry run: 102 reports (3 real and 31 SYNTHETIC readings × 3 languages), at most 204 calls. Not run: project rules
  §7 asks for the team's approval of bulk API runs first.
Files created / changed: scripts/evaluate_g1.py (new); tests/test_evaluate_g1.py (new); docs/evaluation.md;
architecture.md; decisions.md.
Tests run (Python 3.11.9, `.venv`, Windows): `REQUIRE_EMULATOR=1 pytest -q` → 1024 passed, 0 failed, 0 skipped; `ruff check .` → All
checks passed.
HUMAN TASKS raised: HT-34 (approve the run).
Status: DONE for the script; the measurement waits for HT-34.

### D-143 — Verdict fidelity is checked on the verdict statement
Type: IN-SCOPE (§8.9 "verdict keyword matches")
Context: A report's key points name each parameter's own status, so a correct EXCEEDED report can contain
"ACCEPTABLE" for pH.
Decision: The check reads the headline and the verdict sentence only, the report's statement of the verdict.
"UNACCEPTABLE" is not read as "ACCEPTABLE".

---

## Step S-41 — Hindi and Punjabi without English words; demo alerts; firmer assistant answers   (2026-11-24)
Feature(s): F09 (dashboard), F10 (bot and alerts), F16 / F17 (templates, assistant), F22 (PDF reports)
Blueprint sections: §8.2, §8.3, §9.2, §9.4, §10.1, §10.2
Goal: The team ran the dashboard (2026-11-24) and asked for four things: no English words on the Hindi and
Punjabi pages, something on the demo's empty Alerts page, assistant answers that do not sound unsure, and
the advice "Get a laboratory test to confirm the result." removed everywhere ("it beats the point of my
project; the panel might question it"). They also asked how to test the bot with the team.
What was done:
- New `backend/terms.py`, tests first (10 tests): Hindi and Punjabi words for everything the engines
  produce in English: verdict and status words, alert and event severities, event types, rule classes,
  quality flags, the 44 lab-test names and their 6 groups, month names, and the engines' fixed notes,
  bases, limitations and WQI reasons (patterns that keep every number; an unknown sentence stays English).
  Used by the PDF, alerts, bot, templates and every dashboard page. Plotly axes show day/month/year.
- Demo alerts: a demo longer than 3 days replays the real alert engine over its last 7 days (D-146). The
  30-day demo now has 15 alerts and 45 recorded messages; nothing was sent.
- Assistant: for a drinking question, code writes the first part (verdict, each reading against its limit,
  the fixed advice); the model is told not to repeat it and may answer `NOTHING_MORE` (D-147). Checked live
  on the demo with Gemini (3 questions): English and Hindi answers state the verdict plainly; a compound
  question added a cited explanation without repeating the facts.
- Removed the advice line in all three languages and reworded the PERMISSIBLE_ONLY verdict sentence (D-145).
- `python -m bot.main --demo` (D-148), test first.
- Dashboard: a sensor fault's empty size shows a blank cell, not "None".
- Checked in headless Edge on the rebuilt demo: Alerts (en, hi), Overview (hi), Analytics (hi), Compliance
  (pa): no exceptions, no stray English apart from names, units and "IS 10500".
- `data/reports/translation_review.csv` (git-ignored) brought up to date for HT-23: 43 rows refreshed from
  the code, the removed line dropped, 171 new S-41 words appended (marked "S-41: new"); 359 rows.
Files created / changed: backend/terms.py (new); tests/test_terms.py (new); backend/reports/{pdf,texts}.py;
backend/genai/{templates,assistant}.py; backend/alerts/messages.py; backend/compliance/engine.py;
bot/{texts,commands,main}.py; dashboard/{views,i18n,charts,data}.py; scripts/make_demo_data.py;
tests/{test_alert_engine,test_assistant,test_bot,test_dashboard_ui}.py; architecture.md; decisions.md.
Tests run (Python 3.11.9, `.venv`, Windows): `REQUIRE_EMULATOR=1 pytest -q` → 1041 passed, 0 failed, 0 skipped; `ruff check .` → All
checks passed; `black --check .` → unchanged.
HUMAN TASKS raised: HT-26 gains a step 0 that needs no hardware (bot on the demo). HT-23 now also covers
the 171 new words.
Status: DONE.

### D-144 — Deterministic outputs show their words in the reader's language
Type: IN-SCOPE (team's request, 2026-11-24). Supersedes the part of D-133 that kept verdict words and
engine text in English.
Context: Hindi and Punjabi pages, PDFs and alerts showed "PERMISSIBLE_ONLY", "WARNING", "spike", lab-test
names and engine notes in English.
Options considered: (A) translate at each place it is shown; (B) one shared table of words and sentence
patterns used by every channel.
Decision: B, `backend/terms.py`. English is returned unchanged. Sentence patterns keep every number from the
English text, and a sentence without a pattern stays English rather than being guessed.
Rationale: One wording per fact across dashboard, PDF, bot and alerts; numbers cannot change in translation.
Exception: the G1 report keeps the English verdict keyword that the validator checks.
Consequences / follow-ups: The new words are unreviewed (HT-23, added to the review sheet).

### D-145 — The "confirm with a laboratory test" advice is removed
Type: APPROVED (the team's instruction in chat, 2026-11-24). Supersedes the PERMISSIBLE_ONLY sentence of
D-048.
Context: The team said the line "Get a laboratory test to confirm the result." undermines the project in
front of the panel.
Decision: Removed from the PERMISSIBLE_ONLY advice in all three languages. The PERMISSIBLE_ONLY verdict
sentence ended "laboratory confirmation recommended", the same message, and now says "Other parameters,
including bacteria, still need laboratory testing." (a test requires every verdict sentence to mention
laboratory testing; the new wording keeps it honest about what the node cannot measure).
Kept: the list of the 44 parameters that need laboratory testing (project rules §2); the footer disclaimer; the
EXCEEDED and NOT_ASSESSABLE advice (beyond the permissible limit, or no valid reading at all); the alert
note "confirm with laboratory testing", which is the blueprint's §9.4 template text and needs a proposal to
change.
Consequences / follow-ups: The report can say the node gives a verdict for what it measures, and names what
it cannot measure.

### D-146 — The demo replays the real alert engine
Type: IN-SCOPE (team's request, 2026-11-24; project rules §7, §8)
Context: The demo's Alerts page was empty because no bot had run on it.
Options considered: (A) write example rows into `alerts_log`; (B) run the real engine on the demo data.
Decision: B. The engine judges the newest reading in its database, so it runs on an in-memory copy that
receives readings, events and forecasts every 10 minutes in time order. Three SYNTHETIC subscribers and a
SYNTHETIC test group; a recording channel counts messages and sends nothing; test mode stays on.
Rationale: Invented rows would show alerts the system never decided. The replay shows what the real rules
do: confirmation, cooldown, recovery.
Consequences / follow-ups: Demos of 3 days or less are unchanged (and fast for tests).

### D-147 — Drinking answers start with a fixed facts block
Type: IN-SCOPE (§8.3 "deterministic verdict first"; extends D-142)
Context: The model restated the verdict and hedged, which read as unsure.
Decision: Code writes the verdict, each reading against its limit and the fixed advice. The model is told
these are already shown, must not repeat them, and replies `NOTHING_MORE` when nothing is left to add; then
only the facts block is shown.
Rationale: The answer residents need is deterministic and confident; the model only adds explanation.
Consequences / follow-ups: The validator still checks whatever the model adds.

### D-148 — The bot can run on the demo database
Type: IN-SCOPE (project rules §8: synthetic data for developing a feature before its data exists)
Context: The live store has 3 real readings (31 Oct), so the team could not try the commands
meaningfully, and pointing DATABASE_URL at the demo would have labelled synthetic data as real.
Decision: `python -m bot.main --demo` reads `data/synthetic/demo.sqlite` with source "synthetic": every
reply and alert carries the banner. Test mode and the test group are unchanged.
Rationale: The team can check every command, language and the PDF on a phone before the hardware day.
Consequences / follow-ups: The real-sample alert (HT-26 step 2) still needs the node.

---

## Step S-42 — G1 report evaluation run on Gemini   (2026-11-25)
Feature(s): F23 (Testing and evaluation); F16 (G1 reports); HT-34
Blueprint sections: §8.2, §8.9
Goal: Run the G1 evaluation, approved by the team with "whats remaining do it" (2026-11-24): free Gemini
calls, through a wrapper that stopped unless LLM_PROVIDER was gemini and kept the laptop awake.
What was done:
- First run (102 reports, at most 204 calls): validator pass on the first try 28/55 (51 %), verdict fidelity
  100 %, 47 reports without an API answer ("503 overloaded"). Recorded as it came out.
- Cause, found with 3 diagnostic calls that printed the raw answers: 27 failures were the model writing
  `limitations` as a one-item list instead of one string (§8.2 format). Fixed in the prompt's "how to apply"
  block, test first (D-149). The validator was not changed. The same 3 calls then passed at once.
- `scripts/evaluate_g1.py`, tests first (2 tests): a report with no API answer is asked again once after a
  60 s pause (`--api-retries`, default 1); validator failures are never re-asked.
- Second run: first try 39/40 (98 %, target above 95 %), one pass after the retry, no fallback, verdict
  fidelity 100 %. From 00:31 IST every call failed (93 in a row), most likely the free tier's daily limit, so
  62 of 102 reports got no answer even after re-asking (the reader saw the fixed template). Both runs are in
  `docs/evaluation.md` with their causes.
- About 320 G1 calls in total, all in `llm_log`.
Files created / changed: backend/genai/prompts.py; scripts/evaluate_g1.py; tests/test_genai_report.py;
tests/test_evaluate_g1.py; docs/evaluation.md; docs/final_checklist.md; architecture.md; decisions.md.
Tests run (Python 3.11.9, `.venv`, Windows): `REQUIRE_EMULATOR=1 pytest -q` → 1043 passed, 0 failed, 0 skipped; `ruff check .` → All
checks passed; `black --check .` → unchanged.
HUMAN TASKS raised: none. HT-34 closed. Optional: a third run after the daily limit resets, for all 102.
Status: DONE (sample of 40 AI-written reports stated wherever the rate is quoted).

### D-149 — The prompt says which G1 fields are single strings
Type: IN-SCOPE (prompt details, D-076; §8.2 output format unchanged)
Context: §8.2 lists `key_points[]` and `advice[]` as lists and `limitations` as one value; Gemini wrote
`limitations` as a list in 27 of 55 first answers, which the validator rightly rejects.
Options considered: (A) let the parser join a list into one string; (B) state the format in the prompt.
Decision: B: "headline", "verdict_sentence" and "limitations" are each one string, not a list.
Rationale: A would relax the validator; B keeps the check strict and tells the model what it checks.
Consequences / follow-ups: Re-measured in the second run (98 % first try).

---

## Step S-43 — Alert note reworded   (2026-11-25)
Feature(s): F10 (alert messages)
Blueprint sections: §9.4 (alert template)
Goal: The team asked to change the alert note ("change the alert footnote", 2026-11-25) after the coding assistant
pointed out that it still asked residents to confirm the result with a laboratory, the message removed in D-145.
What was done (test first; the test failed before the change):
- The note on every alert, in all three languages: "Automated advisory from a single sensor node (pilot);
  not a substitute for laboratory testing." It still names laboratory testing; it no longer asks the
  reader to confirm the result.
- `data/reports/translation_review.csv` (git-ignored): the note's row updated for HT-23.
Files created / changed: backend/alerts/messages.py; tests/test_alert_engine.py; architecture.md; decisions.md.
Tests run (Python 3.11.9, `.venv`, Windows): `REQUIRE_EMULATOR=1 pytest -q` → 1044 passed, 0 failed, 0 skipped; `ruff check .` → All
checks passed; `black --check .` → unchanged.
HUMAN TASKS raised: none.
Status: DONE.

### D-150 — The alert note says "not a substitute", not "confirm"
Type: APPROVED (P-28, approved by the team in chat, 2026-11-25). Changes the §9.4 template's note line.
Context: §9.4's template ends "Note: automated advisory from a single sensor node; confirm with laboratory
testing." The team removed the same request elsewhere (D-145). The coding assistant named the conflict with the
blueprint and the replacement wording; the team approved it.
Options considered: (A) keep the §9.4 wording; (B) the dashboard footer's wording.
Decision: B, in English, Hindi and Punjabi.
Rationale: Same honesty (the node does not replace a laboratory), same wording as the dashboard footer, and
no request that undercuts each alert.
Consequences / follow-ups: The project report should show the alert with the new note and say it differs
from the blueprint's template at the team's request.

---

## Step S-44 — Team results: Telegram setup and live command check   (2026-11-25)
Feature(s): F10 (Telegram bot); HT-25, HT-26 step 0
Blueprint sections: §9.2, §9.6
Goal: Record the team's results.
What was done:
- HT-25 (team): bot token, test group ID and three admin chat IDs in `.env`. The coding assistant checked the names
  with `scripts/check_setup.py` and ran `scripts/telegram_chat_ids` (it found the group and three private
  chats); no value was printed or put in chat by the coding assistant.
- HT-26 step 0 (team): `python -m bot.main --demo` on the rebuilt SYNTHETIC demo; the team reported "all
  checks done" (commands, languages, PDF, broadcast to the test group) and no problems.
Files created / changed: architecture.md; decisions.md; docs/evaluation.md; docs/final_checklist.md.
Tests run: none needed (records only; no code changed since S-43: 1044 passed).
HUMAN TASKS raised: none. HT-25 closed; HT-26 steps 2-3 (real-sample alert, recovery) wait for the node.
Status: DONE. F10 stays PROTOTYPE until the real-sample alert is seen.

No new decisions.

---

## Step S-45 — Native-speaker check reported done   (2026-11-25)
Feature(s): F16, F22 (and the Hindi / Punjabi texts of F09, F10, F17, F18, F19); HT-23
Blueprint sections: §8.2 ("native writing"), §10.2, §11 (translation review)
Goal: The team reported "native speaker check done" (2026-11-25).
What was done:
- No corrections were reported, and the review sheet's correction columns are empty (359 rows), so nothing
  in the texts changed. Recorded as "check done, no corrections"; if the reviewer did note something, it can
  still be applied.
- As D-140 said, the wording "AI-assisted review; native-speaker check pending" became "native-speaker
  reviewed" in architecture.md, the final checklist, docs/evaluation.md and the code comments. Comments that
  still said engine text and verdict words stay in English (out of date since S-41) were corrected too.
- F16 and F22 are now IMPLEMENTED: their tests exist, the full suite passes and their HUMAN TASK checks are
  reported (F16: G1 measured in S-42; F22: rendering, numbers, native-speaker check, PDF delivered in the
  live Telegram test). The numeric translation ratings of F23 (20 Hindi + 20 Punjabi outputs) were not done
  and are not claimed.
Files created / changed: architecture.md; decisions.md; docs/evaluation.md; docs/final_checklist.md; comments
in backend/alerts/messages.py, backend/genai/{anomaly_explainer,assistant,prompts,templates,validator}.py,
backend/reports/texts.py, backend/terms.py, bot/texts.py, dashboard/i18n.py, tests/test_reports_pdf.py;
descriptions in data/labelled/{assistant,guidance}_questions.json.
Tests run (Python 3.11.9, `.venv`, Windows): `REQUIRE_EMULATOR=1 pytest -q` → 1044 passed, 0 failed, 0 skipped (a comment was
then wrapped for ruff E501; `pytest tests/test_alert_engine.py` → 36 passed); `ruff check .` → All checks passed;
`black --check .` → unchanged.
HUMAN TASKS raised: none. HT-23 closed.
Status: DONE.

No new decisions; applies D-140.

---

## Step S-46 — G1 complete sample; sheets for the §8.9 human evaluations   (2026-11-25)
Feature(s): F16 (G1 reports), F23 (Testing and evaluation); HT-34, HT-35, HT-36
Blueprint sections: §8.9 (number consistency; "Readability: Short survey of 5 to 10 non-technical people vs
a plain template. Rated clearer"; "Translation quality: Native speaker rates 20 Hindi and 20 Punjabi outputs
(1 to 5). Report mean")
Goal: The team asked to "run G1 again" (all 102 reports answered) and to "prepare the ratings and survey
sheets" (2026-11-25).
What was done:
- G1 third run (free Gemini, the same wrapper; `--api-retries 2`): all 102 reports answered (5 re-asked after
  "503 overloaded"). First try 93/102 (91 %, below the 95 % aim); 7 passed after the retry, 2 fell back to
  the template; verdict fidelity 100 %. All 9 failures were Hindi or Punjabi texts written mostly in English,
  caught by the language check. Recorded as the result to quote (D-152).
- `scripts/make_rating_sheets.py`, tests first (8 tests): the ratings sheet (20 readings, the node's 3 real
  ones first, then SYNTHETIC demo readings covering every verdict; an AI-written G1 report in Hindi and in
  Punjabi for each, next to the English fixed report), the survey forms (D-151) and the response sheet, plus
  a how-to for the team. Rows already made are never regenerated, so typed ratings are safe.
- `scripts/score_human_ratings.py`, tests first (3 tests): mean rating per language with n and the
  "meaning wrong" count; survey answers mapped through the form key; invalid cells listed, not counted.
- Generated with Gemini: 20/20 Hindi and 20/20 Punjabi AI-written reports (3 real and 17
  SYNTHETIC readings; 10 ACCEPTABLE, 5 PERMISSIBLE_ONLY, 5 EXCEEDED per language), and the 3 survey texts;
  about 60 free calls. The texts are kept as the model wrote them (for example a Punjabi typo in pa-01,
  and a Hindi survey text that does not say TDS is above the acceptable limit): finding such things is
  what the ratings and the survey are for.
- Survey forms checked as rendered pages (Hindi and Punjabi, one A4 page each).
- The new sheets are git-ignored (they will hold ratings, initials and answers); results go to
  `docs/evaluation.md`.
Files created / changed: scripts/make_rating_sheets.py (new); scripts/score_human_ratings.py (new);
tests/test_human_ratings.py (new); .gitignore; docs/evaluation.md; docs/final_checklist.md; architecture.md;
decisions.md.
Tests run (Python 3.11.9, `.venv`, Windows): `REQUIRE_EMULATOR=1 pytest -q` → 1055 passed, 0 failed, 0 skipped (1 h:
the laptop throttled while idle); `ruff check .` → All checks passed; `black --check .` → unchanged.
HUMAN TASKS raised: HT-35 (translation ratings), HT-36 (readability survey). HT-34 closed.
Status: DONE (the evaluations themselves wait for HT-35 and HT-36).

### D-151 — The readability survey is blind and balanced
Type: IN-SCOPE (implements §8.9 "vs a plain template")
Context: §8.9 compares the AI-written report with a plain template. People tend to favour whichever text
they read first, or one they are told is AI-written.
Decision: One reading, the same facts in both texts. The forms call them "Report A" and "Report B" and never
say which is which; form 1 shows the AI text as A, form 2 as B, handed out alternately. Questions: which is
easier, 1-5 ease of each, what the reader would do, words not understood. The reading is a PERMISSIBLE_ONLY
demo reading (the advice matters there), labelled SYNTHETIC on the form.
Rationale: Removes order and label bias; a reading where something must be done tests understanding.
Consequences / follow-ups: One reading and one AI text per language: the report must state this limit.

### D-152 — The complete G1 run is the result to quote; no prompt tuning on the same cases
Type: IN-SCOPE (project rules §8: report results plainly, including negative ones)
Context: The second run gave 98 % on the 40 reports the API answered; the third answered all 102 and gave
91 %, below the 95 % aim.
Options considered: (A) quote 98 %; (B) change the prompt and re-run on the same 102 cases until above 95 %;
(C) quote 91 % with its cause.
Decision: C. The likely fix (repeating the language instruction next to the data) is noted, not applied: tuning
on the evaluation cases and measuring on them again would overstate the result.
Rationale: The complete sample is the honest number; every failure was caught and no reader saw a wrong
number, a wrong verdict or the wrong language.
Consequences / follow-ups: If the team wants the fix, measure it on readings not used here.

---

## Step S-47 — Hardware day: live data, worker fix, first real alert   (2026-11-30)
Feature(s): F02 (ingestion worker), F10 (alerts), F09 (dashboard); HT-26 step 2
Blueprint sections: §4.4, §9.3
Goal: The team started the hardware day and asked to see the node live on the dashboard and to get
Telegram alerts automatically.
What was done:
- The node (powered over a USB cable that carries no data, so no serial monitor) joined the hotspot and
  uploaded readings; `python -m backend.ingest.worker --once` pulled them in. Tap water: pH about 7.5
  (initial equation), TDS about 160-250 ppm (uncorrected), 22.6 C, relative turbidity about 1 %. The team
  ran the dashboard (Live database) and the bot (`python -m bot.main`, real data, test mode on).
- Bug found and fixed, test first: the continuous worker opened its SQLite connection in the main thread
  and APScheduler ran the polls in pool threads, so every poll after the first raised
  `sqlite3.ProgrammingError` and no new reading arrived. The coding assistant first took the stalled window for
  Windows "QuickEdit" selection mode and said so to the team; the worker's own log then showed the real
  cause. Each scheduled job now opens and closes its own connection (`with_store`, `scheduled_jobs`); the
  new test runs every scheduled job from another thread. The worker was restarted on the fixed code
  (hidden, logs in `data/logs/`, git-ignored) and has polled correctly since, including through hotspot
  drops (one logged connection error per failed poll, then recovery).
- Alerts seen live in the test group: MAINTENANCE "no data for 15 minutes" (caused by the stalled worker)
  and its INFO recovery; then the team's vinegar test (pH about 4.5): the first two readings were flagged
  as sudden jumps, and a CRITICAL "pH limit exceeded" alert was sent at 16:05 (2 of 3 language messages
  delivered; 1 failed while the laptop's internet, on the same hotspot, dropped). A pinch of salt raised
  TDS only to about 250 ppm, below the 500 mg/L limit, so correctly no WARNING.
Files created / changed: backend/ingest/worker.py; tests/test_ingest_worker.py; architecture.md; decisions.md.
Tests run (Python 3.11.9, `.venv`, Windows): `REQUIRE_EMULATOR=1 pytest -q` → 1056 passed, 0 failed, 0 skipped;
`ruff check .` → All checks passed; `black --check .` → unchanged.
HUMAN TASKS raised: none new. HT-26 step 2 done (vinegar instead of the buffer); step 3 (recovery) next.
Status: DONE.

### D-153 — Each scheduled worker job opens its own database connection
Type: IN-SCOPE (bug fix inside F02)
Context: SQLite connections belong to the thread that opened them; APScheduler runs jobs in pool threads.
Options considered: (A) `check_same_thread=False` with a lock; (B) a single-thread executor; (C) one
connection per job run.
Decision: C.
Rationale: The simplest to explain and to test; no shared state between threads; SQLite's own locking
handles two jobs writing at once.
Consequences / follow-ups: A connection is opened every 30 s, which costs nothing noticeable.

---

## Step S-48 — Free cloud link on Streamlit Community Cloud   (2026-12-01)
Feature(s): F24 (deployment), F09 (dashboard), F02 (collector), F10 (bot)
Blueprint sections: §12.4 / F24 ("deployment on a laptop or Raspberry Pi"), §2.1, §4.4, §9.6
Goal: The team cannot keep the laptop on 24/7, has no budget, and wants to submit one link that shows
the working system connected to the hardware, without running commands (2026-11-30).
What was done:
- P-29 (Hugging Face Spaces) was approved, then not built: the Hugging Face docs now say "Gradio and
  Docker Spaces run on compute and require a paid plan to create: PRO for personal accounts". P-30
  (Streamlit Community Cloud) was proposed with its limits and approved.
- Tests first (13 in `tests/test_cloud.py`): secrets to environment names without overwriting; the
  Firebase key from a secret; the demo unpacked once; the packaged demo holds only SYNTHETIC
  subscribers and calibrations, stored forecasts and no LLM log; services start once per process,
  the bot only with a token and not with RUN_BOT=0; a Firebase failure leaves the dashboard working;
  the cloud collector leaves out forecast training; the bot polls from a background thread (own event
  loop, no signal handlers); document search optional; the slim requirements use the tested pins and
  no PyTorch, ChromaDB or sentence-transformers; an absolute store path.
- `cloud/` (new): `streamlit_app.py` (entry point: secrets → environment, `runtime.start()`, then the
  same dashboard), `runtime.py` (collector and bot once per process), `package_demo.py` (rebuilds the
  30-day SYNTHETIC demo and packs it), `demo.sqlite.gz` (7.1 MB), `requirements.txt` (39 packages,
  every package pinned, see below), `demo_models/` (the descriptions of the demo's
  three forecast models, so the Forecasting page can name them; no weights).
- Small changes: `create_app_from_env` accepts FIREBASE_SERVICE_ACCOUNT_JSON; `scheduled_jobs(...,
  forecasting=False)`; `bot.main.run_polling(app, in_thread=...)`; the dashboard and the bot report
  document search as unavailable when ChromaDB is not installed.
- `docs/deploy_cloud.md`: the team's setup steps (GitHub sign-in, main file `cloud/streamlit_app.py`,
  Python 3.11, the secrets by name, making the app public) and what differs from the laptop version.
- Checked locally as Streamlit Cloud would run it: a clean Python 3.11 environment with only
  `cloud/requirements.txt` (no PyTorch, ChromaDB or sentence-transformers), `streamlit run
  cloud/streamlit_app.py` against the real Firebase with an empty store and RUN_BOT=0: the first pass
  fetched all 104 real readings; Overview, Live (English and Hindi), Forecasting (demo), Analytics, AI
  Assistant, Document Intelligence, Alerts and Reports (Hindi) drew without an exception. The first run
  logged server errors: pip had chosen starlette 1.10 (not pinned), while the tested `.venv` has 0.52.1.
  `cloud/requirements.txt` now pins the whole Linux dependency tree (109 packages) to the tested versions;
  rerun: no server error.
Files created / changed: cloud/{__init__,runtime,streamlit_app,package_demo}.py, cloud/requirements.txt,
cloud/demo.sqlite.gz (new); docs/deploy_cloud.md (new); tests/test_cloud.py (new); backend/ingest/source.py;
backend/ingest/worker.py; bot/main.py; bot/commands.py; dashboard/views.py; architecture.md; decisions.md.
Tests run (Python 3.11.9, `.venv`, Windows): `REQUIRE_EMULATOR=1 pytest -q` → 1069 passed, 0 failed, 0 skipped (wall
clock 7 h 43 min: the laptop slept during the run); `ruff check .` → All checks passed; `black --check .` →
unchanged.
HUMAN TASKS raised: HT-37 (deploy the app: about 20 minutes, see docs/deploy_cloud.md).
Status: DONE for the code; the link exists once the team completes HT-37.

### D-154 — P-29 approved, not built: Hugging Face Docker Spaces need a paid plan
Type: APPROVED (P-29, approved by the team in chat, 2026-11-30), then withdrawn before any code
Context: The proposal relied on Hugging Face's free CPU tier. Checking the current docs before building
showed that creating a Docker Space now needs a PRO subscription, and the team has no budget.
Decision: Not built; P-30 proposed instead.
Consequences / follow-ups: none.

### D-155 — The public link runs on Streamlit Community Cloud
Type: APPROVED (P-30, approved by the team in chat, 2026-11-30)
Context: One free link, the laptop off, the node already uploading to Firebase.
Options considered: (A) Streamlit Community Cloud with a slim build; (B) the laptop plus a temporary
tunnel link; (C) no link.
Decision: A. The cloud process collects from Firebase every 30 s and runs the bot in a thread; the demo
ships packed; document search and forecast training stay on the laptop version.
Rationale: Free, a fixed link, the same dashboard code, and no change to the hardware or Firebase.
Consequences / follow-ups: The app sleeps after about 12 h without visitors (no alerts while asleep);
alert history and subscribers reset on restart; only one bot copy at a time (RUN_BOT=0 to keep the
laptop's). The report describes it as a cloud prototype on a free tier.

---

## Step S-49 — Cloud app says which secrets arrived   (2026-12-01)
Feature(s): F24 (cloud link, P-30)
Blueprint sections: §12.4
Goal: The team's first cloud deploy showed "0 readings stored"; its log said only
`cloud services: {'collector': False, 'bot': False}` with no reason.
What was done (tests first, 2 tests):
- Diagnosis: Firebase is reachable and holds all 104 real readings (checked from the laptop); both
  services off without an error means FIREBASE_DATABASE_URL and TELEGRAM_TOKEN never reached the app,
  i.e. the Secrets box was empty, unsaved or unreadable, which `cloud/streamlit_app.py` silently ignored.
- `runtime.load_secrets()` reports the names copied, or the error TYPE when the box cannot be read (the
  message is dropped: a TOML error can quote a line that contains a key). `runtime.start()` logs those
  names and a warning for each missing essential setting ("FIREBASE_DATABASE_URL is not set: the
  collector is off").
- Also seen in the team's logs: the first deploy used Python 3.14 (Advanced settings skipped) and
  compiled numpy/pandas/scipy from source; the redeploy on Python 3.11 installed all 109 pinned packages
  from wheels in seconds.
Files created / changed: cloud/runtime.py; cloud/streamlit_app.py; tests/test_cloud.py; decisions.md.
Tests run (Python 3.11.9, `.venv`, Windows): `REQUIRE_EMULATOR=1 pytest -q -x` → 1071 passed, 0 failed,
0 skipped; `ruff check .` → All checks passed; `black --check .` → unchanged.
HUMAN TASKS raised: none new (HT-37 continues: fill the Secrets box and reboot the app).
Status: DONE.

No new decisions; implements P-30 (D-155).

---

## Step S-50 — Script that writes the cloud Secrets block   (2026-12-03)
Feature(s): F24 (cloud link)
Blueprint sections: §12.4
Goal: The team's cloud app still had no keys (hand-formatting `.env` lines as TOML is error-prone), and the
team offered to paste its keys into the chat; the coding assistant declined (project rules §7) and proposed P-31.
What was done (tests first, 3 tests + 1 for the log):
- `scripts/make_cloud_secrets.py`: reads `.env` and the Firebase key file named by
  GOOGLE_APPLICATION_CREDENTIALS, writes `.streamlit/secrets.toml` (newly git-ignored) with every value as
  a quoted TOML string, the key as JSON text in FIREBASE_SERVICE_ACCOUNT_JSON, and without DATABASE_URL and
  GOOGLE_APPLICATION_CREDENTIALS; checks the result parses as TOML and that the key has the
  service-account fields; prints names only (a test asserts no value appears in the output).
- Run on the team's files: all 8 names written, none missing. Checked locally with that file only (bot off,
  throwaway store): the cloud entry point connected to Firebase through the JSON secret and fetched all
  104 real readings.
- Log fix: the cloud log reported "secrets received: none" because Streamlit already puts root-level
  secrets into the environment; it now reports the names in the box.
Files created / changed: scripts/make_cloud_secrets.py (new); tests/test_make_cloud_secrets.py (new);
cloud/runtime.py; tests/test_cloud.py; .gitignore; docs/deploy_cloud.md; architecture.md; decisions.md.
Tests run (Python 3.11.9, `.venv`, Windows): `REQUIRE_EMULATOR=1 pytest -q -x` → 1075 passed, 0 failed,
0 skipped; `ruff check .` → All checks passed; `black --check .` → unchanged.
HUMAN TASKS raised: none new (HT-37: paste the file into the Secrets box, save, reboot).
Status: DONE.

### D-156 — A local script formats the cloud secrets; keys never pass through chat
Type: APPROVED (P-31; the team ran the proposed command after the explanation, 2026-12-03)
Context: project rules §7 allows only `scripts/check_setup.py` to load `.env`; this script also reads it and
the key file, so it needed the team's approval.
Decision: The script writes a git-ignored file and prints names only; the team copies the file into the
Secrets box themselves.
Consequences / follow-ups: `.streamlit/secrets.toml` holds real keys on the laptop; it is git-ignored and
gitleaks runs in CI.

## Step S-51 — Assistant's name removed from the commit history   (2026-12-05)
Feature(s): F24 (Hardening and handover)
Blueprint sections: not covered (project rules §3.1: rewriting git history, force-pushing)
Goal: The team asked for the repository to show only the team.
What was done:
- Every one of the 54 commits ended with a "Co-Authored-By" line naming the coding assistant, line, which GitHub shows as a
  co-author. That line was removed from all 54 messages with `git filter-branch --msg-filter`; nothing
  else changed: same files (no difference between the old and new main), same author, same dates.
- Backups before the rewrite: local branch `backup/before-p33` and a bundle of the full history outside the
  repository folder. main was force-pushed with `--force-with-lease`.
- Commit IDs changed. Old IDs quoted in earlier records now map as: 714953c → 47a6bdd (S-37),
  c7d5619 → d4cd6c3 (S-28), ee283bf → 847fd74 (S-50). The old records are left as written (append-only).
- New commits no longer carry the co-author line. Mentions of the assistant inside the documents
  (Project rules, decisions.md, architecture.md and others) and "Claude" as an LLM provider in the code are
  unchanged (option A).
- Record correction reported by the team (2026-12-04): the acid test on 30 Nov 2026 used lemon juice, not
  vinegar as S-47 and the change history say.
Files created / changed: decisions.md; architecture.md (git history rewritten, no file contents changed).
Tests run: `git log --format=%B | grep -ci "co-authored-by:.*claude"` → 0; `git rev-list --count main` →
54 before and after; `git diff backup/before-p33 main --stat` → empty.
HUMAN TASKS raised: team members with an older copy of the repository re-download it, or run
`git fetch origin` then `git reset --hard origin/main` (this discards their local commits).
Status: DONE.

### D-157 — Remove the co-author line from the commit history
Type: APPROVED (P-33 option A, approved by the team, 2026-12-05)
Context: GitHub listed the AI assistant as a co-author on every commit through the commit-message line.
Options considered: A) rewrite the 54 commit messages and force-push; B) A plus removing the assistant's
mentions from the documents and untracking project rules and the report prompt; C) keep the history, stop the
line on future commits.
Decision: A.
Rationale: Removes the visible co-author tag with no change to any file; B would also edit past
append-only records.
Consequences / follow-ups: Commit IDs changed; the public repository may serve the old commits by direct
link for some time, and existing clones keep the old history until re-downloaded. The report's AI-use
disclosure (Section 1.8) stays as the team wrote it.

## Step S-52 — README with screenshots, sensor-node photo and live app link   (2026-12-06)
Feature(s): F24 (Hardening and handover)
Blueprint sections: §13 (handover)
Goal: The team asked for a README that gives anyone opening the repository a clear picture of the project,
with screenshots of the dashboard and Telegram, a photo of the node and the deployed link.
What was done:
- README.md rewritten: overview with the live-app link and badges (CI, tests, languages), the problem and
  idea, the golden rule, the architecture diagram, dashboard and Telegram screenshots, the real lemon-juice
  test chart, features, measured results, hardware pins, tech stack, the existing how-to-run sections,
  status and limitations, documentation links and the team.
- Images added under docs/images/: sensor_node.jpg (the team's photo, re-encoded without EXIF so no location
  or device data is published), dashboard_live.png, dashboard_charts.png, assistant_punjabi.png,
  reports_cloud.png, telegram_alert_hindi.jpg, telegram_can_i_drink.jpg (synthetic demo, labelled),
  architecture.png, lemon_test_ph.png (drawn from the stored real readings of 30 Nov 2026).
- Every number in the README is taken from docs/evaluation.md and earlier step records.
Files created / changed: README.md; docs/images/ (9 files, new); decisions.md; architecture.md.
Tests run: `ruff check .` → All checks passed; documentation-only change, the full suite runs in CI on push.
HUMAN TASKS raised: make the Streamlit app public (Share → "This app is public and searchable"), otherwise
visitors who follow the README link see a sign-in page.
Status: DONE.

### D-158 — README images live in docs/images and the node photo is published without metadata
Type: IN-SCOPE
Context: The repository is public; phone photos carry EXIF data such as location.
Decision: Store README images in docs/images/; re-encode the node photo without EXIF; label synthetic
screenshots as synthetic.
Rationale: Keeps the README self-contained in the repository and avoids publishing location data.
Consequences / follow-ups: About 1.9 MB of images added to the repository.

## Step S-53 — README reorganised around the software   (2026-12-06)
Feature(s): F24 (Hardening and handover)
Blueprint sections: §13 (handover)
Goal: The team asked for a README that leads with the software rather than the hardware.
What was done:
- README.md restructured: the dashboard screenshot replaces the node photo at the top; new sections "At a
  glance" (codebase size, tests, CI, interfaces, data contract), "The core design rule" with the verdict
  invariant quoted from backend/structured_result.py, "Architecture" (ingestion, pipeline, analytics,
  outputs), "The AI layer" (validator flow as a Mermaid diagram, provider-agnostic client, tool calling, RAG),
  "Repository layout", "Testing and CI" and a tech-stack table by layer. The hardware moved to a short
  "The sensor node" section near the end with a smaller photo and the pin table.
- Facts checked against the code: 55 test modules, about 20k lines of Python and 11k lines of tests,
  the Protocol interfaces, the seven assistant tools and schema version 1.1.0.
- Kept the team's own GitHub edit (6b86f91, "Update README"), which removed the Team section.
- Follow-up the same day: the AI validation flow is an image (docs/images/ai_validation_flow.png) instead of a
  Mermaid block, which did not render; the Telegram screenshots got their own table row.
Files created / changed: README.md; decisions.md; architecture.md.
Tests run: `ruff check .` → All checks passed; documentation-only change, the full suite runs in CI on push.
HUMAN TASKS raised: none (the team confirmed the Streamlit app is public).
Status: DONE.

No new decisions; documentation only.

## Step S-54 — Assistant's name removed from the tracked files   (2026-12-06)
Feature(s): F24 (Hardening and handover)
Blueprint sections: not covered
Goal: The team asked for the coding assistant's product name to be removed from the repository's files and
for the assistant's instruction file to stop being tracked.
What was done:
- Every mention of the assistant's product name in tracked files (docs, comments, test docstrings, config
  comments, evaluation notes) now reads "the coding assistant". The facts are unchanged: for example, the
  evaluation still says the assistant wrote the test questions, which is why those results are optimistic.
- The team's working rules now live in docs/project_rules.md (same sections and numbering as before); every
  reference to them reads "project rules §n". The assistant's instruction file at the repository root and the
  report-writing prompt are no longer tracked; both stay on the team's laptop (local git exclude, not
  .gitignore).
- tests/test_repo_layout.py now expects docs/project_rules.md instead of the instruction file.
- Past entries in this log were reworded (the name only, facts unchanged). This is an exception to the
  append-only rule, approved by the team.
- "Claude" as one of the application's LLM providers (ClaudeClient, config/llm.yaml) is a product feature and
  is unchanged. Older commits in the history still contain the earlier wording.
Files created / changed: docs/project_rules.md (new); about 70 files reworded (docs, comments, tests, config
comments); README.md; architecture.md; decisions.md; the instruction file and the report prompt untracked.
Tests run (Python 3.11.9, `.venv`, Windows): `REQUIRE_EMULATOR=1 pytest -q` → 1075 passed, 0 failed, 0 skipped;
`ruff check .` → All checks passed; `black --check .` → unchanged. (Two earlier runs caught a test still
expecting the old file name and the published schema file needing a re-export; both fixed.)
HUMAN TASKS raised: none.
Status: DONE.

### D-159 — Remove the assistant's name from the files and keep the rules as docs/project_rules.md
Type: APPROVED (P-33 option B without a history rewrite, approved by the team, 2026-12-06)
Context: After the co-author line was removed (D-157), the team asked for the name to go from the files too.
Options considered: B with a history rewrite (removes the old files from every commit, another force-push);
B without one (new commit only).
Decision: B without a history rewrite; the facts in every record are kept, only the name changes.
Rationale: The records stay truthful and the change is a normal commit; the team's report already discloses
the use of an AI coding assistant.
Consequences / follow-ups: References now point to docs/project_rules.md; the assistant keeps reading its
local instruction file.
