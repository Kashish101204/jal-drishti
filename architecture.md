# JAL-DRISHTI — Architecture (as built)

> This file describes what **actually exists** in the repository right now, not plans.
> It is updated after every step (CLAUDE.md §4.1). Secret values never appear here; only variable names.

---

## 1. Overview and the golden rule

JAL-DRISHTI is an intelligent water-pollution monitoring system for Indian freshwater sources
(CPG 109, TIET Patiala; mentor Dr. Rajesh Kumar, CSED). An ESP32 node measures pH, TDS, relative
turbidity and temperature (DS18B20), buffers every reading to SD and uploads to Firebase Realtime
Database. The backend turns readings into calibrated values, quality flags, derived chemistry, an
IS 10500:2012 verdict, a WQI, analytics, GenAI explanations, Telegram alerts, a dashboard and
EN / HI / PA PDF reports (blueprint §1, §2).

**Golden rule:** deterministic code makes every number and every safety verdict. ML and GenAI only
detect, predict, explain and communicate. The structured result (Pydantic-validated JSON) is the
single source of truth for every output.

**Current state (after S-03):** the project skeleton, tooling, CI and the setup checker (F00), plus the
structured result schema (F03), which every later stage will fill in and every output will read. No
sensing, processing or output code exists yet.

---

## 2. System diagram

Target pipeline (blueprint §2). Boxes marked `(not built)` do not exist yet.

```mermaid
flowchart LR
  FW["ESP32 unified firmware (not built, F01)"] --> SD["SD card CSV buffer"]
  FW --> FB["Firebase RTDB /readings (F02)"]
  FB --> ING["ingest (F02)"] --> CAL["calibrate (F04)"] --> QC["QC (F05)"] --> CHEM["chemistry (F06)"]
  CHEM --> COMP["IS 10500 compliance (F07)"] --> WQI["WQI (F08)"] --> AN["analytics / ML (F11-F15)"]
  AN --> SR[["STRUCTURED RESULT (F03, built: schema 1.0.0)"]]
  SR --> GEN["GenAI (F16-F21)"]
  SR --> TG["Telegram alerts (F10)"]
  SR --> DB["Dashboard (F09)"]
  SR --> PDF["PDF reports (F22)"]
```

---

## 3. Repository layout (as it actually is)

```
jal-drishti/
  CLAUDE.md  README.md  architecture.md  decisions.md
  .gitignore  .env.example  .pre-commit-config.yaml  pyproject.toml
  requirements.txt  requirements-dev.txt
  .github/workflows/ci.yml        pytest + ruff, firmware build, gitleaks CLI (full history)
  firmware/
    platformio.ini                esp32dev + native envs
    include/config.example.h      credential template (config.h is git-ignored)
    src/main.cpp                  PLACEHOLDER only (real sketch in F01)
    legacy/                       empty — original sketches not supplied yet
    test/                         host-side tests arrive in F01
  backend/
    structured_result.py          the structured result schema (F03)
    ingest/ calibration/ qc/ chemistry/ compliance/ wqi/      empty packages
    ml/{anomaly,classify,attribution,forecast}/ ml/models/    empty
    genai/ genai/rag/  alerts/ alerts/channels/  reports/{templates,fonts}/  api/
  bot/  dashboard/                empty packages
  scripts/check_setup.py          pre-setup checker (F00)
  scripts/export_schema.py        writes docs/schema/structured_result.schema.json (F03)
  config/README.md                config files added by later features
  data/raw/legacy/  data/cleaned/  data/labelled/  data/public/  data/synthetic/
  docs/blueprint/README.md        blueprint PDF must be placed here
  docs/schema/                    JSON Schema, synthetic example, README (F03)
  tests/test_check_setup.py  tests/test_repo_layout.py  tests/test_structured_result.py
```

---

## 4. Feature status

| F-ID | Feature | Priority | Status |
|---|---|---|---|
| F00 | Project setup | Must | IMPLEMENTED (CI green on GitHub; blueprint PDF still to be placed, HT-05) |
| F01 | Unified firmware | Must | PLANNED |
| F02 | Cloud data layer | Must | PLANNED |
| F03 | Structured result schema | Must | IMPLEMENTED (schema 1.0.0) |
| F04 | Calibration service | Must | PLANNED |
| F05 | Quality-control pipeline | Must | PLANNED |
| F06 | Derived chemistry | Must | PLANNED |
| F07 | IS 10500 compliance engine | Must | PLANNED |
| F08 | Water Quality Index | Must | PLANNED |
| F09 | Dashboard | Must / Should | PLANNED |
| F10 | Telegram bot and alert engine | Must | PLANNED |
| F11 | Anomaly and change-point detection | Should | PLANNED |
| F12 | Source attribution (rule-based) | Should | PLANNED |
| F13 | Pollution classification | Should / If time | PLANNED |
| F14 | LSTM forecasting | If time | PLANNED |
| F15 | COD proxy | If time (conditional) | FUTURE WORK (no lab COD data) |
| F16 | LLM client and G1 reports | Must | PLANNED |
| F17 | Conversational assistant (G2) | Should | PLANNED |
| F18 | Anomaly explainer (G3) | Should | PLANNED |
| F19 | RAG guidance (G4) | Should | PLANNED |
| F20 | Sensor-health assistant (G5) | Should | PLANNED |
| F21 | Voice notes (G6) | If time | PLANNED |
| F22 | PDF reports (EN / HI / PA) | Should | PLANNED |
| F23 | Testing and evaluation | Must (ongoing) | PLANNED |
| F24 | Hardening and handover | Must | PLANNED |

---

## 5. Modules

### 5.0 Project tooling and setup checker (F00)

- **Purpose and status:** repository skeleton, dependency pins, CI, secret hygiene and a checker that
  tells the team which pre-setup items (CLAUDE.md §0) are present. PROTOTYPE.
- **Inputs:** the local machine (tool versions), the repo folder, `.env.example`, `.env` (names only).
- **Outputs:** a PRESENT / MISSING table on stdout. Never any secret value.
- **Key files:** `scripts/check_setup.py`, `.github/workflows/ci.yml`, `.gitignore`,
  `pyproject.toml`, `requirements*.txt`, `firmware/platformio.ini`, `.pre-commit-config.yaml`.
- **Formulas and constants:** `REQUIRED_PYTHON = (3, 11)` (blueprint §2.1); `MIN_JAVA_MAJOR = 11`
  (CLAUDE.md §0.1, Firebase emulator requirement).
- **Config files used:** `.env.example` (names), `.env` (names that have a non-empty value).
- **Tests:**
  - `tests/test_check_setup.py`: name parsing, empty vs filled detection, a fake secret value never
    appears in the report, `config.h` checked for existence only, Java version parsing, serial-port
    status (no PlatformIO / no device / port found).
  - `tests/test_repo_layout.py`: every §12.1 folder and every F00 file exists; `.env`, `config.h`,
    service-account JSON and SQLite files are git-ignored; templates are not; `.env.example` holds no values.
- **Known limitations:** serial-port detection relies on PlatformIO (`pio device list`). It reports
  "no serial device found" when no board is plugged in. The checker cannot verify Firebase project
  details (§0.3) because they are secrets held by the team.
- **Viva notes:**
  - Secrets are kept out of git in two ways: `.gitignore` rules, and a gitleaks scan in CI and pre-commit.
  - The checker reads `.env` only to decide "is this name filled in?", then throws the value away; a test
    plants a fake secret and proves it never reaches the output.
  - CI runs three independent jobs (Python tests + lint, firmware build, secrets scan), so a break in
    one area is visible on its own.
  - Library versions are pinned, so the same code gives the same result on every laptop and in CI.

### 5.1 Structured result schema (F03)

- **Purpose and status:** defines the one JSON object that carries a device's reading, quality flags,
  derived values, IS 10500 compliance table, verdict, not-assessed list, WQI, events and forecasts.
  Every output channel reads only this object (blueprint §2, §8.2). IMPLEMENTED, schema version 1.0.0.
- **Inputs:** values produced by later pipeline stages (F02 ingest, F04 calibration, F05 QC, F06
  chemistry, F07 compliance, F08 WQI, F11-F14 analytics). None of them exist yet.
- **Outputs:** a validated, read-only `StructuredResult`. JSON via `model_dump_json()`, loaded back
  with `StructuredResult.model_validate_json()`.
- **Key files:** `backend/structured_result.py`; `scripts/export_schema.py`;
  `docs/schema/structured_result.schema.json` (generated); `docs/schema/structured_result.example.json`
  (synthetic); `docs/schema/README.md`.
- **Formulas and constants:**
  - Overall verdict = worst of the per-parameter statuses, EXCEEDED > PERMISSIBLE_ONLY > ACCEPTABLE;
    CANNOT_ASSESS is ignored (§6.1).
  - If nothing could be assessed, the verdict is `NOT_ASSESSABLE` (P-1, D-015).
  - `quality_flag` bits 1/2/4/8/16/32 (§3.2).
  - Allowed derived names: `ec_us_cm`, `salinity_ppt`, `do_saturation_mg_l`, `ph_temp_compensated` (§5.3).
  - WQI classes: Excellent / Good / Poor / Very poor / Unfit for drinking (§6.2).
  - Event types: spike / drift / change-point / fault (§4.2).
  - Cause confidence levels: low / low to medium / medium / high (§7.3).
- **Rules the schema enforces** (it refuses any result that breaks one):
  - No unknown fields (`extra="forbid"`).
  - Read-only (`frozen`, tuples).
  - No NaN or infinity.
  - The verdict must equal the worst status in the compliance table.
  - Each compliance value must be exactly the number in the reading.
  - Turbidity is judged only on `turb_ntu_est`; relative turbidity is always CANNOT_ASSESS.
  - `not_assessed` is never empty and never lists a measured parameter.
  - The WQI is always labelled "reduced-parameter WQI" and may only use parameters with a valid reading.
  - Ordering checks: window start <= end, reading inside the window, event end >= start, forecast
    target after made_at, forecast band contains `yhat`, window stats min <= mean <= max.
- **What it deliberately does NOT do:** compare values with IS 10500 limits (F07 does that, using
  `config/limits_is10500.json`), compute chemistry or the WQI, or range-check sensor values (out-of-range
  values are kept and flagged by QC, §5.2).
- **Config files used:** none. `limits_version` records which version of `config/limits_is10500.json`
  F07 used.
- **Tests:** `tests/test_structured_result.py` (37 tests):
  - The example validates and is labelled synthetic.
  - The §6.1 worked example gives EXCEEDED.
  - JSON round trip is lossless.
  - `overall_verdict` on 7 status combinations, including both NOT_ASSESSABLE cases.
  - Rejections: a softened verdict; ACCEPTABLE with nothing assessed; a rounded compliance value; an
    assessed status with no reading; uncalibrated turbidity given a status; duplicate rows; an empty or
    contradictory not-assessed list; an extra field (`cod_mg_l`); an invented derived quantity
    (`do_estimate_mg_l`); a derived value without a limitation; NaN; mutation after build.
  - Out-of-range values are kept.
  - `quality_flag` names match §3.2.
  - Window, event, forecast and WQI consistency.
  - The published JSON Schema is up to date.
- **Known limitations:**
  - Timestamps are required integers, so "untimed" rows (CLAUDE.md §9 item 2) cannot be represented
    yet. If P-2 is approved in F01, this needs a schema version bump.
  - Event `severity` is a free string until F11 defines its values.
  - Sensor-health scores (F05) are not in the schema yet. Adding them is a minor version bump.
  - The schema does not check that a status agrees with the limits; F07's tests cover that.
- **Viva notes:**
  - All numbers and the verdict live in one validated object. The dashboard, Telegram, PDF and the AI
    can only copy from it, never compute their own.
  - The object checks itself: if anyone (including ML or an LLM) changes the verdict without the
    table supporting it, building the result fails.
  - Numbers must match exactly, not "approximately", because a rounded pH of 6.5 would hide an
    exceedance at 6.40.
  - Uncalibrated turbidity can't be judged against an NTU limit. That's why there is a CANNOT_ASSESS
    status, and NOT_ASSESSABLE for the case where nothing could be judged.
  - Unknown fields are rejected, so a made-up measurement (COD, "estimated DO") can't sneak into a report.

---

## 6. Data model

**Structured result (F03, schema version 1.0.0)**: built. Full definition in
`backend/structured_result.py`; JSON Schema in `docs/schema/structured_result.schema.json`.

| Field | Type | Notes |
|---|---|---|
| `schema_version` | "1.0.0" | fixed |
| `source` | real / synthetic / public | honesty label (CLAUDE.md §8) |
| `device_id`, `area_id` | string | |
| `generated_at` | int | UTC epoch seconds |
| `window` | {start_ts, end_ts} | data period the result describes |
| `reading` | Reading | ts, ph, ph_mv, tds_ppm, tds_mv, temp_c, turb_rel, turb_mv, turb_ntu_est, quality_flag |
| `window_stats` | list | per field: n, min, mean, max |
| `derived` | list | name (4 allowed), value, unit, basis, limitation (§5.3) |
| `standard` | "IS 10500:2012" | fixed |
| `limits_version` | string | version of `config/limits_is10500.json` |
| `compliance` | list | parameter (ph/tds/turbidity), value, status, limit_acceptable, limit_permissible, note |
| `verdict` | ACCEPTABLE / PERMISSIBLE_ONLY / EXCEEDED / NOT_ASSESSABLE | worst of table (§6.1, P-1) |
| `not_assessed` | list of strings, never empty | "requires laboratory testing" |
| `wqi` | WQIResult or null | label, computable, value, wqi_class, parameters_used, rolling_24h_avg, reason |
| `events` | list | type, ts_start, ts_end, parameters, magnitude, severity, cause_category, cause_confidence, explanation |
| `forecasts` | list | parameter, made_at, target_ts, yhat, yhat_lower, yhat_upper, model_version |

**`quality_flag` bits (§3.2, `QualityFlag` in code):** 1 pH out of range, 2 TDS out of range,
4 turbidity out of range, 8 temperature sensor error, 16 ADC saturated, 32 SD error recovered.
F05 may add higher bits for backend QC checks.

Not built yet: Firebase paths (§4.1, F02), SQL tables (§4.2, F02), SD record format (§3.2, F01).

---

## 7. Interfaces

Not built yet. `LLMClient` (§8.1, F16), `AlertChannel` (§9.1, F10), storage (F02).

---

## 8. Configuration and secrets (names only)

Backend (`.env`, template `.env.example`):
`FIREBASE_PROJECT_ID`, `FIREBASE_DATABASE_URL`, `GOOGLE_APPLICATION_CREDENTIALS`, `DATABASE_URL`,
`TELEGRAM_TOKEN`, `TELEGRAM_ADMIN_CHAT_IDS`, `TELEGRAM_TEST_GROUP_ID`, `LLM_PROVIDER`,
`ANTHROPIC_API_KEY`, `GEMINI_API_KEY`.

Firmware (`firmware/include/config.h`, template `config.example.h`):
`WIFI_SSID`, `WIFI_PASSWORD`, `FIREBASE_API_KEY`, `FIREBASE_DATABASE_URL`, `FIREBASE_USER_EMAIL`,
`FIREBASE_USER_PASSWORD`, `DEFAULT_DEVICE_ID`, `DEFAULT_AREA_ID`.

Git-ignored secret patterns: `.env`, `.env.*` (except the example), `**/config.h` (except the example),
`*serviceAccount*.json`, `*service-account*.json`, `*-firebase-adminsdk-*.json`, `*.pem`, `*.key`, `secrets/`.

---

## 9. Data sources and labelling

| Folder | Holds | Status |
|---|---|---|
| `data/raw/` | Real device logs; never modified (CLAUDE.md §7) | empty |
| `data/raw/legacy/` | Original `water_data.csv` from the mid-sem sketches | empty — team has no copy yet |
| `data/cleaned/` | QC-passed data | empty |
| `data/labelled/` | Labelled data for ML | empty |
| `data/public/` | Kaggle / CPCB / India-WRIS — prototyping only | empty |
| `data/synthetic/` | Synthetic data for pipeline tests only, never for claimed accuracy | empty |

---

## 10. How to run

**Tools on this laptop (installed in S-01, all per-user, no admin):** Python 3.11.9 (winget),
PlatformIO 6.1.16 (`py -3.11 -m pip install --user`, Scripts folder added to user PATH), Firebase CLI
14.11.0 (`npm install -g`), Temurin JDK 17 (portable ZIP in `%LOCALAPPDATA%\Programs\Temurin`, on user
PATH, `JAVA_HOME` set), GitHub CLI 2.103.3 (winget). Open a new terminal after installs so PATH updates.

**Setup (Windows, from the repo root):**
```
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
pre-commit install
copy .env.example .env                                   # then fill in values yourselves
copy firmware\include\config.example.h firmware\include\config.h   # then fill in values
python scripts/check_setup.py
```

**Tests:** `pytest` and `ruff check .`

**Firmware build:** `pio run -d firmware -e esp32dev` (placeholder sketch until F01; verified SUCCESS
on 2026-10-30, flash use 20.4%).
**Flash:** `pio run -d firmware -e esp32dev -t upload --upload-port COMx`. Only after the team confirms
the board and port.

**Backend, bot, dashboard:** not built yet.

---

## 11. Open issues, HUMAN TASKS and pre-setup status

### Pre-setup status (CLAUDE.md §0), re-checked by Claude Code on 2026-10-30 (S-01)

| Item | Status | Notes |
|---|---|---|
| Git | PRESENT | 2.43.0.windows.1 |
| GitHub repository for CI | PRESENT | private repo Kashish101204/jal-drishti; CI green (run 41023324622) |
| Python 3.11 | PRESENT | 3.11.9; project venv `.venv` created; suite passes on it |
| PlatformIO Core CLI | PRESENT | 6.1.16; `pio run` SUCCESS |
| ESP32 serial port | NOT FOUND | no board plugged in at check time |
| Node.js LTS | PRESENT | v20.12.2 |
| Firebase CLI | PRESENT | 14.11.0 (`firebase login` still to be done by the team, needed from F02) |
| Java JDK >= 11 | PRESENT | Temurin 17.0.20.1 |
| Legacy sketches + `water_data.csv` (§0.2) | NOT AVAILABLE | team confirmed they do not have them (D-012) |
| Firebase project details (§0.3) | NOT CHECKED | team-held; never shared in chat |
| Service-account JSON outside repo (§0.3) | NOT CHECKED | team-held |
| `.env` and `config.h` created (§0.4) | MISSING | team to create from templates |
| Blueprint PDF in `docs/blueprint/` | MISSING | was provided in chat, not on disk |

### HUMAN TASKS

Closed in S-01 (done by Claude Code at the team's request): HT-01 Python 3.11, HT-02 PlatformIO and
firmware build, HT-03 Firebase CLI and Java installs, HT-06 legacy files (confirmed not available).
Closed in S-02: HT-04 (team logged in to GitHub; Claude Code created the private repo and pushed).

Open:
- **HT-02b Serial port.** Plug the ESP32 in by USB and run `pio device list`; report the COM port.
  Needed before any flashing in F01.
- **HT-03b Firebase login.** Run `firebase login` in a terminal (opens a browser). Needed from F02.
- **HT-05 Put the blueprint on disk.** Save `JAL-DRISHTI_Software_Blueprint.pdf` into `docs/blueprint/`.
- **HT-07 Fill in secrets.** Copy `.env.example` → `.env` and `config.example.h` → `config.h`, fill
  in the values yourselves (keep the service-account JSON outside the repo), then run
  `python scripts/check_setup.py` and report which names show MISSING.

### Open issues

- Without the legacy sketches, F01 will be written from the blueprint (§3) and the hardware pin map
  only; the team should confirm the current pH equation (blueprint §5.1 quotes pH = −5.70 × V + 12.73)
  and turbidity mapping when F01 starts.

---

## 12. Change history

| Date | Step | Summary |
|---|---|---|
| 2026-10-30 | S-00 | F00: repo skeleton per §12.1, tooling, CI, secret hygiene, `check_setup.py`, both docs |
| 2026-10-30 | S-01 | F00: tools installed, suite passes on Python 3.11, firmware builds, serial-port check fixed |
| 2026-10-30 | S-02 | F00: private GitHub repo created and pushed; CI green (gitleaks CLI fix); F00 IMPLEMENTED |
| 2026-10-30 | S-03 | F03: structured result schema 1.0.0 with self-consistency rules, example, JSON Schema; P-1 approved |
