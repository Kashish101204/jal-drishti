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

**Current state (after S-00):** only the project skeleton, tooling, CI definition and the setup checker
exist. No sensing, processing or output code has been written yet.

---

## 2. System diagram

Target pipeline (blueprint §2). Boxes marked `(not built)` do not exist yet.

```mermaid
flowchart LR
  FW["ESP32 unified firmware (not built, F01)"] --> SD["SD card CSV buffer"]
  FW --> FB["Firebase RTDB /readings (F02)"]
  FB --> ING["ingest (F02)"] --> CAL["calibrate (F04)"] --> QC["QC (F05)"] --> CHEM["chemistry (F06)"]
  CHEM --> COMP["IS 10500 compliance (F07)"] --> WQI["WQI (F08)"] --> AN["analytics / ML (F11-F15)"]
  AN --> SR[["STRUCTURED RESULT (F03)"]]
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
  .github/workflows/ci.yml        pytest + ruff, firmware build, gitleaks
  firmware/
    platformio.ini                esp32dev + native envs
    include/config.example.h      credential template (config.h is git-ignored)
    src/main.cpp                  PLACEHOLDER only (real sketch in F01)
    legacy/                       empty — original sketches not supplied yet
    test/                         host-side tests arrive in F01
  backend/
    ingest/ calibration/ qc/ chemistry/ compliance/ wqi/      empty packages
    ml/{anomaly,classify,attribution,forecast}/ ml/models/    empty
    genai/ genai/rag/  alerts/ alerts/channels/  reports/{templates,fonts}/  api/
  bot/  dashboard/                empty packages
  scripts/check_setup.py          pre-setup checker (F00)
  config/README.md                config files added by later features
  data/raw/legacy/  data/cleaned/  data/labelled/  data/public/  data/synthetic/
  docs/blueprint/README.md        blueprint PDF must be placed here
  tests/test_check_setup.py  tests/test_repo_layout.py
```

---

## 4. Feature status

| F-ID | Feature | Priority | Status |
|---|---|---|---|
| F00 | Project setup | Must | PROTOTYPE (built and tested locally; CI not yet run, human tasks open — see §11) |
| F01 | Unified firmware | Must | PLANNED |
| F02 | Cloud data layer | Must | PLANNED |
| F03 | Structured result schema | Must | PLANNED |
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
    appears in the report, `config.h` checked for existence only, Java version parsing.
  - `tests/test_repo_layout.py`: every §12.1 folder and every F00 file exists; `.env`, `config.h`,
    service-account JSON and SQLite files are git-ignored; templates are not; `.env.example` holds no values.
- **Known limitations:** serial-port detection relies on PlatformIO (`pio device list`); without it,
  the port is reported as unknown. The firmware build is defined but has not been run on this laptop
  (PlatformIO not installed).
- **Viva notes:**
  - Secrets are kept out of git in two ways: `.gitignore` rules, and a gitleaks scan in CI and pre-commit.
  - The checker reads `.env` only to decide "is this name filled in?", then throws the value away; a test
    plants a fake secret and proves it never reaches the output.
  - CI runs three independent jobs (Python tests + lint, firmware build, secrets scan), so a break in
    one area is visible on its own.
  - Library versions are pinned, so the same code gives the same result on every laptop and in CI.

---

## 6. Data model

Not built yet. Target schemas: Firebase paths (blueprint §4.1), SQL tables (§4.2), SD record format and
`quality_flag` bits (§3.2), structured-result schema (F03). This section is filled in by F01–F03.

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

**Firmware build:** `pio run -d firmware -e esp32dev` (placeholder sketch until F01).
**Flash:** `pio run -d firmware -e esp32dev -t upload --upload-port COMx`. Only after the team confirms
the board and port.

**Backend, bot, dashboard:** not built yet.

---

## 11. Open issues, HUMAN TASKS and pre-setup status

### Pre-setup status (CLAUDE.md §0), checked by Claude Code on 2026-10-30

| Item | Status | Notes |
|---|---|---|
| Git | PRESENT | 2.43.0.windows.1 |
| GitHub repository for CI | MISSING | no remote configured |
| Python 3.11 | MISSING | only 3.13.5 installed; tests ran on 3.13 for now (D-006) |
| PlatformIO Core CLI | MISSING | `pio` not on PATH |
| ESP32 serial port | UNKNOWN | cannot list without PlatformIO |
| Node.js LTS | PRESENT | v20.12.2 |
| Firebase CLI | MISSING | `firebase` not on PATH |
| Java JDK >= 11 | MISSING | `java` not on PATH |
| Legacy sketches + `water_data.csv` (§0.2) | MISSING | team reports they do not have them |
| Firebase project details (§0.3) | NOT CHECKED | team-held; never shared in chat |
| Service-account JSON outside repo (§0.3) | NOT CHECKED | team-held |
| `.env` and `config.h` created (§0.4) | MISSING | team to create from templates |
| Blueprint PDF in `docs/blueprint/` | MISSING | was provided in chat, not on disk |

### HUMAN TASKS (open)

- **HT-01 Install Python 3.11.** `winget install Python.Python.3.11` (or the python.org installer).
  Then from the repo root: `py -3.11 -m venv .venv`, `.venv\Scripts\activate`,
  `pip install -r requirements-dev.txt`, `pytest`, `ruff check .`. Report the pytest summary line.
- **HT-02 Install PlatformIO.** Outside the project venv (it conflicts with FastAPI's starlette pin,
  D-002): `py -3.11 -m pip install --user platformio==6.1.16`, and make sure `pio` is on PATH. Then `pio run -d firmware -e esp32dev` and report whether it says SUCCESS.
  Plug in the ESP32 and run `pio device list`; report the COM port.
- **HT-03 Install Firebase CLI and Java.** `npm install -g firebase-tools`, `firebase login`, and a
  JDK 11+ (e.g. `winget install EclipseAdoptium.Temurin.17.JDK`). Needed from F02 (rules tests).
- **HT-04 Create the GitHub repository and push.** Create an empty private repo, then
  `git remote add origin <url>` and `git push -u origin main`. Report whether all three CI jobs
  (tests, firmware, secrets-scan) are green.
- **HT-05 Put the blueprint on disk.** Save `JAL-DRISHTI_Software_Blueprint.pdf` into `docs/blueprint/`.
- **HT-06 Legacy code and data.** The team does not currently have the original SD-logging sketch,
  Firebase sketch or `water_data.csv`. If any copy turns up (old laptop, email, mid-sem submission),
  place the files in one folder and ask Claude Code to import them unchanged into `firmware/legacy/`
  and `data/raw/legacy/`. If none exists, tell Claude Code so it can be recorded as "not available".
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
