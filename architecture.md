# JAL-DRISHTI — Architecture (as built)

> This file describes what **actually exists** in the repository right now, not plans.
> It is updated after every step (project rules §4.1). Secret values never appear here; only variable names.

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

**Current state (after S-10):** what exists so far:
- **F01 unified firmware:** runs on the board and logs one row per minute to the SD card.
  - Since S-13 it uploads to Firebase over a 2.4 GHz phone hotspot.
  - Real readings flow through the whole pipeline into `readings_clean`, `compliance` and `wqi`.
  - The §3.4 acceptance tests are HUMAN TASKS.
- **F00 project setup:** tooling, CI and the setup checker.
- **F03 structured result schema** (version 1.1.0).
- **F02 cloud data layer:** Firebase security rules, an ingestion worker that copies device
  readings into SQLite, and the SQLite store with every table. Tested on the emulator, but not yet
  deployed to the real project.
- **F04 calibration service:** maths and tools. No real calibration has been done yet.
- **F05 quality control:** a pipeline that turns raw readings into calibrated, quality-flagged rows
  in `readings_clean`.
- **F06 derived chemistry:** EC, coarse salinity and theoretical DO saturation, computed in the same
  pipeline.
- **F07 IS 10500 compliance engine:** a per-parameter status and an overall verdict for every
  reading, stored in the `compliance` table.
- **F08 reduced-parameter WQI:** computed for every reading and stored in the `wqi` table. It is
  "not computable" until TDS is calibrated (P-15).

The deterministic core is therefore complete in software: raw → calibrate → QC → chemistry →
IS 10500 → WQI.
- **F09 dashboard:** Streamlit pages over the processed store, plus a labelled synthetic demo dataset.
- **F16 GenAI G1 reports:** an `LLMClient` (Claude, Gemini), plain-language reports in English,
  Hindi and Punjabi, a mandatory validator, one retry and fixed templates. Tested with simulated
  LLM answers only; the first real API run waits for the team's API key (HT-24).

- **F17 assistant (G2):** questions on Telegram (/ask) and the dashboard are answered by the LLM
  through seven whitelisted, validated tools.
  - Drinking questions get the engine's verdict first; medical questions are refused.
  - Answers may only use numbers the tools returned.
  - Tested with simulated LLM turns; the real tool-call measurement needs the key and approval
    (HT-28).
- **F14 forecasting (S-24, S-25):** pH, TDS and relative turbidity 1, 3 and 6 hours ahead
  with an LSTM (PyTorch) and the three mandatory baselines, scored by MAE and RMSE per model
  and horizon. The worker retrains weekly and stores forecasts hourly. Forecasts appear on the
  dashboard (forecast vs actual), in the assistant and in the PDF, and can raise a WARNING-only
  early alert. Evaluated on public Indian river data (`docs/evaluation.md`). There are no results
  from this node: it has 3 readings, and §7.4 asks for several weeks (HT-30).
- **F18 anomaly explainer (G3):** each anomaly or drift alert says, in one or two sentences
  in the reader's language, what the readings did and the rule-chosen likely cause, with its
  uncertainty. The LLM only words it; checks reject a changed cause, a missing "likely",
  invented numbers and "safe" claims, and a fixed template takes over. Also on the
  dashboard's Analytics page.
- **F19 document search (G4):** questions about what a parameter means or what its limits are
  are answered from IS 10500:2012 and WHO documents, with the source and clause cited. Low
  confidence gets "not covered in the guidelines I have". Retrieval is measured (81 % on 36
  questions; Hindi and Punjabi weaker). Tested with simulated LLM answers; the real model and
  the team's groundedness check are pending (HT-24, HT-33).
- **F20 sensor-health assistant (G5):** code finds each sensor's symptoms (QC flags, today's
  health score, calibration age, drift, missing data). The checks come only from the team's
  knowledge base (`config/maintenance_kb.yaml`, approved by the team); the LLM may only reorder
  them and give reasons, which are validated. The checklist goes to admins with the
  MAINTENANCE alert and into a maintenance log (P-25), shown on the dashboard's Admin page.
- **F22 PDF reports:** daily and weekly reports in English, Hindi and Punjabi with the seven §10.2
  sections. Numbers come from the structured result; only the summary comes from G1. Hindi and
  Punjabi are shaped correctly (P-24). The PDFs go out by /report, the daily summary and a
  weekly job.
- **F11 anomaly detection + F12 likely causes:** EWMA, CUSUM, PELT, Isolation Forest and a
  drift check against the device's own baseline. Each event gets a likely cause from the §7.3
  signature table. Events are stored, shown on the dashboard, given to G1, and can raise a
  WARNING. Measuring the detectors on real logs is still pending (HT-27).
- **F13 rule-based pollution class:** Safe / Marginal / Polluted / Unsafe from the verdict and
  the WQI (P-22), shown only on the dashboard's Analytics page, after the verdict. It is also
  the label generator for a later ML model.
- **F10 Telegram bot and alert engine:** the §9.2 commands, the §9.3 alert rules (confirmation,
  hysteresis, cooldown, escalation, recovery, quiet mode) and EN/HI/PA messages. It is in TEST
  MODE: everything goes only to the team's test group until the team switches it off. Not yet
  run against Telegram (needs the bot token and test group, HT-25 / HT-26).

Dropped by the team as future work (D-130): the ML classifier (F13 ML part), the COD proxy (F15) and
voice notes (F21). The SMS channel is a disabled stub
(§9.1).

---

## 2. System diagram

Target pipeline (blueprint §2). Boxes marked `(not built)` do not exist yet.

```mermaid
flowchart LR
  FW["ESP32 unified firmware (F01, built; not yet run on the board)"] --> SD["SD card CSV buffer"]
  FW --> FB["Firebase RTDB /readings + security rules (F02, built)"]
  FB --> ING["ingest worker -> SQLite readings_raw (F02, built)"] --> CAL["calibrate (F04, built)"] --> QC["QC -> readings_clean (F05, built)"] --> CHEM["chemistry: EC, salinity, DO saturation (F06, built)"]
  CHEM --> COMP["IS 10500 compliance -> compliance table (F07, built)"] --> WQI["WQI -> wqi table (F08, built)"] --> AN["analytics / ML: F11-F14 built, F15 future work"]
  AN --> SR[["STRUCTURED RESULT (F03, built: schema 1.0.0)"]]
  SR --> GEN["GenAI: G1 reports (F16), assistant (F17), anomaly explainer (F18), document search (F19), sensor-health checklist (F20) built; F21 future work"]
  SR --> TG["Telegram bot + alerts (F10, built; test mode)"]
  SR --> DB["Dashboard (F09, built)"]
  SR --> PDF["PDF reports EN/HI/PA (F22, built)"]
```

---

## 3. Repository layout (as it actually is)

```
jal-drishti/
  README.md  architecture.md  decisions.md
  .gitignore  .env.example  .pre-commit-config.yaml  pyproject.toml
  firebase.json                   Firebase CLI config: rules file + local emulator (F02)
  requirements.txt  requirements-dev.txt
  .github/workflows/ci.yml        pytest + ruff, firmware build, gitleaks CLI (full history)
  firmware/
    platformio.ini                esp32dev (+ OneWire, DallasTemperature, FirebaseClient) and native envs
    include/config.example.h      credential template (config.h is git-ignored)
    include/jd_settings.h         non-secret settings: frozen pins, intervals, placeholders (F01)
    src/main.cpp                  the unified sketch: Arduino glue and millis() scheduler (F01)
    lib/jd_core/                  pure logic: conversions, flags, formats, back-fill, back-off (F01)
    (upload_speed = 115200 in platformio.ini: this board's CH340 drops long fast transfers, S-12)
    test/test_core/test_main.cpp  21 Unity host tests of lib/jd_core (run in CI)
    legacy/                       empty — original sketches not available (D-012)
  backend/
    structured_result.py          the structured result schema (F03)
    store.py                      SQLite processed store, all tables (F02)
    ingest/records.py             Firebase record -> RawReading (field mapping) (F02)
    ingest/source.py              ReadingSource interface + FirebaseSource (F02)
    ingest/worker.py              polling ingestion worker (F02)
    calibration/ph.py             pH fit (2/3-point) + Nernst temperature compensation (F04)
    calibration/tds.py            §3.3 polynomial + fitted k/offset correction (F04)
    calibration/turbidity.py      NTU = a x V + b with valid range (F04)
    calibration/metrics.py        MAE, RMSE, R^2, repeatability, drift (F04)
    calibration/history.py        calibration_history storage + which calibration applies (F04)
    calibration/apply.py          raw reading -> calibrated reading (F04)
    pipeline.py                   readings_raw -> calibrate -> QC -> readings_clean (F05)
    qc/thresholds.py              loads + validates config/thresholds.yaml (F05)
    qc/checks.py                  range, Hampel spike, flatline, rate-of-change checks (F05)
    qc/run.py                     all checks -> per-sensor quality_flag bits (F05)
    qc/flags.py                   which bits belong to which sensor; ML / alert helpers (F05)
    qc/series.py                  gaps, short-gap interpolation, spike replacement, on demand (F05)
    qc/health.py                  daily per-sensor flagged fraction (F05)
    chemistry/settings.py         loads config/chemistry.yaml: the one EC<->TDS factor (F06)
    chemistry/derived.py          EC, salinity, Benson-Krause DO saturation + basis/limitation (F06)
    compliance/limits.py          loads + validates config/limits_is10500.json (F07)
    compliance/engine.py          IS 10500 statuses, overall verdict, verdict sentences (F07)
    wqi/index.py                  reduced-parameter WQI, class, 24 h rolling average (F08)
    results.py                    builds the structured result for a device (used by F09/F10/F16/F22)
    terms.py                      Hindi / Punjabi words for engine output: verdicts, statuses, severities,
                                  events, flags, lab tests, dates, engine notes (S-41, D-144)
    ml/classify/rules.py          rule-based pollution class (P-22) and ML label generator (F13)
    ml/anomaly/detectors.py       EWMA, CUSUM, PELT, Isolation Forest, drift slope (F11)
    ml/anomaly/events.py          detections -> dated, attributed events; events table; CLI (F11)
    ml/anomaly/inject.py          synthetic event injection and scoring for real logs (F11)
    ml/anomaly/settings.py        `anomaly:` settings from config/thresholds.yaml (F11)
    ml/attribution/rules.py       §7.3 signature table: likely cause and confidence (F12)
    ml/forecast/settings.py       `forecast:` settings from config/thresholds.yaml (F14)
    ml/forecast/prep.py           10-min steps, short-gap filling, split, scaler, windows (F14)
    ml/forecast/baselines.py      persistence, moving average, Holt-Winters (F14)
    ml/forecast/lstm.py           the PyTorch LSTM and its training with early stopping (F14)
    ml/forecast/train.py          train + score + versioned model files; command line (F14)
    ml/forecast/predict.py        hourly forecasts into the forecasts table (F14)
    ml/forecast/models.py         model folders and metadata, without PyTorch (F14)
    ml/models/                    trained forecast models (git-ignored; made by the worker)
    genai/client.py               LLMClient protocol, ClaudeClient, GeminiClient, config loader (F16)
    genai/prompts.py              G1 system prompt (§8.2), display JSON input, output format (F16)
    genai/validator.py            mandatory post-generation validator (F16)
    genai/templates.py            fixed EN/HI/PA template reports (fallback) (F16)
    genai/g1_report.py            G1 flow: LLM -> validator -> retry -> template; command line (F16)
    genai/llm_log.py              writes every LLM call to llm_log (hashes only) (F16)
    genai/tools.py                the seven whitelisted assistant tools, validated (F17)
    genai/assistant.py            G2 loop: verdict first, refusals, answer checks, limits (F17)
    genai/anomaly_explainer.py    G3: event + nearby readings -> checked 1-2 sentence explanation (F18)
    genai/sensor_health.py        G5: diagnosis, knowledge-base checklist, LLM order, maintenance log (F20)
    alerts/settings.py            alert settings from config/thresholds.yaml `alerts:` (F10)
    alerts/rules.py               §9.3 rules: severity, confirmation, cooldown, hysteresis (F10)
    alerts/engine.py              recipients, test/quiet mode, throttled delivery, daily summary (F10)
    alerts/messages.py            §9.4 alert and /status messages in EN/HI/PA (F10)
    alerts/subscribers.py         subscriber records: consent, language, level, delete (F10)
    alerts/log.py                 alerts_log rows, quiet mode, delivery statistics (F10)
    alerts/channels/base.py       AlertChannel interface, DeliveryResult (F10)
    alerts/channels/telegram.py   TelegramChannel: 429 back-off, 403 -> blocked (F10)
    alerts/channels/sms_stub.py   SmsChannel, disabled stub (F10)
    reports/pdf.py                PDF reports: content (§10.2 sections), font runs, ReportLab (F22)
    reports/texts.py              report labels and sentences in EN/HI/PA (F22)
    reports/fonts/                Noto Sans, Noto Sans Devanagari, Noto Sans Gurmukhi + OFL (F22)
    genai/rag/documents.py        cleared documents -> clean text, page limits, headings (F19)
    genai/rag/chunks.py           300-450 token chunks, 50 overlap, clause and page kept (F19)
    genai/rag/index.py            embeddings, ChromaDB, retrieval, re-rank; command line (F19)
    reports/templates/  api/    empty
  bot/main.py                     python-telegram-bot handlers and the alert jobs (F10)
  bot/commands.py                 what each command does, as testable functions (F10)
  bot/texts.py                    bot interface texts in EN/HI/PA (F10)
  bot/trend_chart.py              /trend PNG chart with matplotlib (F10, P-21)
  dashboard/app.py                Streamlit entry point: navigation, language, data choice, render (F09)
  dashboard/views.py              the twelve pages (F09)
  dashboard/data.py               tested data functions behind the pages (F09)
  dashboard/ui.py                 design tokens, style sheet and HTML pieces (F09, S-31)
  dashboard/charts.py             all Plotly charts, in one style (F09, S-31)
  dashboard/i18n.py               interface texts in English, Hindi and Punjabi (F09, S-31)
  dashboard/assets/logo.svg       the sidebar logo (F09, S-31)
  .streamlit/config.toml          dashboard theme (F09, S-31)
  scripts/check_setup.py          pre-setup checker (F00)
  scripts/export_schema.py        writes docs/schema/structured_result.schema.json (F03)
  scripts/set_device_claim.py     one-time: tag a device's Firebase account with its device_id (F02)
  scripts/calibrate.py            team calibration command: fit, save, window-stats, validate (F04)
  scripts/make_demo_data.py       builds the SYNTHETIC demo database data/synthetic/demo.sqlite (F09)
  scripts/evaluate_detectors.py   F11 detector evaluation on real logs -> docs/evaluation.md
  scripts/evaluate_assistant.py   F17 tool-call correctness (paid; needs --yes) -> docs/evaluation.md
  scripts/telegram_chat_ids.py    team helper: lists chat IDs that messaged the bot, for .env (F10)
  scripts/fetch_public_sources.py downloads and checks the files in data/public/SOURCES.json (S-26)
  scripts/evaluate_rag.py         F19 hit rate and refusals; groundedness sheet -> docs/evaluation.md
  scripts/evaluate_forecast_public.py  F14 on public Indian river data -> docs/evaluation.md
  scripts/evaluate_g1.py          F16 number consistency and verdict fidelity (§8.9) -> docs/evaluation.md
  scripts/make_rating_sheets.py   §8.9 translation-rating sheet and readability survey forms (S-46)
  scripts/score_human_ratings.py  scores the two filled-in sheets -> docs/evaluation.md (S-46)
  scripts/make_cloud_secrets.py   writes the Streamlit Secrets block from .env + key file, names only (P-31)
  cloud/streamlit_app.py          Streamlit Community Cloud entry point: secrets, services, dashboard (P-30)
  cloud/runtime.py                cloud collector (Firebase every 30 s) and bot thread, once per process
  cloud/package_demo.py           rebuilds the SYNTHETIC demo and packs cloud/demo.sqlite.gz
  cloud/demo.sqlite.gz            the packed 30-day SYNTHETIC demo (forecasts, replayed alerts)
  cloud/demo_models/*.json        descriptions of the demo's forecast models (no weights)
  cloud/requirements.txt          slim dependencies, every package pinned (no PyTorch, no ChromaDB)
  docs/deploy_cloud.md            the team's steps to publish the free link
  config/README.md                config files added by later features
  config/database.rules.json      Firebase Realtime Database security rules (F02)
  config/thresholds.yaml          QC thresholds (F05) and alert-rule settings (F10), each with its source
  config/chemistry.yaml           the single EC<->TDS factor k = 0.5 (F06, P-11)
  config/limits_is10500.json      IS 10500:2012 limits + not-assessed list, versioned (F07)
  config/areas.json               areas and their devices; the pilot area name is a placeholder (F09)
  config/llm.yaml                 LLM model, effort, max tokens, timeout; G1, assistant, G3, G5 settings
  config/maintenance_kb.yaml      sensor-failure knowledge base for G5 (F20)
  data/raw/legacy/  data/cleaned/  data/labelled/  data/public/  data/synthetic/
  data/labelled/guidance_questions.json   42 questions with expected source and page (F19)
  data/chroma/                    the search index (git-ignored; made by backend.genai.rag.index)
  docs/guidance/parameter_notes.md   notes per parameter, indexed (F19)
  docs/final_checklist.md  docs/demo_script.md   handover (F24)
  docs/project_rules.md           the team's working rules (testing, honesty, secrets, proposals)
  data/public/SOURCES.json  README.md   what was downloaded, from where, checksums, licence notes
  data/public/guidelines/  data/public/datasets/   the downloads themselves (git-ignored)
  data/labelled/assistant_questions.json   21 questions with the expected tool (F17)
  docs/blueprint/README.md        blueprint PDF must be placed here
  docs/schema/                    JSON Schema, synthetic example, README (F03)
  tests/conftest.py               Firebase emulator fixture (starts/reuses it; demo project)
  tests/test_check_setup.py  tests/test_repo_layout.py  tests/test_structured_result.py
  tests/test_store.py  tests/test_ingest_records.py  tests/test_ingest_worker.py
  tests/test_database_rules.py  tests/test_ingest_emulator.py  tests/test_set_device_claim.py
  tests/test_calibration_{ph,tds,turbidity,metrics,history,apply}.py  tests/test_calibrate_script.py
  tests/test_qc_{checks,run,series,health}.py  tests/test_pipeline.py  tests/test_chemistry.py
  tests/test_compliance.py  tests/test_wqi.py  tests/test_firmware_constants.py
  tests/test_results_builder.py  tests/test_dashboard.py
  tests/genai_helpers.py  tests/test_genai_{validator,client,report}.py
  tests/alert_helpers.py  tests/test_alert_rules.py  tests/test_alert_engine.py  tests/test_bot.py
  tests/test_classify.py  tests/test_anomaly_detectors.py  tests/test_anomaly_events.py
  tests/test_attribution.py  tests/test_injection.py  tests/test_reports_pdf.py
  tests/test_assistant_tools.py  tests/test_assistant.py  tests/test_assistant_eval.py
  tests/test_sensor_health.py  tests/test_anomaly_explainer.py  tests/test_forecast.py
  tests/test_forecast_outputs.py  tests/test_public_sources.py  tests/test_rag.py
  tests/test_forecast_public.py
```

---

## 4. Feature status

| F-ID | Feature | Priority | Status |
|---|---|---|---|
| F00 | Project setup | Must | IMPLEMENTED (CI green on GitHub; blueprint PDF in docs/blueprint) |
| F01 | Unified firmware | Must | PROTOTYPE (running on the board; uploads real data; §3.4 acceptance tests HT-21 open) |
| F02 | Cloud data layer | Must | IMPLEMENTED (real readings flow board → Firebase → SQLite, S-13) |
| F03 | Structured result schema | Must | IMPLEMENTED (schema 1.1.0) |
| F04 | Calibration service | Must | PROTOTYPE (maths + tools tested; real calibration = HT-11..HT-15, blocked on F01) |
| F05 | Quality-control pipeline | Must | IMPLEMENTED (thresholds partly PROVISIONAL: tune on real data) |
| F06 | Derived chemistry | Must | PROTOTYPE (built + tested; DO table values to verify, HT-17) |
| F07 | IS 10500 compliance engine | Must | PROTOTYPE (built + tested incl. §6.1 example; limits checked against the IS 10500:2012 text and accepted by the team, D-129) |
| F08 | Water Quality Index | Must | IMPLEMENTED (P-14 fixes; not computable until TDS is calibrated, P-15) |
| F09 | Dashboard | Must / Should | IMPLEMENTED (all pages; Must pages shown on real data) |
| F10 | Telegram bot and alert engine | Must | PROTOTYPE (every command checked live by the team in the test group on the SYNTHETIC demo, 2026-11-25; test mode on; real-sample alert HT-26 steps 2-3 pending the node) |
| F11 | Anomaly and change-point detection | Should | PROTOTYPE (built and tested on crafted series; real-log evaluation HT-27 pending) |
| F12 | Source attribution (rule-based) | Should | IMPLEMENTED (§7.3 table, P-23; every rule tested) |
| F13 | Pollution classification | Should / If time | IMPLEMENTED (rule-based, P-22); ML part FUTURE WORK (dropped by the team, D-130) |
| F14 | LSTM forecasting | If time | PROTOTYPE (pipeline and outputs built; evaluated on public Indian river data against baselines; no results on this node, which needs several weeks of logging, HT-30) |
| F15 | COD proxy | If time (conditional) | FUTURE WORK (dropped by the team, D-130; no lab COD data) |
| F16 | LLM client and G1 reports | Must | IMPLEMENTED (validator pass on the first try 91 % on 102 reports, below the 95 % aim, and verdict fidelity 100 %, Gemini, S-46; Hindi and Punjabi native-speaker reviewed, HT-23) |
| F17 | Conversational assistant (G2) | Should | IMPLEMENTED (tool-call correctness 21/21 on Gemini, 2026-11-14; Telegram /ask seen live with HT-26) |
| F18 | Anomaly explainer (G3) | Should | PROTOTYPE (built and tested with simulated LLM answers; no real LLM run yet, HT-24; Hindi and Punjabi texts and word lists native-speaker reviewed, HT-23) |
| F19 | RAG guidance (G4) | Should | PROTOTYPE (retrieval hit rate 81 %; groundedness sheet written with real answers, 2026-11-14; team grading HT-33 pending) |
| F20 | Sensor-health assistant (G5) | Should | PROTOTYPE (built and tested with crafted faults and simulated LLM answers; knowledge base approved by the team, D-129; no real LLM run yet, HT-24) |
| F21 | Voice notes (G6) | If time | FUTURE WORK (dropped by the team, D-130) |
| F22 | PDF reports (EN / HI / PA) | Should | IMPLEMENTED (numbers tested; rendering checked; Hindi and Punjabi native-speaker reviewed, HT-23; /report PDF delivered in the team's live test, HT-26 step 0; scheduled daily and weekly sends not yet seen live) |
| F23 | Testing and evaluation | Must (ongoing) | PARTIAL (all automated tests pass; measured results in `docs/evaluation.md`; team ratings, live and real-log results pending) |
| F24 | Hardening and handover | Must | PARTIAL (handover docs and fresh-clone check done; free cloud link built and checked locally, publishing it is HT-37; items needing the team are listed in `docs/final_checklist.md`) |

---

## 5. Modules

### 5.0 Project tooling and setup checker (F00)

- **Purpose and status:** repository skeleton, dependency pins, CI, secret hygiene and a checker that
  tells the team which pre-setup items (project rules §0) are present. PROTOTYPE.
- **Inputs:** the local machine (tool versions), the repo folder, `.env.example`, `.env` (names only).
- **Outputs:** a PRESENT / MISSING table on stdout. Never any secret value.
- **Key files:** `scripts/check_setup.py`, `.github/workflows/ci.yml`, `.gitignore`,
  `pyproject.toml`, `requirements*.txt`, `firmware/platformio.ini`, `.pre-commit-config.yaml`.
- **Formulas and constants:** `REQUIRED_PYTHON = (3, 11)` (blueprint §2.1); `MIN_JAVA_MAJOR = 11`
  (Project rules §0.1, Firebase emulator requirement).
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
  - Timestamps are required integers, so "untimed" rows (project rules §9 item 2) cannot be represented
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

### 5.2 Cloud data layer (F02)

- **Purpose and status:** gets device readings from Firebase into the local SQLite store safely.
  - Security rules stop anyone except the device itself from writing its data, and stop anyone except
    the backend from reading it.
  - The ingestion worker copies new readings into SQLite without duplicates.
  - The worker then tells the processing pipeline which time to recompute from.
  - Status: IMPLEMENTED. Emulator tests; rules live with anonymous access refused (S-11).
  - On 2026-10-31 (S-13) real readings from the board reached Firebase through the rules, including
    one back-filled pre-NTP row. They were ingested (fetched 3, inserted 3, duplicates 0, rejected 0)
    and processed into readings_clean (3), compliance (9) and wqi (3).
- **Inputs:** Firebase `/readings/{device_id}/{ts}` records in the exact §4.1 shape, written by the
  device (F01). During development they are synthetic and written by the tests.
- **Outputs:** rows in SQLite `readings_raw` (P-3), plus a call `pipeline.process(device_id, from_ts)`
  for each device that received new rows. The pipeline is a logging placeholder until F04/F05 exist.
- **Key files:**
  - `config/database.rules.json`, `firebase.json`
  - `backend/store.py`
  - `backend/ingest/records.py`, `backend/ingest/source.py`, `backend/ingest/worker.py`
  - `scripts/set_device_claim.py`
- **How ingestion works (§4.4):**
  1. Every 30 s, for each device: watermark = newest ts already in `readings_raw`.
  2. Fetch keys after the watermark, 500 per page, oldest first.
  3. Validate each record. Bad ones are counted and logged, never fatal.
  4. Insert in ts order. Duplicates of (device_id, ts) are skipped by the primary key.
  5. Call the pipeline from the earliest new ts. Back-filled rows after an outage are therefore
     processed in order, and windows computed before they arrived are recomputed.

  The watermark works because the firmware uploads its SD backlog oldest first (§3.1). `--resync`
  re-reads the whole history for any other case.
- **Field mapping (P-4), the only place it happens:**

  | Firebase (§4.1) | SQLite (P-4) | Unit |
  |---|---|---|
  | pH | ph | pH |
  | pH_mV | ph_mv | mV |
  | TDS_ppm | tds_ppm | ppm |
  | tds_mV | tds_mv | mV |
  | temp_C | temp_c | °C |
  | turb_pct | turb_rel | % (relative) |
  | turb_mV | turb_mv | mV |
  | q | quality_flag | bit field |

  Values are never scaled.
- **Security rules (§4.3):**
  - Default is deny all.
  - A device account can write `/readings/{id}/{ts}` and `/devices/{id}/latest` only when its token
    carries the claim `device_id == id` (D-022).
  - Writes must have a 10-digit numeric ts key and exactly the 8 §4.1 numeric fields; `q` must be a
    non-negative integer.
  - Devices cannot delete anything, cannot read `/readings`, and can read only their own `/devices/{id}`.
  - `meta` and `calib` are admin-only.
  - The backend uses the Admin SDK, which bypasses the rules and reads everything.
- **Constants:** `POLL_INTERVAL_S = 30` (§4.4); `PAGE_SIZE = 500` (a day's backlog at 1/min is 1440
  rows); `TS_KEY_DIGITS = 10` (so that string order equals time order); `DB_SCHEMA_VERSION = 2` (since
  S-22: `maintenance_log` added, P-25).
- **Config:** `DATABASE_URL`, `FIREBASE_DATABASE_URL`, `FIREBASE_PROJECT_ID`,
  `GOOGLE_APPLICATION_CREDENTIALS` (names only); optional `FIREBASE_DATABASE_EMULATOR_HOST` for local runs.
- **Tests:** 69 new tests (plus 2 layout checks for `firebase.json` and the rules file).
  - `test_store.py`: all 10 tables; unit-named columns; dedup; first write wins; CHECK constraints
    tied to the schema enums; URL parsing.
  - `test_ingest_records.py`: exact field mapping with values unchanged; 10-digit keys; text, boolean,
    negative, fractional and unknown fields rejected.
  - `test_ingest_worker.py` (fake source):
    - first run, watermark resume, 30-minute back-fill, independent devices;
    - bad records counted and skipped; paging;
    - a malformed key in the middle of a page;
    - `--resync` catching an out-of-order row.
  - `test_database_rules.py` (emulator, 22 tests):
    - no anonymous read or write;
    - no write without the device claim; own path only;
    - no delete, no reading readings;
    - own device node only; no meta/calib writes; `latest` needs ts;
    - 7 malformed-record cases; admin reads all.
  - `test_ingest_emulator.py`: a device writes through the rules → `FirebaseSource` → SQLite with
    correct units; 30-minute back-fill with no duplicates and order preserved; paging; empty database.
  - `test_set_device_claim.py`: claim added and existing claims kept; invalid ids refused.
  - Checked once by hand: with public test-mode rules, 20 of 22 rules tests fail, so the tests do
    detect an open database.
- **Known limitations:**
  - Only a few minutes of real data so far. Continuous upload needs a 2.4 GHz network that stays on.
  - Fixed in S-47: the continuous worker shared one SQLite connection with APScheduler's job threads,
    so every poll after the first failed (`sqlite3.ProgrammingError`). Each scheduled job now opens
    its own connection (`with_store`, `scheduled_jobs`); a test runs every job from another thread.
  - A network drop makes one poll fail with a logged traceback; the next poll recovers by itself.
  - Firmware (F01) does not exist, so the "firmware → Firebase" hop is simulated by the tests writing
    as a device.
  - A row older than the watermark is picked up only by `--resync`.
  - An overwritten Firebase record is not re-ingested (first write wins).
  - The pipeline is a placeholder.
  - `/devices/{id}/meta` (area_id) is not ingested yet; the structured-result builder (F04/F05) will
    need it.
- **Viva notes:**
  - The device can only append its own readings. It can't read, delete, or touch another device,
    and the tests prove each rule on a local copy of Firebase.
  - Raw readings are kept separately from cleaned ones, so we can recalibrate later without re-downloading.
  - Duplicates are impossible because (device, timestamp) is the table's primary key.
  - After a Wi-Fi outage the backlog arrives oldest first. The worker tells the pipeline to
    recompute from the earliest new reading, so nothing computed during the gap stays wrong.
  - Firebase field names (fixed by the firmware) are translated to unit-named columns in one place only.

### 5.3 Calibration service (F04)

- **Purpose and status:** turns raw sensor millivolts into calibrated values, stores every calibration
  with its reference data, and measures how good each calibration is.
  - Status: PROTOTYPE. The maths, storage and command-line tool are built and tested with synthetic
    numbers. No real calibration has been done yet (HT-11..HT-15, which need the F01 firmware to upload
    raw mV).
  - Wired into the pipeline in S-06 (F05): every reading is calibrated with the calibration in force
    at its time before QC.
- **Inputs:**
  - a `RawReading` (raw mV, temperature, quality_flag);
  - the device's calibration history (`calibration_history` table);
  - for fitting: reference points measured by the team.
- **Outputs:** a `CalibratedReading`:
  - pH, TDS in ppm, estimated NTU (only if a curve exists) and whether it is within the valid range;
  - flags saying what was applied: `ph_calibrated`, `ph_temp_compensated`, `tds_corrected`,
    `tds_temp_compensated`;
  - plain-language notes (e.g. "TDS is indicative only").
- **Key files:** `backend/calibration/{ph,tds,turbidity,metrics,history,apply}.py`, `scripts/calibrate.py`.
- **Formulas and constants:**
  - **pH (§5.1):** pH = slope x V + offset (V in volts). 2 buffers give one line; 3 buffers give two
    lines meeting at the middle buffer. The initial value is the blueprint equation pH = -5.70 x V +
    12.73, assumed to hold at 25 C.
  - **pH temperature compensation (P-5, Nernst):** pH_T = 7 + (pH_cal - 7) x (T_cal + 273.15) / (T + 273.15).
    It assumes the isopotential point is pH 7 and is applied once, here. F06 will not add a second pH (D-027).
  - **TDS (§3.3):** v = mV/1000; comp = 1 + 0.02 (T - 25); vc = v/comp; ppm = (133.42 vc^3 - 255.86 vc^2
    + 857.39 vc) x 0.5. Then corrected = k x ppm + offset (§5.1), with k = 1 and offset = 0 until fitted.
    The 0.5 factor is the single EC<->TDS factor from `config/chemistry.yaml` (P-11, D-041).
  - **Turbidity (§5.1):** NTU = a x V + b, with f(V) = V (D-028). Valid range = span of the reference
    samples. Values outside it are kept and marked `turb_ntu_in_range = False`, never clipped. No curve
    means no NTU value ("relative turbidity").
  - **Metrics (§5.1):** MAE; RMSE; R^2 = 1 - SS_res/SS_tot (undefined if all references are equal);
    repeatability = sample SD (n-1); drift = least-squares slope per day.
  - **Temperature used for compensation** only if the firmware did not flag a sensor error (bit 8) and the
    value is within the DS18B20 range -55..125 C. Otherwise both pH and TDS are left uncompensated, with
    a note (D-030).
  - **Which calibration applies to a reading at time t (D-029):** the latest one made at or before t;
    else the device's first one (so early raw data benefits from a real fit); else the initial values.
- **Config / storage:** coefficients and reference values are stored as JSON in `calibration_history`
  (§4.2), together with the operator. Nothing is overwritten. The Firebase `/devices/{id}/calib` mirror is
  not written yet (only needed for the optional remote-calibration command, §3.1).
- **Tests (57):**
  - `test_calibration_ph.py`: initial equation; 2- and 3-point fits with hand-worked numbers; point
    order; 5 invalid point sets; compensation known values; no effect at T_cal or at pH 7.
  - `test_calibration_tds.py`: polynomial at 25 C (367.475 ppm) and 30 C; no-temperature case; fit
    recovers k = 1.25, offset = -10; 3 invalid sets.
  - `test_calibration_turbidity.py`: fit and valid range; inside and outside the range; 3 invalid sets.
  - `test_calibration_metrics.py`: MAE, RMSE, R^2 (7/13), undefined R^2, repeatability, drift; 4
    invalid inputs.
  - `test_calibration_history.py`: initial values without history; exact JSON round trip; the
    "in force at time t" rule; the first-calibration rule for older readings; devices and parameters
    independent; all three types stored; the initial equation cannot be saved; no duplicate rows.
  - `test_calibration_apply.py`: honest labels when uncalibrated; calibrated values equal each formula;
    turbidity outside range marked; bad temperature (flag 8, -127 C) not used; raw values pass through.
  - `test_calibrate_script.py`: fit without and with `--save`; TDS and turbidity fits; window-stats;
    validate; bad point formats are usage errors.
  - Also checked by hand from the command line on a throwaway database (S-05).
- **Known limitations:**
  - No real calibration yet.
  - The initial pH equation was presumably fitted with the old firmware's ADC conversion, not
    `analogReadMilliVolts()`, so it may be slightly off until HT-11.
  - The pH isopotential point is assumed to be 7.
  - The turbidity curve is linear in volts. Real modules are often non-linear, so the valid range matters.
  - Saving a calibration does not reprocess automatically. Run
    `python -m backend.pipeline --device <id> --from 0` afterwards (printed in the how-to-run steps).
- **Viva notes:**
  - The board sends raw millivolts, so calibration can be redone at any time in software without
    reflashing.
  - pH uses straight lines through buffer readings, and a Nernst correction for water temperature,
    like a lab meter's ATC.
  - TDS starts from the standard module polynomial and is corrected against known salt solutions.
    Until then it is labelled indicative.
  - Turbidity only becomes "estimated NTU" after fitting against references, and only inside the range
    those references cover.
  - Every calibration is kept with who did it and on what reference values, and the quality numbers
    (MAE, RMSE, R^2, repeatability, drift) go straight into the report.

### 5.4 Quality-control pipeline (F05)

- **Purpose and status:** checks every calibrated reading for physically impossible values, spikes,
  stuck sensors and implausible jumps. It marks problems per sensor with quality_flag bits, keeps every
  value, and writes the result to `readings_clean`. IMPLEMENTED; several thresholds are provisional
  starting values to tune on real data (D-038).
- **Inputs:** `readings_raw` rows (F02), calibrated with F04; `config/thresholds.yaml`.
- **Outputs:**
  - `readings_clean` rows: ph, tds_ppm, temp_c, turb_rel, turb_ntu_est, quality_flag (plus the F06
    chemistry columns, computed after QC).
  - On demand: gap list, gap-filled and spike-replaced series for ML or charts (marked, never stored;
    P-10), and the daily flagged fraction per sensor.
- **Key files:** `backend/pipeline.py`, `backend/qc/{thresholds,checks,run,flags,series,health}.py`,
  `config/thresholds.yaml`.
- **Checks (§5.2) and where their numbers come from:**

  | Check | Rule | Values (source) |
  |---|---|---|
  | Physical range | value outside [min, max] sets the range bit; value kept | pH 0-14, TDS 0-5000 ppm, temp 0-50 C (§5.2); turb_rel 0-100 % (§1.3) |
  | Hampel spike | \|x - median\| > max(3 x 1.4826 x MAD, min_deviation) in a centred window | window 7, 3 x MAD (§5.2); min_deviation pH 0.1, TDS 10, turb 2 %, temp 0.5 C (provisional) |
  | Flatline | SD of the last N samples < max_sd (pH, TDS, turbidity; not temperature) | N = 10; max_sd pH 0.001, TDS 0.01, turb 0.001 (provisional) |
  | Rate of change | \|change\| per minute > limit; flags the later sample | pH 0.5, TDS 100 ppm, turb 20 %, temp 1 C per minute (provisional) |
  | Gaps | step > 1.5 x expected interval; interpolate only gaps up to 5 min, on demand | interval 60 s (until F01), 1.5 (provisional), 300 s (§5.2) |
  | Cross-check (P-9) | temperature outside a plausible water range | 5-40 C (provisional). EC vs TDS and temp vs ambient: not applicable (EC is derived from TDS; no ambient sensor) |
  | TDS status | no TDS reference fit yet | always set until HT-12 (§3.3, project rules §8) |
  | NTU status | NTU outside the curve's valid range | from F04 (D-028) |
  | Health score | fraction of samples per IST day with a fault bit, per sensor | §5.2; calibration-status bits excluded |

- **Recompute rule (D-040):** for `process(device, from_ts)` the pipeline loads `max(window, N) +
  window//2` earlier rows as context, recomputes everything from there, and writes only rows from
  `window//2` rows before from_ts onward. Older rows are never touched. `--from 0` recomputes all
  (after a new calibration).
- **Helpers for later features (§5.2 "excluded from ML, cannot alone trigger an alert"):**
  `parameter_flagged(flag, sensor)`, `usable_for_ml(flag, sensors)`, `fault_flagged(flag, sensor)`.
- **Tests (42):**
  - `test_qc_checks.py`: blueprint values in the config; range boundaries; Hampel catches a single
    spike, ignores noise and lasting steps, handles constant series and the newest sample; flatline
    from the Nth sample, not on noise or short series; rate uses real elapsed time; invalid Hampel
    windows rejected.
  - `test_qc_run.py`: clean series gives 0; firmware bits kept; TDS-uncorrected on every row; NTU
    extrapolation; 5 range/plausibility cases; a TDS spike flags TDS only; flatlined TDS (the G5
    example); time order enforced; mask helpers.
  - `test_qc_series.py`: short vs long gaps; only short gaps filled, with filled points marked and
    measured values unchanged; spike replaced by the median and marked.
  - `test_qc_health.py`: IST day boundary; per-sensor fractions; calibration-status bits ignored.
  - `test_pipeline.py`: raw becomes calibrated clean rows; a spike is flagged but kept; back-fill
    rewrites only rows whose context changed; recalibration reprocesses old rows; nothing new writes
    nothing; the ingestion worker feeds the pipeline.
  - Also run by hand from the command line on a throwaway database with a synthetic TDS spike.
- **Known limitations:**
  - Provisional thresholds (marked in the YAML) must be tuned once real logs exist.
  - If the F01 firmware sent `turb_pct` as a whole number, clear water would read a constant value
    and set TURBIDITY_FLATLINE all the time. F01 must send a decimal (seen in the S-06 command-line
    run with synthetic constant turbidity).
  - Flatline flags from the Nth identical sample, not the first ones of the run.
  - The two §5.2 cross-checks that need an independent EC sensor or ambient temperature are not
    possible with the frozen hardware (P-9).
- **Viva notes:**
  - We never delete or change a reading. We attach flags that say which sensor looks wrong and why.
  - Hampel compares each value with the median of its neighbours, so a single wild value is caught
    but a real lasting change in the water is not.
  - Flags are per sensor, so a TDS problem cannot silence a genuine pH alert.
  - Gaps are only filled for short gaps, only for ML or charts, and the filled points are marked;
    the stored data contains only real measurements.
  - Thresholds live in one YAML file with their source, so tuning needs no code change.

### 5.5 Derived chemistry (F06)

- **Purpose and status:** calculates the quantities the blueprint allows from TDS and temperature.
  Each carries the formula it came from and what it cannot tell you. PROTOTYPE: built and tested; the
  DO-saturation reference values in the test must be checked against the printed table (HT-17).
- **Inputs:** a quality-checked reading (tds_ppm, temp_c, quality_flag) and k from
  `config/chemistry.yaml`.
- **Outputs:**
  - `readings_clean.ec_us_cm`, `salinity_ppt`, `do_sat_mg_l`, written by the pipeline after QC;
  - `derived_values()`: the structured-result entries (name, value, unit, basis, limitation) for F07/F16.
- **Key files:** `backend/chemistry/derived.py`, `backend/chemistry/settings.py`, `config/chemistry.yaml`.
- **Formulas and constants (§5.3):**

  | Quantity | Formula | Limitation shown with it |
  |---|---|---|
  | EC (uS/cm) | TDS / k, k = 0.5 (one factor shared with the §3.3 TDS polynomial, P-11) | derived, not measured; k depends on the ion mix (natural waters often 0.55-0.75); inherits TDS uncertainty |
  | Salinity (ppt) | TDS / 1000 | rough estimate, not a practical-salinity value |
  | DO saturation (mg/L) | Benson-Krause freshwater, 1 atm: ln DO = -139.34411 + 1.575701e5/T - 6.642308e7/T^2 + 1.243800e10/T^3 - 8.621949e11/T^4, T in K | theoretical maximum, NOT measured DO; altitude and dissolved salts lower it slightly |

  - When uncorrected TDS is flagged, the EC and salinity text adds "indicative only".
  - Temperature-compensated pH is not derived here; it is done once, in calibration (P-5).
- **When a value is left out (D-043):**
  - no EC or salinity when TDS is out of range (bit 2);
  - no DO saturation when the temperature sensor failed or is out of range (bits 8 / 64).

  Missing values are omitted, never filled.
- **Variant used (the blueprint asks us to document it):** the §5.3 form, as in APHA Standard Methods
  4500-O, freshwater at 1 atm, with no salinity or pressure correction. It gives 7.691 mg/L at 29 C,
  matching the blueprint's "about 7.69". The screenshot's 7.65 used another variant or pressure.
- **Tests (25):** `test_chemistry.py`:
  - the single factor (k = 0.5) is also used by the TDS polynomial; an invalid k is rejected;
  - EC 920 ppm → 1840 uS/cm; salinity 0.92 ppt;
  - DO saturation at 9 temperatures (0-40 C) within 0.002 mg/L of the APHA table; 7.69 at 29 C;
    falls as water warms;
  - inputs: no DO from a failed or out-of-range temperature; no EC from out-of-range TDS; uncorrected
    TDS still gives values;
  - text: basis and limitation on every value; "NOT a measurement" on DO; the uncorrected warning
    carried through; missing values omitted; no second pH.

  `test_pipeline.py` checks that the chemistry columns are written.
- **Known limitations:**
  - The DO reference values are recalled and await HT-17.
  - No pressure correction (Patiala is about 250 m above sea level, a few percent lower).
  - EC is only as good as TDS, which is uncorrected until HT-12.
  - The project report's 0.65 wording must change to 0.5 (P-11).
- **Viva notes:**
  - We measure only pH, TDS, turbidity and temperature. Everything here is calculated from TDS and
    temperature, and labelled so.
  - DO saturation is the most oxygen water at that temperature could hold. It says nothing about the
    oxygen actually in the water.
  - One EC/TDS factor is used everywhere, so the EC we report is consistent with how TDS was calculated.
  - A value is skipped, not guessed, when its input sensor is faulty.

### 5.6 IS 10500 compliance engine (F07)

- **Purpose and status:** the only code that decides whether water meets IS 10500:2012. It judges pH,
  TDS and turbidity against versioned limits and gives an overall verdict. Every result carries the
  list of parameters that require laboratory testing.
  - PROTOTYPE: built and tested, including the §6.1 worked example. The blueprint requires the
    limits and the list were checked against the standard text and accepted by the team (D-129).
- **Inputs:** a quality-checked reading (ph, tds_ppm, turb_ntu_est, quality_flag) and
  `config/limits_is10500.json`.
- **Outputs:**
  - `ComplianceOutcome`: 3 `ComplianceRow`s, the verdict, the not-assessed list, the limits version
    (exactly the F03 structured-result fields);
  - rows in the §4.2 `compliance` table, written by the pipeline for every reading;
  - `VERDICT_TEXT`: one fixed English sentence per verdict for every output channel.
- **Key files:** `backend/compliance/engine.py`, `backend/compliance/limits.py`,
  `config/limits_is10500.json`.
- **Rules:**

  | Parameter | Acceptable | Permissible (no alternative source) | Source |
  |---|---|---|---|
  | pH | 6.5-8.5 | no relaxation | §6.1, IS 10500 Table 1 |
  | TDS (mg/L) | <= 500 | <= 2000 | §6.1, Table 1 |
  | Turbidity (NTU) | <= 1 | <= 5 | §6.1, Table 1 (only once calibrated to NTU) |

  - Inside the acceptable limit → ACCEPTABLE; else inside the permissible limit → PERMISSIBLE_ONLY;
    else EXCEEDED.
  - Limits are inclusive, and values are not rounded first (D-047).
  - Overall verdict = worst status; NOT_ASSESSABLE if nothing could be judged (P-1).
  - CANNOT_ASSESS (P-13) when there is no value (turbidity on the relative scale, or no valid reading)
    or the value is physically invalid (range bit, ADC saturated, NTU outside the calibrated range).
  - Suspect but valid values (spike, jump, flatline, TDS uncorrected) are judged, and the row note
    names the flags.
  - Not-assessed list (P-12): the 44 IS 10500:2012 parameters we do not measure, grouped by the
    standard's tables (organoleptic, general, toxic, radioactive, pesticides, microbiological,
    including E. coli and coliforms). "Organic carbon" is dropped; it is not an IS 10500 parameter.
- **Verdict sentences (D-048):** none of them uses the word "safe" (tested), and each one points to
  laboratory testing. Example: EXCEEDED → "Does not meet IS 10500:2012: at least one parameter is beyond
  its permissible limit; laboratory confirmation required." PERMISSIBLE_ONLY (S-41, D-145) no longer asks
  to confirm the result; it says other parameters, including bacteria, still need laboratory testing.
- **Tests (28):** `test_compliance.py`:
  - the limits file matches §6.1; the not-assessed list includes the key items, excludes organic
    carbon, has no duplicates and no measured parameters;
  - 13 boundary cases (pH 6.5 / 8.5 / 6.49 / 8.51, TDS 500 / 500.1 / 2000 / 2000.1, turbidity 1 / 1.01 /
    5 / 5.01);
  - the §6.1 worked example (EXCEEDED), plus its "if turbidity were calibrated" variant; acceptable
    water with relative turbidity;
  - P-13 cases: pH 15 → cannot assess; ADC saturation → NOT_ASSESSABLE; extrapolated NTU; a TDS spike
    and uncorrected TDS judged with a note; a TDS problem never changes the pH row;
  - the outcome builds a valid F03 structured result; one verdict sentence per verdict, none "safe";
  - the pipeline writes 3 rows per reading;
  - the published example JSON equals the engine's output.
- **Known limitations:**
  - Limits were checked against IS 10500:2012 Table 1, and the list's names against its text (D-129).
  - `limits_version` is in the structured result but not stored per row in the `compliance` table
    (§4.2 has no column for it).
  - Turbidity cannot be judged until a turbidity curve exists (HT-13).
- **Viva notes:**
  - The verdict comes from simple, tested comparisons with the IS 10500 limits. No ML or AI is involved.
  - The worst parameter decides the verdict, so a good TDS can never hide a bad pH.
  - A broken reading is "cannot assess", not "exceeded"; a suspicious one is judged but labelled.
  - The list of what we did NOT test, including bacteria, is attached to every result, so a good
    verdict is never mistaken for "safe to drink".
  - The limits live in a versioned JSON file, so they can be corrected without changing code.

### 5.7 Water Quality Index (F08)

- **Purpose and status:** a single 0-100+ score for the dashboard badge and the report. It is
  secondary to the IS 10500 verdict and always labelled "reduced-parameter WQI". IMPLEMENTED.
- **Inputs:** pH, TDS (ppm), turbidity (estimated NTU or none) and the quality flag of a reading; the
  acceptable limits from `config/limits_is10500.json`.
- **Outputs:**
  - `WQIResult` (F03 schema): label, computable, value, class, parameters used, reason;
  - a row in the §4.2 `wqi` table for every reading (NULL when not computable);
  - `rolling_24h_average()` for the badge;
  - `WQI_NOTE`, the wording rule every output must use.
- **Key files:** `backend/wqi/index.py`.
- **Formulas (§6.2 with P-14, D-051):**
  - Qi = 100 x |Vi - Videal| / (Si - Videal), with Videal = 7 for pH and 0 otherwise.
  - Si = acceptable limit: pH 8.5, TDS 500, turbidity 1.
  - K = 1 / sum(1/Si); Wi = K / Si; WQI = sum(Qi Wi) / sum(Wi).
  - Classes: <=25 Excellent, <=50 Good, <=75 Poor, <=100 Very poor, >100 Unfit for drinking.
  - Only present and completely unflagged parameters are used (P-15 strict, so uncorrected TDS is
    excluded). With fewer than 2 usable parameters the result is "not computable", with a reason that
    names each excluded parameter.
  - Rolling average: the mean of the computable WQIs in the last 24 h.
- **The honest caveat (P-14):** the weights 1/Si make the parameter with the smallest limit dominate.
  The blueprint's own example water (pH 6.40, TDS 920), which the IS 10500 engine rates EXCEEDED,
  scores 42.4 "Good". Once turbidity is calibrated, turbidity dominates (the same water at 6.5 NTU
  scores about 585, "Unfit").
  - Rule for every output (F09/F10/F16): show the IS 10500 verdict first, never show the WQI alone,
    and always add `WQI_NOTE`.
  - The optional CCME WQI comparison (§6.2) is not built (If time).
- **Tests (25):** `test_wqi.py`:
  - sub-index: absolute deviation, symmetric around pH 7;
  - 9 class boundaries;
  - hand-computed WQIs: 42.407 (pH 6.40 + TDS 920) and 48.949 (three parameters);
  - acidic water scores worse than neutral; never negative across pH 0-14; the label is fixed;
  - uncorrected TDS gives "not computable" with a reason; a flagged pH is excluded;
  - fits the structured-result schema; the WQI_NOTE wording;
  - the 24 h rolling average ignores old and NULL rows;
  - in the pipeline: not computable before TDS calibration, computed after it.
- **Known limitations:**
  - Not computable until HT-12 (TDS calibration); turbidity is excluded until HT-13.
  - With pH + TDS only, pH carries about 98 % of the weight.
  - This is an index of three parameters, not of drinking-water safety.
- **Viva notes:**
  - The WQI squeezes the readings into one number for a quick look. The IS 10500 verdict, not the
    WQI, says whether the limits are met.
  - We fixed the blueprint formula so acidic water no longer looks better (|Vi - Videal|).
  - Each weight is 1 / limit, so a parameter with a strict limit dominates. That is why the WQI can
    look "Good" while the verdict is EXCEEDED, and why the verdict is always shown first.
  - Flagged or uncalibrated parameters are left out, and with fewer than two left we say "not
    computable" instead of showing a misleading number.

### 5.8 Unified firmware (F01)

- **Purpose and status:** one ESP32 program that senses, buffers every reading to the SD card, and
  uploads to Firebase without blocking. It survives Wi-Fi loss, SD removal and power cuts.
  - PROTOTYPE: builds cleanly (RAM 15 %, flash 78 %). The pure logic passes 21 host unit tests in CI,
    and 16 Python checks tie its constants to the backend.
  - It has not run on the board yet: flashing (HT-20) and the §3.4 acceptance tests (HT-21) are HUMAN
    TASKS.
- **Inputs:** the four sensors on the frozen pins (pH GPIO33, TDS GPIO35, turbidity GPIO32, DS18B20 GPIO13,
  SD CS GPIO5); Wi-Fi; NTP; the device's own Firebase account (`config.h`).
- **Outputs:**
  - one row every 60 s to `/jd/data.csv` on the SD card;
  - the same reading to Firebase `/readings/{device_id}/{10-digit ts}` with exactly the 8 §4.1 fields,
    plus `/devices/{device_id}/latest` (fields + ts). These are the shapes the F02 rules accept.
- **Key files:** `firmware/src/main.cpp`, `firmware/lib/jd_core/jd_core.{h,cpp}`,
  `firmware/include/jd_settings.h`, `firmware/include/config.example.h`, `firmware/platformio.ini`.
- **How it works (millis() scheduler, D-058).** `loop()` never waits. It calls service steps that only
  act when their timer is due:
  - **Wi-Fi:** reconnect with back-off 5, 10, 20 ... 300 s.
  - **Firebase:** `app.loop()` keeps the sign-in token fresh.
  - **Time:** the first NTP sync of each boot is stored as an "anchor" (P-17).
  - **Sampling (every 60 s):** start the DS18B20 conversion, read everything 800 ms later. Each analog
    channel is the mean of 20 samples (mid-sem firmware). Raw ADC counts are checked for rails.
  - **SD:** re-mount every 30 s after a failure. Rows are kept in RAM (up to 240) meanwhile, then
    copied to the card.
  - **Upload (every 10 s):** up to 20 rows, oldest first, following a sync pointer file
    `/jd/sync.ptr` (byte offset).
  - **Watchdog:** a 120 s task watchdog reboots the board if the loop hangs.
- **Formulas (identical to the backend; tests compare the constants):**
  - pH = -5.70 x V + 12.73 (§5.1 initial equation).
  - TDS: the §3.3 polynomial with temperature compensation (25 C if the temperature is invalid), the
    shared factor 0.5 (P-11), and the NVS `tds_corr` (default 1.0).
  - Relative turbidity % = 100 x (V_clear - V) / V_clear (P-18). V_clear is a PLACEHOLDER of 2500 mV
    until HT-19.
  - The backend ignores the firmware's converted pH and TDS and recomputes them from raw mV (D-030).
- **quality_flag bits set by the firmware (§3.2):**
  - 1/2/4: pH outside 0-14, TDS outside 0-5000, relative turbidity outside 0-100;
  - 8: DS18B20 missing or out of range (-127 C);
  - 16: any of the 20 raw ADC counts at 0 or 4095;
  - 32: a row kept in RAM because of an SD error, or the first row after a re-mount.
- **Time without a battery clock (P-17, D-056):**
  - Every row carries `boot_id` (an NVS counter) and `uptime_ms`. Rows taken before NTP have
    timestamp 0.
  - At upload a row is back-filled: anchor_epoch + (row_uptime - anchor_uptime). This works across
    one millis() wrap, and anchors for the last 8 boots are kept in NVS.
  - Rows from a boot that never reached NTP are skipped, stay on SD as "untimed", and are counted.
- **Tests:**
  - `firmware/test/test_core/test_main.cpp` (21 Unity tests; CI: 21/21): TDS known values (367.475 ppm
    at 1 V, 25 C; 334.12 at 30 C; 25 C fallback; NVS factor); pH initial equation; turbidity % (not
    clipped); temperature validity; range and ADC flags; mean; 10-digit keys; the exact Firebase JSON
    and latest JSON; the CSV header, line and round trip; header and garbage rejected; back-fill and
    millis() wrap; the upload decision (upload / back-fill / wait / skip untimed); clock validity;
    back-off.
  - `tests/test_firmware_constants.py` (16, run everywhere): the factor 0.5, TDS polynomial,
    compensation, pH equation, ranges, all six flag bits and the 60 s interval equal the backend, and
    the 5 frozen pins.
  - The ESP32 build runs in CI. Hardware behaviour is HT-20 / HT-21.
- **Known limitations:**
  - TLS certificates are not verified yet (`setInsecure`, as in the library examples), to be fixed in
    F24 (D-060).
  - Uploads use blocking (await) calls, bounded to 20 rows per pass, so sampling may slip by a few
    seconds during an upload; timestamps are taken at the moment of sampling.
  - Rows uploaded from RAM during an SD outage are uploaded again once copied to the card (same key,
    same values; the backend deduplicates).
  - A permanently refused upload (e.g. missing device claim) retries forever; the serial log shows
    the error.
  - V_clear and the turbidity direction must be measured (HT-19).
  - The optional OTA and remote-calibration command are not built.
- **Viva notes:**
  - Every reading goes to the SD card first, and the upload follows a pointer in the file, so a Wi-Fi
    outage loses nothing and nothing is sent twice in normal operation.
  - The loop never waits; each job runs when its own timer is due, which is why sensing continues
    while Wi-Fi is down.
  - The board has no battery clock, so each row records the boot number and uptime, and real time
    is filled in once NTP answers.
  - All arithmetic and formats live in a small library that we test on a PC, and a test checks that
    firmware and backend use the same constants.
  - The board sends raw millivolts, so all calibration can be redone in the backend without
    reflashing.

### 5.9 Dashboard (F09) and the structured-result builder

- **Purpose and status:** a web dashboard (Streamlit + Plotly, §2.1 / §10.1) over the processed store,
  redesigned for the formal evaluation in S-31 (D-132 to D-137). IMPLEMENTED for the Must pages (Live,
  Trends, Compliance), shown on real data on 2026-10-31. Twelve pages in three sidebar groups, in
  English, Hindi and Punjabi. No calculation changed in the redesign: the pages only draw.
- **Inputs:** the SQLite store (live: `DATABASE_URL`; demo: `data/synthetic/demo.sqlite`), plus
  `config/areas.json`, `config/limits_is10500.json` and `config/thresholds.yaml`.
- **Outputs:** pages in the browser; CSV and PDF downloads; maintenance-log entries (Admin).
- **Key files:** `backend/results.py`, `dashboard/app.py` (navigation, data choice), `dashboard/views.py`
  (pages), `dashboard/data.py` (tested data functions), `dashboard/ui.py` (design tokens, style sheet,
  HTML pieces), `dashboard/charts.py` (all charts), `dashboard/i18n.py` (texts in three languages),
  `dashboard/assets/logo.svg`, `.streamlit/config.toml` (theme), `scripts/make_demo_data.py`,
  `config/areas.json`.
- **The structured-result builder** (`backend/results.py`, D-068) is the one function every output
  channel uses.
  - It reads the newest reading at or before a time: `readings_clean` plus raw millivolts.
  - It re-runs the F07 engine and the F08 function on that reading (same inputs, so the same result
    as the stored rows; the engine also gives the notes), and attaches the stored F06 values with
    their texts.
  - It adds the 24 h WQI average and the window statistics. The F03 model then re-checks consistency.
  - With no data it raises `NoDataError`, never a default verdict.
- **Pages (§10.1):**
  - **Overview:** a hero with four status tiles; the verdict; the lab list; four sensor cards (value,
    unit, status, change against 1 h ago, 24 h sparkline, reference range); the WQI gauge with what
    makes up the score and its note; a trend chart with range and parameter filters; recent activity;
    links to the other pages.
  - **Live Monitoring:** status tiles; verdict FIRST; gauges and quality flags; the WQI with its note;
    charts of the last hour; today's sensor health; derived values with limitations; the disclaimer.
    On real data it refreshes itself as often as the worker polls Firebase (30 s). It uses a Streamlit
    fragment with its own connection, because the timed rerun outlives the page's connection.
  - **Historical Trends:** 1 hour / 24 hours / 7 days / 30 days. IS 10500 limit lines (pH 6.5 / 8.5,
    TDS 500 / 2000, turbidity 1 / 5 only when in NTU); QC-flagged points in red (fault bits only, not
    "TDS uncorrected"); the WQI with its note; shaded events (F11); the latest forecast with its band
    and the forecasts made 1 h before against the actual line (F14), with each model's version and
    training data in a caption.
  - **IS 10500 Compliance:** verdict, a table of value, status, limits and note, the limits version, and
    the full "Requires laboratory testing" list grouped by IS 10500 table.
  - **Analytics:** verdict, then the F13 class with its note; a statistics table without QC-flagged
    readings, downloadable as CSV; this period against the one before; a correlation heatmap (only from
    30 readings up); readings per class; F11/F12 events with "Explain this event" (F18).
  - **Forecasting:** stored model outputs only (D-135): the value and range at a 1 to 6 h horizon,
    history against the prediction made that far ahead, and each model's version and training data.
    With no forecast rows the page says so and draws no chart.
  - **AI Assistant:** the F17 chat with suggested questions and a language choice. A question is sent only
    on a click or Enter, never on page view.
  - **Document Intelligence:** F19 search, showing the documents' own words with citations, and a card
    for each document. No AI model and no cost.
  - **Reports:** language and period; a preview built from the same `report_content` as the PDF; the
    F22 PDF with the template summary, so a click costs nothing; a PDF made for other settings is not
    offered; raw and clean CSV (names start with `SYNTHETIC_` for demo data); firmware vs calibrated.
  - **Alerts:** test and quiet mode, delivery counts, history, subscriber counts (never chat IDs).
  - **Calibration:** the coefficients in force and the history (with operator).
  - **Admin & Devices:** status tiles, coefficients, versions and settings, recent activity, and the F20
    section: today's sensor cases with their checklist, "Save to the maintenance log", the log, and a
    form to mark an entry done. No LLM call per page view.
- **Status tiles (D-134):** worked out from timestamps. The node is "Online" when its newest reading is
  no older than `alerts.data_gap_s` (the limit the alert engine uses), "Firebase sync" likewise from the
  newest `ingested_at`. A demo database always says "Demo dataset", never "Online".
- **Charts:** one axis; teal measured, blue forecast, grey earlier period, red only for QC flags; forecast
  blue and measured teal were checked with a colour-blindness palette validator. Long ranges are thinned
  to the lowest and highest real reading of each slice (`thin_series`), so nothing is averaged and spikes
  stay. A long pause breaks the line (`break_gaps`) instead of joining the two sides.
- **Languages (D-133):** `dashboard/i18n.py`. Sentences the system already has come from the alert and
  report tables. Verdict words and engine text stay in English, as in the alerts and PDFs.
- **Honesty (project rules §8):** demo data always shows a red "SYNTHETIC DEMO DATA" banner. Times are
  shown in IST. Turbidity is labelled "relative" unless calibrated. The badge names the verdict and
  never says "safe".
- **Synthetic demo (D-069):** 3 days of minute rows with scripted events (acid discharge →
  EXCEEDED; runoff turbidity; one pH spike; salt step → PERMISSIBLE_ONLY). It includes synthetic
  pH and TDS calibrations (operator "SYNTHETIC DEMO ...") so the WQI shows, and is processed by the real
  pipeline. Result: 1,619 ACCEPTABLE / 181 EXCEEDED / 2,520 PERMISSIBLE_ONLY rows; WQI on 4,315 of 4,320.
- **Presentation demo (D-136):** `python -m scripts.make_demo_data --days 30 --with-forecasts`, about 1.5
  minutes. A daily cycle and recurring scripted events. The real LSTM trains on all but the last day, then
  forecasts hourly through that day, so "forecast vs actual" shows readings the model never saw. Models go
  to `data/synthetic/models/`. It demonstrates the pipeline; it is not a claim of accuracy.
- **Demo alerts (S-41, D-146):** a demo longer than 3 days replays the real alert engine over its last
  7 days, every 10 minutes, on an in-memory copy that receives the readings in time order. Three
  SYNTHETIC subscribers (one per language) and a SYNTHETIC test group; a recording channel counts the
  messages and sends nothing. The 30-day demo: 15 alerts, 45 messages recorded, none sent.
- **Hindi and Punjabi pages (S-41, D-144):** verdict and status words, severities, event types, the
  lab-test list, quality flags, engine notes, dates and chart axes are translated through
  `backend/terms.py`. Left in Latin script on purpose: product, device and model names, units, pH/TDS,
  "IS 10500" and the language picker's "English".
- **Tests (S-31 added `test_dashboard_ui.py`):** status from timestamps and never "Online" on a demo;
  thinning keeps only real rows and the extremes; gaps break the line; contributions add up to
  `compute_wqi`; statistics leave out flagged readings; correlation needs enough data; activity comes from
  real records; sparklines; translation parity (keys, placeholders, no new digits, scripts); no internal
  references on any page; verdict before WQI on Overview; empty store invents nothing; Hindi and Punjabi
  pages; stale PDF not offered; forecasts shown only from stored rows; held-out demo training; the
  entry point with navigation.
- **Tests (earlier, 29):**
  - `test_results_builder.py` (10): a valid labelled result; the verdict equals the stored one;
    numbers from the store; derived texts; the WQI reason before TDS calibration and its value after;
    window stats; a result at an earlier time; `NoDataError`; NOT_ASSESSABLE (never a default
    ACCEPTABLE); the areas file.
  - `test_dashboard.py` (19): demo size, labels and events; IST series; limit lines; CSV export;
    daily health.
  - Headless page rendering (Streamlit AppTest): verdict before WQI with the note; the synthetic
    banner on Live, Trends and Compliance; the lab list incl. E. coli; at least 4 trend charts; all
    other pages render; an empty database gives a clear message.
  - Checked once by hand: the server starts (health "ok", HTTP 200), and the three Must pages render
    the live real-data database without errors and without the synthetic banner.
- **Known limitations:**
  - The ingestion worker must run separately.
  - "Firebase sync" shows when the backend last stored a record, not a direct check of Firebase.
  - Engine text is translated through `backend/terms.py` (S-41); a sentence without a pattern stays
    English rather than being guessed. Hindi and Punjabi labels were native-speaker reviewed (HT-23).
  - The first document search or assistant question after a start takes about 20 s (model load).
  - Guided calibration is through the CLI, not yet on the page.
- **Viva notes:**
  - The dashboard computes nothing. It shows the structured result, so every number traces back to the
    tested stages.
  - A status is never asserted: it is worked out from the time of the newest stored record, and the demo
    says "Demo dataset" because no device is behind it.
  - The website leaves the forecast baseline comparison to `docs/evaluation.md` (D-135), and keeps
    everything that protects a reader: verdict first, WQI note, lab list, synthetic banner.
  - The verdict comes first and the WQI always carries its warning, because the two can disagree (P-14).
  - Synthetic demo data is impossible to mistake for real data: banner, file label and operator name.
  - The same result builder will feed Telegram, the AI explanations and the PDF reports, so all outputs
    say the same thing.

### 5.10 GenAI layer: LLM client and G1 plain-language reports (F16)

- **Purpose and status:** turns the structured result into a short report a resident can read, in
  English, Hindi or Punjabi (§8.2). The LLM only words what deterministic code decided; a validator
  rejects any answer that changes a number or the verdict. PROTOTYPE: all code and tests are done with
  simulated LLM answers; no real API call has been made yet (needs the team's key, HT-24).
- **Inputs:** a `StructuredResult` (from `backend/results.py`), the language (`en`, `hi`, `pa`),
  `config/llm.yaml`, and `LLM_PROVIDER` plus the API key from `.env`.
- **Outputs:** a `G1Report` with the five §8.2 fields (headline, verdict_sentence, key_points[],
  advice[], limitations), whether it came from the LLM or the template, and one `llm_log` row per call.
- **Key files:** `backend/genai/client.py`, `prompts.py`, `validator.py`, `templates.py`,
  `g1_report.py`, `llm_log.py`; `config/llm.yaml`.
- **The flow (§8.2, §8.8):**
  1. The structured result becomes a display JSON: every number rounded by code (pH 2 decimals,
     TDS whole mg/L, temperature 1 decimal, ...). Raw millivolts, flag bit values and formula
     constants are left out (D-075).
  2. The LLM gets the blueprint's system prompt word for word, plus a short "how to apply these rules"
     block that states exactly what the validator checks (D-076).
  3. The validator checks the answer. If it fails, the LLM is asked once more with the errors appended.
  4. If it fails again, or the API fails or times out, or no LLM is configured, the fixed template
     report is used. The template is built from the same display JSON and always passes the validator.
  5. Code adds the disclaimer "Automated advisory, not a substitute for laboratory testing" (in the
     report's language) if the LLM left it out (§8.8).
- **The validator (`validator.py`, deterministic, tests written first):**
  - Numbers: every number in the answer must appear in the JSON the LLM received (plus 10500 and
    2012), compared by value (6.4 = 6.40). Devanagari and Gurmukhi digits are converted first, so an
    invented number cannot hide in Hindi or Punjabi digits.
  - Verdict: `verdict_sentence` must contain exactly the verdict word (e.g. `EXCEEDED`) and no other
    verdict word. "UNACCEPTABLE" is not read as "ACCEPTABLE".
  - No "safe" claims unless the verdict is ACCEPTABLE (§8.2 rule 3). Word lists in English, Hindi and
    Punjabi; for other verdicts even "not safe" is refused, as in the blueprint's example.
  - `limitations` must say that the not-assessed parameters need laboratory testing.
  - Format: valid JSON with exactly the five fields; language: at least half of the letters in the
    requested script.
- **LLMClient (`client.py`, §8.1):** `generate(system, user, *, json_mode=False, tools=None) ->
  LLMResult`.
  - `ClaudeClient` (the team's choice) and `GeminiClient` use the official libraries (P-19).
  - Model, effort, max tokens, timeout and retries come from `config/llm.yaml`. Claude:
    `claude-opus-5-5`, effort medium. Gemini: no model is set yet, so it refuses to run.
  - Every failure becomes `LLMError` with a short kind (timeout, connection, rate_limit, http_NNN,
    refusal, truncated, empty).
  - `tools` raises NotImplementedError until F17. The optional Ollama client is not built.
- **Constants and their sources:** temperature 0-0.3 (§8.1, enforced when loading the config;
  not sent to Claude, P-20 / D-078); one
  retry (§8.2); disclaimer text (§8.8 Transparency); display precision (D-075).
- **Tests (97):**
  - `test_genai_validator.py` (48):
    - number extraction (incl. Devanagari and Gurmukhi digits) and the display JSON;
    - faithful reports in all three languages pass;
    - adversarial answers are rejected: invented number, differently rounded number, number in Hindi
      digits, softened, strengthened or missing verdict, a second verdict word, "safe" claims in all
      three languages, missing not-assessed mention, wrong language, malformed JSON.
  - `test_genai_client.py` (24):
    - requests are built from the config (fake provider libraries, no network);
    - temperature range; refusal, truncation, empty answer, timeout, connection, 429 and 500 all
      become LLMError;
    - Gemini request and errors; provider choice from `LLM_PROVIDER`.
  - `test_genai_report.py` (25):
    - first answer valid;
    - retry with the errors appended;
    - two failures give the template; an unparseable answer counts as a failure;
    - an API failure gives the template with no retry;
    - no LLM gives the template;
    - the disclaimer is added once; `llm_log` rows (hashes, validation result, model);
    - every template (4 verdicts x 3 languages) passes the validator;
    - the command line prints all three languages.
  - Checked once by hand: the command line printed the three template reports for today's real reading
    (pH 7.73, TDS 205 mg/L, ACCEPTABLE) correctly in English, Hindi and Punjabi.
- **Known limitations:**
  - No real LLM output has been produced or evaluated yet. The §8.9 number-consistency rate (100+
    results) is F23 work and needs approval for the paid calls.
  - Hindi and Punjabi templates, the disclaimer and the "safe" word lists are written by the coding assistant
    and were native-speaker reviewed by the team (HT-23, 2026-11-25).
  - The validator can only check numbers and keywords. It cannot judge whether the wording is
    misleading in some other way, so the team should read real outputs (HT-24).
  - Claude has no "JSON mode" switch: JSON is asked for in the prompt and checked by the parser.
- **Viva notes:**
  - The LLM never decides anything. It gets the verdict and the rounded numbers, and code checks that
    its answer kept them exactly; otherwise a fixed template is shown.
  - The worst case is therefore the template report, which is still correct, never a wrong answer.
  - Numbers are compared as values in any script, so "६.४" in Hindi is checked like "6.4".
  - Every call is logged with hashes, the validation result, the latency and the model, so the §8.9
    pass rate can be measured later without storing any text.

### 5.11 Telegram bot and alert engine (F10)

- **Purpose and status:** tells residents of the pilot area, in their language, when the water does
  not meet IS 10500, and answers simple commands (§9). PROTOTYPE: everything is built and tested
  without Telegram. The real bot has not run yet (needs the token and the test group, HT-25), and
  `test_mode` is on, so every message goes only to the team's test group (project rules §7).
- **Inputs:**
  - the processed store: `compliance` statuses, `readings_clean` values and flags, `subscribers`,
    `alerts_log`;
  - `config/thresholds.yaml` (`alerts:`) and `config/areas.json`;
  - `.env`: `TELEGRAM_TOKEN`, `TELEGRAM_ADMIN_CHAT_IDS`, `TELEGRAM_TEST_GROUP_ID`, `DATABASE_URL`.
- **Outputs:** Telegram messages, the /trend PNG, `subscribers` rows, and one `alerts_log` row per
  alert decision (recipients, delivered, failed).
- **Key files:** `backend/alerts/{rules,engine,messages,subscribers,log,settings}.py`,
  `backend/alerts/channels/{base,telegram,sms_stub}.py`, `bot/{main,commands,texts,trend_chart}.py`.
- **Alert rules (`rules.py`, §9.3; tests written first):**
  - CRITICAL `exceeded:<p>`: IS 10500 EXCEEDED on 2 consecutive readings without a fault flag for
    that sensor, or on one such reading while another parameter is above its acceptable limit
    (the corroborating parameter).
    - "TDS uncorrected" is a calibration status, not a fault, so it does not block an alert.
    - A spike or jump flag does block, so CRITICAL comes about 2 minutes after a sudden change.
  - WARNING `permissible:<p>`: above the acceptable limit (but not confirmed EXCEEDED) for 30
    minutes. WARNING `sensor_health:<sensor>:<day>`: a sensor fault-flagged in at least 20 % of at
    least 60 readings today (once per sensor per day).
  - MAINTENANCE (admins only): `data_gap`, no reading for 15 minutes (older readings then raise no
    water alerts); `not_assessable`, nothing assessable for 15 minutes.
  - G5 checklist (F20, §9.3 "Sensor-health checklist (G5)"): `data_gap`, `not_assessable` and
    `drift` messages carry the checklist for the node or the drifting sensors in the same
    admin-only message. A `sensor_health` WARNING also reaches residents, so its checklist goes
    to admins as a separate message (`checklist:<sensor>`). Each checklist is a
    `maintenance_log` entry.
  - Anti-spam:
    - cooldown: a rule that is still active is repeated at the same level only after 6 h;
    - escalation from WARNING to CRITICAL is always sent;
    - no WARNING for a parameter while its CRITICAL is active;
    - hysteresis: an alert clears only after 30 minutes inside the acceptable limit with a margin
      (pH 6.6-8.4, TDS <= 475 mg/L), then one INFO recovery message (`recovered:<p>`) goes to
      everyone who got the alert;
    - after a recovery, a new episode is always sent (D-083).
  - The state comes from `alerts_log`, so it survives a restart and needs no extra table.
  - Anomaly WARNINGs and drift notices (F11, S-19) carry the G3 explanation of their event
    (F18).
  - WARNING `forecast:<p>` (F14): see module 5.18. Never CRITICAL.
- **Delivery (`engine.py`):**
  - Recipients follow the §9.3 table: CRITICAL to every subscriber in the area; WARNING to
    "WARNING and above" subscribers; admins get both; MAINTENANCE goes to admins only.
  - Quiet mode (/mute) removes residents, not admins.
  - Messages are throttled to 25 per second (§9.3). A 429 waits as Telegram asks (up to 3 tries);
    a 403 marks the subscriber blocked.
  - Test mode sends each alert to the test group only, once per language, headed "TEST MODE (live:
    N recipients)".
  - Daily summary at 08:00 IST: the G1 report (LLM if configured, else the template) to
    subscribers who chose "all".
- **Messages (`messages.py`, §9.4):** fixed templates in English, Hindi and Punjabi.
  - Header: severity, area, data time (IST); then what happened; then the verdict sentence from
    the engine; then the readings, advice, the "single sensor node" note and the /status line.
  - The numbers are the same rounded values as the G1 display JSON.
  - Admin (MAINTENANCE) messages are English only.
- **Bot (§9.2):**
  - `/start` explains the alerts and exactly what is stored.
  - `/subscribe` is area, then language, then "I agree"; nothing is stored before that, and the
    consent time is recorded (§4.3).
  - `/status`; `/report` (G1, limited to 1 per user per 10 min); `/trend` (PNG of the last 24 h);
    `/language`; `/severity` (CRITICAL only / WARNING and above / all incl. daily summary).
  - `/stop` deletes the record; `/help`. `/ask` and free text say "not available yet" until F17.
  - Admin: `/stats`, `/mute on|off`, `/broadcast <text>`.
  - Chat IDs are hashed in the bot's logs (§8.8), and the HTTP library's request log (which would
    show the bot token) is turned off.
- **Config:** `alerts:` in `config/thresholds.yaml`.
  - From the blueprint: 2 confirming readings, the 6 h cooldown, 25 messages per second (under
    Telegram's ~30).
  - PROVISIONAL, to be tuned (HT-16): 30 min permissible, 30 min and the margins to clear,
    15 min gap / not assessable, health 20 % of 60 readings, summary 08:00 IST, /report 10 min.
- **Tests (72):**
  - `test_alert_rules.py` (23):
    - no alert for normal water or a single EXCEEDED reading; 2 in a row or a corroborating
      parameter gives CRITICAL;
    - a fault flag or a 10-minute gap breaks confirmation, while "TDS uncorrected" does not;
    - WARNING after 30 but not 20 minutes;
    - cooldown then a reminder after 6 h; escalation; no WARNING under an active CRITICAL;
    - the hysteresis margin, the full clear time, a single recovery, a new episode after recovery;
    - data gap (and stale data skipped), data returning, not-assessable, sensor health once a day.
  - `test_alert_engine.py` (30):
    - recipients for every level, quiet mode, an admin who is also a subscriber;
    - live delivery logged with 403 -> blocked; test mode (all languages, English-only
      maintenance, no test group), throttling;
    - the whole loop with cooldown, the daily summary, broadcast;
    - the §9.4 message layout in three languages; recovery and maintenance messages;
    - `/status` verdict-first; Telegram 429 retry and give-up, 403, other errors; the SMS stub;
      the subscriber store.
  - `test_bot.py` (19): start text in three languages; the consent flow (nothing stored before
    "I agree"); refusal of unknown choices; /stop deletes; language and level changes; /status;
    the /report rate limit; the /trend PNG and its no-data case; /ask; /help; admin-only commands;
    /mute; /stats; /broadcast; every command registered in the Application; the chat-ID helper.
  - Checked once by hand:
    - `/status` text for today's real reading in English and Hindi;
    - a CRITICAL alert replayed from the SYNTHETIC demo's acid discharge, in English and Punjabi
      (fires at the third minute: the first reading carries PH_RATE);
    - the /trend PNG for 24 h of demo data.
- **Known limitations:**
  - Not yet run against Telegram (HT-25, HT-26).
  - The alert note differs from the §9.4 template at the team's request (P-28): "Automated advisory
    from a single sensor node (pilot); not a substitute for laboratory testing." instead of "...;
    confirm with laboratory testing."
  - `python -m bot.main --demo` (S-41, D-148) answers from the SYNTHETIC demo database so the team can
    try every command before the node has logged real data; every reply and alert then carries the
    synthetic banner, and test mode still sends alerts only to the test group.
  - One device per area is used for /status, /report and /trend (the pilot has one).
  - Alerts are checked once a minute.
  - The daily-summary LLM call blocks the bot for its duration once a day.
  - Thresholds are PROVISIONAL.
- **Viva notes:**
  - The bot never judges the water. It reads the statuses the IS 10500 engine stored and applies
    the §9.3 rules: confirmation, cooldown, hysteresis.
  - Every rule is a small, tested function. The alert state lives in `alerts_log`, so a restart
    neither repeats nor forgets alerts.
  - Privacy:
    - only chat ID, area, language, level and consent time are stored;
    - nothing is stored before "I agree", and /stop deletes the record;
    - chat IDs are hashed in the logs.
  - Test mode guarantees that no resident gets a message before the team has checked everything
    in its own group.

### 5.12 Pollution classification, rule-based (F13)

- **Purpose and status:** a simple class (Safe / Marginal / Polluted / Unsafe) for analytics and
  as the label generator for the optional ML model (§7.2). IMPLEMENTED for the rule-based part; the
  ML part (Random Forest / XGBoost) is PLANNED, because it needs labelled real data.
- **Inputs:** the verdict and the WQI class: from a `StructuredResult` (`classify_result`) or from
  the `compliance` and `wqi` tables (`class_series`).
- **Outputs:** the class, or `None` ("not classified") when the verdict is NOT_ASSESSABLE.
- **Key files:** `backend/ml/classify/rules.py`; the dashboard's Analytics page (`dashboard/views.py`,
  `dashboard/data.py: class_distribution`).
- **The mapping (P-22, D-086):**

  | IS 10500 verdict | WQI class | Class |
  |---|---|---|
  | ACCEPTABLE | Excellent, Good, or not computable | Safe |
  | ACCEPTABLE | Poor, Very poor | Marginal |
  | PERMISSIBLE_ONLY | any | Marginal |
  | EXCEEDED | up to Very poor, or not computable | Polluted |
  | EXCEEDED | Unfit for drinking | Unsafe |
  | NOT_ASSESSABLE | - | no class |

  The verdict sets the band; the WQI only refines it. So the P-14 example (pH 6.40, TDS 920: WQI
  42.4 "Good", verdict EXCEEDED) is Polluted, never Safe.
- **Safety rule (§7.2):**
  - The class is advisory. It appears only on the Analytics page, after the verdict, with
    `CLASS_NOTE`: "Safe" means within the acceptable limits for the measured parameters only.
  - A test checks that no Telegram, alert or GenAI code imports it.
- **Label generator:** `training_labels()` returns classified readings with no quality flag on any
  sensor (§5.2: flagged rows are excluded from ML training). Real data carries "TDS uncorrected"
  until the TDS calibration (HT-12), so it gives no training labels before then.
- **Constants and their sources:** WQI classes from §6.2 (`backend/wqi/index.py`); no new numbers.
- **Tests (23, `test_classify.py`):**
  - every row of the mapping, values as stored in the database, unknown values refused;
  - the P-14 example; NOT_ASSESSABLE without a class; the note;
  - the class series and counts from the store; training labels without flagged or unclassified
    readings;
  - the class never reaches resident-facing code.
  - Plus 4 dashboard tests (`test_dashboard.py`): class distribution, alert history, Analytics
    shows the verdict before the class, the Alerts page.
  - Checked by hand: today's real reading is ACCEPTABLE with no WQI (TDS uncorrected), so the class
    is Safe; the Analytics and Alerts pages render on the real database without errors.
- **Known limitations:**
  - Four coarse classes from three parameters.
  - "Safe" is a label name kept from the blueprint, limited by its note.
  - The ML part is not built.
- **Viva notes:**
  - The class is a summary label, not a second verdict. It is built from the verdict, so it can
    never contradict it, and residents never see it.
  - It exists mainly to label our own data for the ML model, which §7.2 requires to be compared
    against this rule-based baseline.

### 5.13 Anomaly and change-point detection (F11) and source attribution (F12)

- **Purpose and status:**
  - Finds unusual changes in the water readings and names a likely cause, never a certain
    diagnosis (§7.1, §7.3).
  - F11 is PROTOTYPE: built and tested on crafted series, but its detection rate, false alarms and
    delay on real logs (§11) wait for at least 48 h of logging (HT-27).
  - F12 is IMPLEMENTED: every signature rule is tested.
- **Inputs:** `readings_clean` (values and quality flags) of one device; `anomaly:` and
  `attribution:` in `config/thresholds.yaml`.
- **Outputs:**
  - `events` rows: type, start and end, parameters, size in baseline SDs, severity, likely cause,
    confidence, explanation.
  - The events in the structured result (so G1 and the dashboard see them).
  - A WARNING "anomaly" or a MAINTENANCE "drift" alert (F10), which names its event so G3
    (F18) can explain it. The `explanation` column keeps the F12 rule text; G3 explanations
    are made when an event is shown to a person, because each run replaces the window's
    events.
- **Key files:**
  - `backend/ml/anomaly/{detectors,events,inject,settings}.py`;
  - `backend/ml/attribution/rules.py`; `scripts/evaluate_detectors.py`;
  - `backend/ingest/worker.py` (runs detection every 15 min).
- **How one run works (`events.py`):**
  - Window and baseline: the last 24 h of a device, against its own previous 24 h.
  - Readings with a QC fault flag are removed per sensor first, so a faulty sensor is never
    reported as pollution.
  - On pH, TDS and relative turbidity:
    - EWMA chart (lambda 0.2, 3 sigma, §7.1);
    - CUSUM (k 0.5, h 8 SDs);
    - PELT with the rbf cost on 5-minute means (penalty 10, changes of at least 3 SDs);
    - a drift test (72 h slope, with no single hour holding most of the change).
  - Isolation Forest on all four fields, fitted on the baseline (unusual combinations).
    Temperature is used only here, because its daily cycle would otherwise look like a change every
    day.
  - Detections under 2 SDs are dropped. The rest, within 15 min of each other, merge into one event.
  - Dating, size and severity:
    - the start comes from PELT when it found the change (EWMA notices, PELT dates);
    - the size is the largest change in baseline SDs;
    - severity is low (< 4), moderate (>= 4) or high (>= 6).
  - Single-sample spikes come from the QC Hampel filter (F05), not a second implementation.
    QC flags also give the sensor-fault events:
    - flatline, out of range and saturation always;
    - spike or rate jumps only when they are not the start of a real change in the same field.
  - Re-running replaces the window's events, so they are never duplicated.
- **Likely cause (`attribution/rules.py`, §7.3; P-23):**
  - The rules compare medians: during the event against the 24 h before it (clean readings only).

  | Signature | Likely cause | Confidence |
  |---|---|---|
  | pH falls with turbidity rise | acidic discharge or organic decay | low to medium |
  | pH rises with TDS rise | alkaline or detergent-type discharge | low |
  | TDS up >= 20 %, turbidity flat, pH stable | dissolved-salt input | medium |
  | turbidity up >= 2 points, TDS normal | surface runoff or sediment | low (P-23: rainfall not checked; medium in §7.3) |
  | temperature up >= 2 C with another change | thermal discharge or sensor placement | low |
  | flatline or isolated jump in one channel | sensor fault, not pollution | high (by QC) |
  | gradual change over days (§7.1 drift) | possible sensor drift: check calibration | low |

  - The first matching row in this order wins; otherwise no cause is named.
  - Every explanation ends with "a likely category, not a certain diagnosis".
- **Alerts (§9.3):**
  - A moderate or high change-point event that ended within 30 min gives one WARNING "anomaly"
    (6 h cooldown), naming the likely cause in EN/HI/PA. It is not sent while a water-quality alert
    is active.
  - A drift event gives a MAINTENANCE notice to admins.
  - Sensor-fault and low events alert nobody.
- **Dashboard:** Trends shades events (orange change, red fault); Analytics lists them with cause,
  confidence and explanation. The synthetic demo now runs detection.
- **Evaluation harness (`inject.py`, `scripts/evaluate_detectors.py`; §7.6, §11):**
  - Injects a spike, a step or a drift into real logs, re-runs the real QC, detects, and scores
    detection rate, delay and events without injections.
  - It writes to `docs/evaluation.md` only for real data.
- **Constants and their sources:**
  - From §7.1: EWMA lambda 0.1-0.3 and the 3 sigma limits.
  - Everything else is PROVISIONAL in `config/thresholds.yaml`, to be tuned on real logs (HT-16).
- **Tests (56):**
  - `test_anomaly_detectors.py` (13): each detector quiet on normal data, finds its change,
    skips removed readings; PELT location and size; Isolation Forest needs a run and names the
    parameters; drift slope.
  - `test_attribution.py` (15): every table row; P-23 note; precedence; flat or stable
    conditions; temperature alone; sensor fault; missing values; baseline medians without flagged
    readings.
  - `test_anomaly_events.py` (11):
    - normal water has no events;
    - salt step -> one dated change-point attributed to salt; acid; runoff;
    - flatline and isolated jump are faults, while the jump at a real step is not;
    - gradual drift; no baseline -> no statistical events;
    - stored once and attached to the structured result.
  - `test_injection.py` (8): injection, QC re-run, scoring, a step found in normal data, the
    script, and the refusal to write synthetic results.
  - 5 alert-rule tests, 1 message test, 2 dashboard tests, 1 worker test.
- **Checked by hand:**
  - Synthetic demo: the scripted salt step (hour 30) is found at hour 29.8, high severity, cause
    "dissolved-salt input" with medium confidence; no false events.
  - Real database (3 readings): one low "sensor fault" event. The last reading's pH jump
    7.50 -> 7.73 carries the QC flag PH_SPIKE (the Hampel filter is weak on very short logs).
  - The evaluation script correctly says it needs 48 h of logs.
- **Known limitations:**
  - No real-log measurement yet (HT-27).
  - Thresholds are PROVISIONAL.
  - Events are re-detected while a new level is still compared with an older baseline (up to
    48 h).
  - The runoff signature cannot use rainfall (P-23).
  - The event size is in SD units, so it is not comparable across parameters.
- **Viva notes:**
  - Each detector answers a different question: EWMA, slow shifts; CUSUM, small persistent ones;
    PELT, where the change happened; Isolation Forest, unusual combinations; drift, slow sensor
    ageing.
  - QC-flagged readings are removed first, and QC's own flags become "sensor fault" events, so
    sensor faults and pollution are kept apart.
  - The cause comes from a transparent table, not a trained model: without labelled data that is
    more defensible (§7.3), and the confidence is always shown.
  - The detectors will be judged by injecting known events into real logs and counting what they
    find, how fast, and how often they cry wolf.

### 5.14 PDF reports in English, Hindi and Punjabi (F22)

- **Purpose and status:** daily and weekly reports a resident or official can keep or print
  (§10.2). IMPLEMENTED:
  - built, and every number tested against the structured result;
  - The coding assistant checked the rendering of real and demo reports with the Windows PDF renderer;
  - the Hindi and Punjabi pages were native-speaker reviewed (HT-23), and /report delivered the PDF in
    the team's live Telegram test (HT-26 step 0); the scheduled daily and weekly sends are not yet seen live.
- **Inputs:** the structured result for the period (24 h or 7 days), the G1 outcome (LLM or
  template), the fonts in `backend/reports/fonts/`.
- **Outputs:** PDF bytes. Files are written to `data/reports/` (git-ignored) by the command line,
  and sent as Telegram documents by /report, the daily summary and the weekly job.
- **Key files:** `backend/reports/pdf.py`, `backend/reports/texts.py`, `backend/reports/fonts/`;
  the delivery is in `backend/alerts/engine.py` and `bot/`.
- **The seven sections (§10.2):**
  1. Measured inputs: latest value, and min / mean / max / count over the period; quality flags.
  2. Derived chemistry, each value with its basis and limitation (§5.3).
  3. Compliance: the verdict sentence first, then the table of value, status, acceptable and
     permissible limits and note, and the limits version.
  4. WQI with its note (P-14), or why it cannot be computed.
  5. Events with their likely cause and confidence (F11/F12); forecasts "not available yet" (F14).
  6. Requires laboratory testing or additional sensors: the not-assessed list.
  7. The G1 plain-language summary with its disclaimer, and where it came from (model or
     template).
- **How it is built:**
  - `report_content()` is pure: it builds every line from the structured result in the same
    display precision as the G1 JSON (D-075).
  - `render_pdf()` draws it with ReportLab: A4, tables with header rows, a red banner for
    SYNTHETIC data, and a Latin-only page footer.
- **Hindi and Punjabi (P-24):**
  - ReportLab's `shaping` extra (HarfBuzz) places vowel signs and joins letters.
  - The Indic fonts have no Latin letters, so `markup()` gives each script its own font run.
  - ReportLab shapes a whole word with one font. So digits and brackets join their word's
    script, and where a word changes script (e.g. "PH_SPIKE।") a space is inserted.
  - The danda joins Hindi and Punjabi words alike.
  - A character missing from a font becomes "?", because a missing glyph would stop the shaping.
- **Delivery (§10.2 "sent to Telegram as documents"):**
  - /report sends the G1 text and the daily PDF in the user's language, built from the same G1
    outcome (no second LLM call).
  - The 08:00 IST daily summary attaches the daily PDF.
  - A weekly PDF goes out on Mondays at 08:00 IST.
  - Both go to subscribers who chose "all", or only to the test group in test mode, and are
    logged as `report:daily` / `report:weekly`.
- **Tests (27):**
  - `test_reports_pdf.py` (23):
    - the section order; every number in the content comes from the structured result (four
      verdicts);
    - verdict first; the WQI note or reason; events and forecasts; the lab list; the summary with
      its source;
    - the synthetic banner; Hindi and Punjabi headings;
    - font runs, word rule, danda and missing-glyph handling; fonts and licence present;
    - HarfBuzz really reorders "कि"; the PDFs embed the right fonts;
    - a weekly report from the store; the command line writes three PDFs.
  - `test_alert_engine.py` (+3): the daily summary with its PDF; the weekly report in test mode;
    the 429 / 403 handling for documents.
  - `test_bot.py` (+1): /report with the PDF in the subscriber's language.
- **Checked by hand:**
  - Real-data Hindi report (2 pages) and demo Punjabi weekly report, rendered to images with
    Windows' built-in PDF engine: correct shaping and correct numbers.
  - Two defects found this way and fixed with tests: script changes inside a word (boxes for
    "°C" and "।"), and the danda splitting Punjabi words.
- **Known limitations:**
  - Technical notes (derived-value bases and limitations, QC flag names, engine notes, WQI
    reason) and the lab parameter names stay in English in all three reports.
  - A space appears before a danda that follows a Latin word ("ACCEPTABLE ।").
  - No charts in the PDF (the /trend image covers charts).
- **Viva notes:**
  - The PDF repeats the structured result: tables and numbers are built by code, and only the
    summary paragraph comes from the (validated) G1 text, exactly as §10.2 asks.
  - Indian scripts need shaping, which plain PDF text drawing does not do. HarfBuzz (the engine
    browsers use) shapes them inside ReportLab, so the text stays real, searchable text.
  - A test proves that every number in the report also appears in the structured result.

### 5.15 Conversational assistant with tool calling (F17, G2)

- **Purpose and status:** residents and the team ask about the water on Telegram (/ask or any text)
  or on the dashboard's Assistant page (§8.3). PROTOTYPE:
  - built and tested with scripted LLM turns;
  - the real model has not answered yet (API key, HT-24);
  - the tool-call correctness run needs the team's approval for its paid calls (HT-28).
- **Inputs:** the question, the person's language, the processed store (through the tools only),
  `config/llm.yaml` (`assistant:` limits).
- **Outputs:** the answer text (verdict line first when relevant, disclaimer last), the tools used,
  and `llm_log` rows (`G2:<lang>`).
- **Key files:** `backend/genai/{assistant,tools}.py`; `backend/genai/client.py` (tool calling);
  `bot/commands.py: ask`; `dashboard/views.py: assistant`; `scripts/evaluate_assistant.py`;
  `data/labelled/assistant_questions.json`.
- **The tools (`tools.py`, §8.3):**
  - `get_latest`, `get_trend` (min / mean / max / slope of clean readings), `check_compliance`,
    `get_events` (F11/F12), `get_sensor_health` (today's health score per sensor, last
    calibration);
  - `get_forecast` (F14) gives the newest forecast with its band, model version and quality, or
    says why there is none. `search_guidelines` (F19) gives passages with source and clause;
    see module 5.19.
  - Every argument is validated. An unknown tool, a device outside the person's area, an unknown
    parameter, an extra argument (e.g. "sql") or an out-of-range number gives an error result,
    which goes back to the model.
  - The schemas are strict (all properties required, nothing else allowed).
- **The loop (`assistant.py`):**
  1. A medical question (word lists in EN/HI/PA) gets a fixed refusal with a pointer to a doctor
     or the local water authority. No LLM call is made.
  2. A drinking question ("can I drink it?", "पी सकते", "ਪੀਣ") gets the engine's verdict sentence
     FIRST, written by code (§8.3).
  3. The model chooses tools; the backend runs them; the results go back (`turns`). At most 4
     model turns with tools and 6 tool calls.
  4. The answer is checked:
     - every number must appear in a tool result or the question;
     - no "safe"-type word unless the verdict is ACCEPTABLE;
     - the requested language.
  5. One retry with the problems appended; otherwise a fixed answer that points to /status and
     /report. API failures go straight to that fixed answer.
  6. The §8.8 disclaimer is always the last line.
- **Limits (§8.3):**
  - per user, 5 questions per 10 minutes (Telegram per chat ID, the dashboard per session);
  - the tool limits above;
  - all values in `config/llm.yaml`.
- **Evaluation (F17 "Done when", §8.9):**
  - `data/labelled/assistant_questions.json` has 21 questions in EN/HI/PA, every tool at least
    twice, each with the expected tool and arguments.
  - `python -m scripts.evaluate_assistant --yes --write` scores the model's first turn (one paid
    call per question) into `docs/evaluation.md`. Without `--yes` it only shows the cost.
- **Tests (46 new; two old "not built yet" tests replaced; suite 666 -> 710):**
  - `test_assistant_tools.py` (14): the seven strict specs; each tool's result; argument refusals;
    "not available" tools; no data.
  - `test_assistant.py` (21):
    - the loop with tool results replayed; invalid arguments returned as errors; too many tool
      calls;
    - drinking-question recognition (incl. Hindi "पीएच" = pH is not "drink"); verdict first with
      and without an LLM;
    - medical refusals in three languages with no LLM call;
    - invented number retried; "safe" refused for EXCEEDED; wrong language; API failure; the rate
      limit.
  - `test_assistant_eval.py` (4): the question set; scoring; failures; no paid call without `--yes`.
  - Plus 3 client tests (Claude strict tools and replay; Gemini function calling), 3 bot tests
    and 1 dashboard test.
- **Known limitations:**
  - No real LLM answer yet.
  - Recognising medical and drinking questions uses word lists (they can miss phrasings); the
    model is also told to refuse.
  - The number check cannot judge wording.
  - One device per area.
  - The rate limit is in memory, so a restart resets it.
- **Viva notes:**
  - The model never reads the database. It asks for whitelisted functions, the backend checks the
    arguments, and the model can only repeat what came back.
  - The verdict for "can I drink it?" is put first by code, so the AI cannot soften it. Since S-41
    (D-147) code writes the whole first part: the verdict, each reading against its limit and the
    fixed advice. The model adds only what the question asks beyond that, or nothing.
  - Medical questions never reach the AI; residents are sent to a doctor or the water authority.
  - Tool choice is measured on a fixed question set, as the blueprint's §8.9 asks.

### 5.16 Sensor-health assistant (F20, G5)

- **Purpose and status:** tells the team what to check when a sensor or the node misbehaves, as
  an ordered checklist, and keeps a maintenance log for the report (§8.6). PROTOTYPE:
  - built and tested with crafted sensor faults and scripted LLM answers;
  - the knowledge base was written from the blueprint's example and the problems met while
    bringing up this node, and approved by the team (D-129);
  - no real LLM run yet (API key, HT-24).
- **Inputs:** `readings_clean` (QC flags, latest values), today's health score (F05),
  `calibration_history` (F04), drift events (F11), the latest verdict (F07),
  `config/maintenance_kb.yaml`, `config/llm.yaml` (`sensor_health:`).
- **Outputs:** cases (sensor, symptoms, facts), ordered checklists, `maintenance_log` rows,
  `llm_log` rows (task `G5`), the admins' MAINTENANCE messages.
- **Key files:** `backend/genai/sensor_health.py`; `config/maintenance_kb.yaml`;
  `backend/alerts/engine.py` (`checklist_sensors`, `process_device`); `dashboard/views.py`
  (`maintenance`); `backend/store.py` (`maintenance_log`).
- **Diagnosis (`diagnose`, deterministic):**
  - Per sensor, the QC bits in the last hour of readings give `flatline`, `spike`, `rate_jump`,
    `out_of_range`, `adc_saturated`, `uncorrected` (TDS), `sensor_error` and `implausible`
    (DS18B20).
  - `reads_zero`: the latest pH <= 0.5 or TDS <= 1 ppm. `low_health`: today's health score
    (share of readings without a fault flag) below 80, counted only after 30 readings.
  - `calibration_old`: pH older than 30 days or TDS older than 90 days, or never calibrated.
    `drift`: an F11 drift event on the sensor in the last 3 days.
  - The node: `no_data` (no reading for 15 minutes; then only the node is checked, because
    sensor symptoms need fresh readings) and `not_assessable` (+ `adc_saturated`: all analog
    channels failed together).
  - All limits are in the `diagnosis:` section of the knowledge base, marked PROVISIONAL.
- **Checklist (`candidates`, `make_checklist`):**
  1. Candidates: the knowledge-base entries for that sensor that explain at least one symptom,
     most matching symptoms first, then the team's priority (1 = quick, cheap, most likely).
  2. The LLM gets the case and the candidates as JSON and answers
     `{"checklist": [{"id", "reason"}]}`. It may reorder and leave out checks, never add one.
  3. Checks: every id must be a candidate (not just any knowledge-base entry), no repeats, at
     most 200 characters per reason, and no number that is not in the input.
  4. One retry with the problems listed. Otherwise, or on an API failure or without an LLM, the
     knowledge-base order is used. Each call is logged in `llm_log` as `G5`.
  5. The steps shown are always the knowledge base's own text; the model's reason is added as
     "Why:".
- **Where it is used:**
  - Telegram, admins only (§9.3): with the `data_gap`, `not_assessable` and `drift` MAINTENANCE
    messages, and as a separate `checklist:<sensor>` message after a `sensor_health` WARNING.
    These alerts already have the §9.3 cooldown, so checklists do not repeat every minute.
  - Dashboard Admin page: the current cases with the knowledge-base order, saving to the log,
    marking entries done.
  - Command line: `python -m backend.genai.sensor_health [--template-only] [--db ...]`.
- **Maintenance log (P-25):** `log_checklist` opens an entry (sensor, symptoms, checklist ids in
  order, llm or template); `mark_done` records who did what and what was found; `list_entries`.
- **Tests (`test_sensor_health.py`, 20; plus 1 dashboard test):**
  - The knowledge base: valid, a draft, covers the §8.6 example (TDS flatlined at zero: probe
    dry, loose signal wire, module power), and has a check for every symptom the diagnosis can
    report; unknown symptoms and sensors are refused.
  - Crafted faults: TDS stuck at zero with the flatline flag gives exactly the §8.6 checks first;
    no data; no readings at all; all analog channels saturated; missing calibration; a healthy,
    calibrated node gives no case.
  - Scripted LLM answers: a valid reordering is used and logged as `G5`; an invented check, an
    invented number, a real entry that is not a candidate, and non-JSON all fall back to the
    knowledge-base order; no LLM uses it too; the message shows the knowledge base's text.
  - The maintenance log: entry written, closed, and a missing id refused.
  - With the alert engine: a data gap sends one admin message with the node checklist (LLM
    order) and logs it; a sensor-health WARNING reaches the resident without the checklist and
    the admin with it; a water-quality alert carries no checklist.
  - Dashboard: the Admin page shows the checklist, saves it, and marks it done.
- **Checked by hand (2026-10-31):** on the real database the command printed the node checklist
  (no reading since 12:13 IST, the node was switched off); on the synthetic demo it found no
  problem. Nothing was written to the real database.
- **Known limitations:**
  - The knowledge base was approved without line-by-line review (D-129).
  - The symptoms come from the last hour and today only; a fault that comes and goes over days
    shows up only through the health score or a drift event.
  - The dashboard shows the knowledge-base order, not the LLM's (no paid call per page view).
  - Telegram messages are limited to 4,096 characters; a drift on several sensors at once makes
    a long message (about 1,600 characters per sensor).
- **Viva notes:**
  - The symptoms are found by plain code from the QC flags, the health score and the
    calibration dates, so they are testable.
  - The AI can only reorder the team's own checks and explain them; anything else is rejected
    and the knowledge-base order is used.
  - The steps the team reads are always the knowledge base's own words.
  - Every checklist becomes a maintenance-log entry, so the report can show what went wrong and
    what was done.

### 5.17 Anomaly explainer (F18, G3)

- **Purpose and status:** turns a detected event into one or two plain sentences in English,
  Hindi or Punjabi: what the readings did, and the likely cause the §7.3 rule table chose, with
  its uncertainty (§8.4). PROTOTYPE:
  - built and tested with scripted LLM answers, including adversarial ones;
  - no real LLM run yet (API key, HT-24);
  - the Hindi and Punjabi template sentences and word lists were native-speaker reviewed
    (HT-23).
- **Inputs:** one event (F11) with its rule-based cause and confidence (F12); the readings from
  the 24 h before the event to its end (`readings_clean`); `attribution.baseline_hours` from
  `config/thresholds.yaml`; `config/llm.yaml` (`anomaly_explainer:`).
- **Outputs:** the explanation text, its source (llm or template), `llm_log` rows (`G3:<lang>`).
- **Key files:** `backend/genai/anomaly_explainer.py`; `backend/alerts/engine.py`
  (`explanations`); `backend/alerts/messages.py` (`compose_alert(..., explanation)`);
  `backend/alerts/rules.py` (the alert names its `event_id`); `backend/store.py`
  (`event_by_id`); `dashboard/views.py` (`explain`).
- **The input JSON (§8.4 "the event, the nearby readings, the QC flags and the rule-based cause
  category"):**
  - type, start and end (IST), duration in minutes, size in baseline SDs, severity;
  - for each parameter of the event: the median before (24 h) and during, and the lowest and
    highest during, using only readings without a fault flag, rounded as in G1 (D-075);
  - the QC flags set during the event (names only);
  - the likely cause and confidence, in the reader's language (the alert texts' translations).
- **The checks ("the same validator applies"):**
  - every number must be in the input JSON; no "safe" claim; the requested script (the G1
    checks);
  - at most two sentences (a decimal point does not end a sentence; the danda does);
  - names the rule's cause (word lists per category and language) and no other category;
  - says it is uncertain ("likely", "may", "संभावित", "ਸ਼ਾਇਦ", ...).
- **Flow:** one retry with the problems listed, then the fixed template. An API failure goes
  straight to the template. Without an LLM, or when the rule table found no likely cause
  (nothing to word), the template is used without a call.
- **The template:** "Compared with the previous 24 hours, the typical TDS level went from 258 to
  544 mg/L. The likely cause is dissolved-salt input (...), with medium confidence, but this is
  not a certain diagnosis." The same in Hindi and Punjabi. When every reading in the event was
  flagged, the first sentence says that the readings could not be compared. Tests check that
  the template passes the same checks for every category in all three languages.
- **Where it is used:**
  - Anomaly WARNING (residents): the explanation replaces the fixed cause sentence, in each
    recipient's language (in test mode, all three).
  - Drift MAINTENANCE (admins, English): added as "What the data shows: ...".
  - Dashboard Analytics: "Explain this event" for a chosen event and language. With an AI model
    configured a click costs one or two paid calls; without one the template is shown.
  - Command line: `python -m backend.genai.anomaly_explainer [--lang all] [--template-only]
    [--db ...]` explains the last 24 hours' events.
- **Tests (`test_anomaly_explainer.py`, 41; plus 1 dashboard test):**
  - The input: medians before and during, duration, baseline hours, the cause in English, Hindi
    and Punjabi.
  - The template passes the checks for all 7 categories in 3 languages (21 cases), says "no
    likely cause" when there is none, and handles fully flagged readings.
  - Scripted LLM answers: a good English and a good Hindi explanation are used and logged as
    `G3:<lang>`. Each of these falls back to the template after the retry:
    - another cause named; the cause left out; no uncertainty;
    - an invented number; a "safe" claim; three sentences; not JSON;
    - English when Hindi was asked.
  - Also: the retry carries the problems and can succeed; no call without an LLM or without a
    likely cause; an API failure gives the template.
  - With the alert engine: the anomaly WARNING carries the LLM explanation (one call for one
    language); the drift notice carries the template without an LLM.
  - The command line prints labelled template explanations. Dashboard: "Explain this event"
    shows the template.
- **Checked by hand (2026-11-01):** the command printed the templates for the demo's salt event
  in all three languages, and for the real database's one event (a pH spike on the last
  reading, a likely sensor fault).
- **Known limitations:**
  - The word lists that check the cause and the uncertainty can miss a correct wording (the
    answer then falls back to the template); they were native-speaker reviewed (HT-23).
  - The number check cannot tell whether a number is used correctly (e.g. before and during
    swapped).
  - Explanations are not stored; the alert and the llm_log hash record what was sent.
- **Viva notes:**
  - The rule table decides the likely cause; the AI only puts it into words, and the checks
    reject any answer that names another cause or sounds certain.
  - Every number in the explanation must come from the readings it was given.
  - If the AI fails, residents still get a fixed sentence built from the same numbers.
  - Explanations are made when an event is shown to someone, so each run of the detector does
    not cost an AI call.

### 5.18 LSTM forecasting (F14)

- **Purpose and status:** forecasts pH, TDS and relative turbidity 1, 3 and 6 hours ahead, and
  reports honestly whether the LSTM beats simple baselines (§7.4). PROTOTYPE:
  - the pipeline is built and tested on synthetic data;
  - there are no real results: the real database has 3 readings, and §7.4 needs "at least
    several weeks of continuous, timestamped, QC-passed data" (HT-30). Until a model exists,
    every output says that no forecast is available.
- **Inputs:** `readings_clean` (values without a fault flag on that sensor); `forecast:` in
  `config/thresholds.yaml`.
- **Outputs:** versioned model files with metadata (`backend/ml/models/`, git-ignored); the
  MAE / RMSE table (`docs/evaluation.md` with `--write`, real data only); `forecasts` rows; the
  uses listed below.
- **Evaluated on public Indian river data (S-28, `docs/evaluation.md`):** hourly data, about 6
  months, 5 stations chosen by a fixed rule before any model ran, all reported; pH and TDS estimated
  from conductivity (the data has no turbidity). LSTM vs persistence, stations won of 5: pH 0, 2, 3
  and TDS 0, 1, 3 at 1, 3, 6 h. Holt-Winters is often as good or better. Prototyping only: this says
  nothing about this project's water. Models trained here are not saved or used.
- **Key files:** `backend/ml/forecast/{settings,prep,baselines,lstm,train,predict,models}.py`;
  `scripts/evaluate_forecast_public.py`;
  `backend/ingest/worker.py` (`forecast_all`, `retrain_all`); `backend/store.py`
  (`save_forecasts`).
- **Library:** PyTorch 2.14.1, CPU build (project rules §6 leaves the choice to F14; D-113), and
  statsmodels 0.15.0 for Holt-Winters.
- **Data preparation (`prep.py`, §7.4):**
  - each 10-minute step is the mean of its QC-passed readings, labelled by the step's END time;
  - gaps of up to 3 steps (30 min) are filled by straight lines; longer gaps stay empty and no
    window crosses them;
  - chronological split 70 / 15 / 15 % (never shuffled); standard scaling fitted on the
    training part only;
  - inputs: 48 steps (8 h) of value + sin/cos of the IST hour of day; outputs: the next 36
    steps (6 h).
- **Models:**
  - persistence (last value), moving average (last hour), Holt-Winters (damped additive trend,
    plus an additive daily season with at least 2 days of history; parameters fitted on the
    training part);
  - LSTM: 1 layer of 32 units (allowed: 1-2 layers, 32-64 units), dropout 0.2, dense output of
    36 steps, Adam on mean squared error, early stopping (patience 8, at most 100 epochs), seed
    42.
- **Evaluation:** one forecast every hour across the test part; MAE and RMSE at 1, 3 and 6
  hours in the original units, for every model. "LSTM beats persistence" (lower RMSE) is stated
  per horizon. Less than 21 days of data → every result is labelled PRELIMINARY. Fewer than
  100 training or 10 test windows → nothing is trained, and the reason is reported.
- **Model files (`train.py`):**
  - `lstm-<target>-<device>-<UTC time>.pt` (weights) and `.json`;
  - the metadata holds: source (real or synthetic), data span, settings, scaler, validation
    RMSE per step, test scores, beats-persistence per horizon.
  - A forecast only uses a model trained on the same kind of data, so a model trained on the
    synthetic demo can never forecast the real node (both are called jd-node-01). Demo models go
    to `data/synthetic/models/`.
- **Running (`predict.py`, ingestion worker):**
  - every hour: for each target with a model, the last 48 steps up to the end of the last
    complete step give 36 forecast steps, each with a band of 1.96 × the validation RMSE at that
    step; stored in `forecasts`. No forecast when the last 8 h have a gap that cannot be filled
    (stale data).
  - daily check: any model missing or older than 7 days is retrained (§7.4 "retrain weekly");
    "not enough data" is logged.
- **Where forecasts are used (S-25):**
  - **Freshness:** a forecast made more than 2 h before the latest reading
    (`forecast.fresh_s`) is not shown, used or alerted on.
  - **Early alert (`rules.py`, §7.4, §9.3):** WARNING `forecast:<p>`, never CRITICAL, for pH
    and TDS when a fresh forecast leaves the acceptable limit within 6 h. Relative turbidity
    has no IS 10500 limit, so it never alerts. It fires only if:
    - the measured value is still inside the limit, unflagged, and no water alert covers it;
    - (D-120, `forecast.alert_requires_skill`) the model was trained on this kind of data,
      is not PRELIMINARY, and beat persistence at the horizon covering the crossing (a
      crossing 3.5 h ahead uses the 6 h score).
    - The §9.3 cooldown applies. The message in EN/HI/PA says it is a prediction, not a
      measurement.
  - **Assistant (`get_forecast`, §8.3):** forecast, band, model version, days of data,
    PRELIMINARY or not, and whether it beats persistence at that horizon. It says so when there
    is no recent forecast, when the horizon is beyond 6 h, or for temperature.
  - **Structured result (`forecasts`):** the newest fresh set at 1, 3 and 6 h. It also goes
    into the G1 input (told to call it a forecast) and the PDF's section 5 (§10.2), so every
    PDF number still traces to the result. The verdict never reads it.
  - **Dashboard Trends (§10.1, §7.4 "forecast vs actual"):** the latest forecast with its
    band and the forecasts made 1 h before against the actual line; each model's quality is in
    `docs/evaluation.md` and given to the assistant (D-135).
- **Tests (`test_forecast.py`, 26; `test_forecast_outputs.py`, 18; plus 1 worker test and 4
  dashboard tests):**
  - settings follow §7.4; resampling (mean, end-labelled, empty steps); only short gaps are
    filled; fault-flagged values are not used; IST hour features; the chronological split; the
    scaler is fitted on the training part only; windows skip gaps and stay inside their part;
  - persistence and moving average exactly; Holt-Winters follows a daily cycle and falls back to
    the last value with too little history; MAE and RMSE by hand;
  - LSTM output shape; training is repeatable with the seed and lowers the validation loss;
  - on 8 SYNTHETIC days: every model scored at every horizon, PRELIMINARY; the model saved with
    its version and metadata; the table labels synthetic and preliminary results; 3 readings
    give "not enough data" and no model; test windows only from the test part;
  - forecasts stored with bands and version, a rerun replaces them; none from old data or
    without a model; a synthetic model never forecasts real data; retraining only when due; the
    command line never writes synthetic results to `docs/evaluation.md`;
  - the early alert: WARNING at the right horizon and value; none from a model that loses to
    persistence at that horizon, a preliminary or mismatched model, old forecasts, or no
    crossing; a measured exceedance wins; both ends of the pH range; sent once with its text in
    the recipient's language; turbidity never alerts;
  - `get_forecast` values and each refusal; forecasts in the result and G1 input, old ones left
    out; the PDF lists them in all three languages and every number traces back;
  - dashboard: data functions, old forecasts not shown as current, the Trends traces and
    captions, and the message when there are none.
- **Checked by hand (2026-11-01, SYNTHETIC, not a result):**
  - On a 14-day synthetic database (built in a temporary folder) the whole pipeline ran in
    40 s for the three targets.
  - The demo's smooth scripted cycle suits Holt-Winters almost perfectly. The LSTM beat
    persistence for TDS at all horizons, but not for pH (1 h, 3 h) or turbidity (any horizon),
    and the table says so.
  - The forecast job then made 108 forecast points (3 × 36), and none for real data.
  - On the real database (3 readings) and the 3-day demo, the command reported "not enough data".
  - A Punjabi PDF with synthetic forecasts was rendered and read: section 5 displays correctly.
- **Known limitations:**
  - No real data yet.
  - One model per target, using only that target's history and the hour of day.
  - Relative turbidity has no IS 10500 limit, so its forecasts cannot raise an alert.
  - With the D-120 rule, no early alert is possible until a model has 21 days of real data
    and beats persistence.
  - The band comes from validation errors, not a probability model.
  - Training runs in the ingestion worker (tens of seconds weekly).
- **Viva notes:**
  - The data is split by time, never shuffled, and the scaler sees only the training part, so
    the test is a fair look into the future.
  - Every model is compared with "the value stays the same" (persistence); an LSTM that does
    not beat it is reported as such.
  - Forecasts are predictions, kept apart from measurements; they can never change the
    IS 10500 verdict.
  - A model trained on synthetic data can never be used for the real node.
  - A forecast can only ever raise a WARNING, and only from a model that has proven better
    than "the value stays the same".

### 5.19 Document search (F19, G4)

- **Purpose and status:** answers questions such as "what does high TDS mean?" from real documents,
  citing source and clause, because remediation advice is easy to get subtly wrong (§8.5).
  PROTOTYPE:
  - built, and retrieval measured on the real documents with the real embedding model;
  - answers are tested with scripted LLM turns only (API key, HT-24);
  - the team's groundedness check is pending (HT-33).
- **Inputs:** the cleared F19 entries of `data/public/SOURCES.json`; `docs/guidance/parameter_notes.md`; `rag:` in `config/llm.yaml`.
- **Outputs:** the index in `data/chroma/` (git-ignored; 84 chunks); passages with citations through
  `search_guidelines`, the dashboard's "Search the guidelines" and the command line; `docs/evaluation.md`;
  `data/labelled/groundedness_sheet.csv` (git-ignored).
- **Key files:** `backend/genai/rag/{documents,chunks,index}.py`; `backend/genai/tools.py`
  (`search_guidelines`); `backend/genai/assistant.py` (citation check, `NOT_COVERED`);
  `scripts/evaluate_rag.py`; `data/labelled/guidance_questions.json`.
- **What is indexed:** IS 10500:2012, CPCB's own Designated Best Use table, the WHO TDS, pH and
  turbidity documents, Guidelines chapter 10, and the notes (approved, D-129). The code still leaves
  out `blocked_until` entries and draft notes, with the reason printed.
  - Covers, prefaces and reference lists are excluded by page limits in the manifest. The TDS fact
    sheet is limited to its TDS entry, because its pages also carry toluene and another chemical.
- **Pipeline (§8.5):**
  - Text comes from pypdf (P-26). Cleaning joins words split across lines, removes running headers
    and contents lines, and fixes a short list of known spacing glitches.
  - Chunks: 300-450 tokens (counted by the model's own tokenizer), 50 overlap, split between lines
    so table rows stay whole. Each chunk keeps its pages and every heading it contains.
  - Embeddings: `intfloat/multilingual-e5-small` (MIT licence), pinned to a commit, run on this
    computer. Questions are not sent anywhere for retrieval. ChromaDB with cosine similarity;
    telemetry off.
  - Retrieval: the closest 20 passages at or above similarity 0.8, re-ranked by the share of the
    question's words they contain (§8.5 "optionally re-ranked"), then the top 4. Nothing at or above
    0.8 means "not found".
- **Answers (`assistant.py`):**
  - The model must call `search_guidelines` for such questions, and write its query in English.
  - If that search finds nothing confident and no other tool was used, code gives the fixed
    "not covered in the guidelines I have" (EN/HI/PA), with no further LLM call.
  - Otherwise the answer must name a returned source, and its numbers must come from the passages
    or other tool results; the "safe" and language checks still apply. One retry, then the fallback.
- **Measured (2026-11-01, real documents and model, `docs/evaluation.md`):**
  - Hit rate 29/36 = 81 % (English 24/26, Hindi 3/6, Punjabi 2/4), after two CPCB questions were
    added. Refused when not covered: 6/8.
  - The first run gave 21/34; fixing heading and page handling gave 25/34; re-ranking gave 27/34.
  - The two wrongly answered: "does boiling reduce TDS?" and "COD limit for river water". Passages
    come back that do not answer them, so the model must say "not covered" (told so, not yet
    tested on the real model). This is why the groundedness check matters.
  - Optimistic: the coding assistant wrote the questions and expected pages, and chose the threshold and
    re-rank weight on this same set.
  - Timing on this laptop: about 19 s for the first search after a start (loading), then 0.02 s.
- **Tests (`test_rag.py`, 55; plus 1 dashboard test):** text cleaning; heading detection,
  including false friends such as "5 NTU" and "0.1 M citric acid"; chunk sizes, overlap, clauses,
  pages, no text lost; page limits; blocked, draft and missing documents; the draft notes are
  marked and sourced; retrieval, threshold, re-ranking, rebuild, wrong-model refusal (real ChromaDB,
  fake embedder); cited answer accepted, uncited and invented-number answers refused; the fixed
  refusal in three languages with no extra LLM call; the question set, scoring and sheet.
- **Known limitations:**
  - A passage's first lines can repeat the end of the previous one (the 50-token overlap). The
    citation names the clause of the new content; its pages cover the whole passage (S-32).
  - Hindi and Punjabi questions are retrieved poorly when searched directly (5/10). The assistant
    avoids this by searching in English, which still needs testing on the real model; the
    dashboard's direct search does not.
  - The check confirms that a source is named and numbers appear in the passages, not that the
    sentence is what the passage says. That is the team's manual check.
  - Table rows sit inside larger chunks, so limits are the hardest thing to retrieve.
  - The pH document's text has stray spaces inside words ("activit y"), which no general rule fixes.
  - IS 10500 is the 2012 text without any later amendments.
- **Viva notes:**
  - The answer must come from retrieved text, never the model's memory, and must name its source.
  - If retrieval is not confident, code refuses; the model does not get a chance to guess.
  - Hit rate is measured, and reported with its weak spots: other languages and table rows.
  - Embeddings run locally, so a resident's question is not sent anywhere just to search.
  - Unreviewed documents stay out of the index, so the assistant cannot cite them.

---

### 5.20 Free cloud link (F24, P-30)

- **Purpose and status:** one public link that shows the working system with the laptop off (team's
  request, 2026-11-30). PROTOTYPE: built, unit-tested and run locally exactly as Streamlit Community
  Cloud runs it; the team publishes it (HT-37).
- **How it works:** the node already uploads to Firebase. The cloud process reads Firebase itself:
  `cloud/streamlit_app.py` copies the app's secrets into the environment names the code reads,
  `cloud/runtime.start()` (once per process) unpacks the SYNTHETIC demo, runs the first collection
  pass, schedules the collector (every 30 s) and anomaly detection (every 15 min), and starts the
  Telegram bot in a background thread; then the same dashboard is drawn.
- **Inputs:** Firebase `/readings` (as the laptop's worker); secrets by name (§8).
- **Outputs:** the dashboard at `https://<name>.streamlit.app`; Telegram messages (test mode as configured).
- **Key files:** `cloud/*`, `docs/deploy_cloud.md`; small hooks in `backend/ingest/source.py` (key from a
  secret), `backend/ingest/worker.py` (`scheduled_jobs(..., forecasting=False)`), `bot/main.py`
  (`run_polling(app, in_thread=True)`), `bot/commands.py` and `dashboard/views.py` (document search optional).
- **Tests:** `tests/test_cloud.py` (13): secrets → environment without overwriting; key from a secret;
  demo unpacked once and synthetic only; model descriptions shipped; services once per process; bot only
  with a token and not with RUN_BOT=0; Firebase failure tolerated; no forecast training; bot polling from a
  thread; document search optional; every requirement pinned; absolute store path.
- **Known limitations:**
  - Free tier: the app sleeps after about 12 h without visitors; the next visit wakes it in 1-2 minutes.
    No Telegram alerts while it sleeps. No service-level guarantee.
  - Alert history and subscribers reset when the app restarts; readings are re-read from Firebase.
  - Not in the cloud build: document search and the assistant's guideline lookup (memory), forecast
    training (PyTorch). Forecasting shows the stored SYNTHETIC demo forecasts.
  - One bot copy at a time: the laptop must not run `python -m bot.main` while the cloud app does
    (or set `RUN_BOT = "0"` in the secrets).
- **Viva notes:**
  - The hardware did not change: the cloud app reads the same Firebase data the laptop read.
  - Free hosting sleeps, so the system is "always available on visit", not "always on"; this is stated.
  - The cloud build leaves out only the heavy parts; verdicts, numbers and alerts use the same code.
  - Every library is pinned to the tested version (an unpinned server library broke a test run).

## 6. Data model

**Structured result (F03, schema version 1.1.0)**: built. Full definition in
`backend/structured_result.py`; JSON Schema in `docs/schema/structured_result.schema.json`.

| Field | Type | Notes |
|---|---|---|
| `schema_version` | "1.1.0" | fixed (1.1.0 added backend flag bits, P-8) |
| `source` | real / synthetic / public | honesty label (project rules §8) |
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
Backend QC bits (F05, P-8): 64 temp out of range (0-50 C) · 128 TDS uncorrected · 256 NTU
extrapolated · 512/1024/2048/4096 spike pH/TDS/turbidity/temp · 8192/16384/32768 flatline
pH/TDS/turbidity · 65536/131072/262144/524288 rate of change pH/TDS/turbidity/temp · 1048576 temp
implausible. The backend range check also sets 1/2/4. Which bits belong to which sensor:
`backend/qc/flags.py`.

**Firebase Realtime Database (§4.1, F02)**: paths and field names exactly as the blueprint.

| Path | Content | Who can write | Who can read |
|---|---|---|---|
| `/readings/{device_id}/{ts}` | pH, pH_mV, TDS_ppm, tds_mV, temp_C, turb_pct, turb_mV, q; key = 10-digit epoch s | that device (no delete) | backend only |
| `/devices/{device_id}/latest` | same fields + ts | that device | that device, backend |
| `/devices/{device_id}/meta` | area_id, location, lat, lon, installed, fw_version | backend/admin only | that device, backend |
| `/devices/{device_id}/calib` | pH, tds, turb coefficients | backend/admin only | that device, backend |

**SQLite processed store (§4.2 + P-3, column names per P-4, `PRAGMA user_version = 2`)**:
`readings_raw` (P-3), `readings_clean`, `compliance`, `wqi`, `events`, `forecasts`, `subscribers`,
`alerts_log`, `calibration_history`, `maintenance_log` (P-25), `llm_log`. Full DDL with comments
in `backend/store.py`. `CREATE TABLE IF NOT EXISTS` runs on every connect, so an older database
gains new tables without losing data. Notes:
- `events` adds `magnitude`, `parameters`, `cause_category` and `cause_confidence` (named in §7.1).
  Filled by F11/F12. `magnitude` is in baseline SDs; `severity` is low / moderate / high;
  `parameters` is a JSON list of reading fields.
- `subscribers` (F10): `severity_min` is INFO (all, incl. the daily summary), WARNING (default) or
  CRITICAL; `blocked` is set after a Telegram 403. /stop deletes the row.
- `alerts_log` (F10): one row per alert decision. `rule_id` is e.g. `exceeded:ph`,
  `permissible:tds`, `forecast:tds`, `recovered:ph`, `data_gap`, `sensor_health:ph:2026-10-31`,
  `daily_summary`,
  `report:daily` / `report:weekly` (PDFs, F22), `anomaly`, `drift`, `checklist:<sensor>` (the G5
  checklist sent after a sensor-health WARNING, F20), `broadcast`, or
  `quiet_mode:on` / `quiet_mode:off` (quiet mode). `failed` includes blocked
  recipients (the table has no separate column). `message_hash` is SHA-256 of the English text.
- `maintenance_log` (F20, P-25): one row per G5 checklist: `ts`, `device_id`, `sensor` (ph, tds,
  turbidity, temperature or node), `symptoms` and `checklist` (JSON lists of symptom codes and
  knowledge-base ids, in order), `source` (llm or template), `status` (open or done), and what
  the team did: `note`, `done_by`, `done_ts`.
- `llm_log` (F16): one row per LLM call. `task` is e.g. `G1:hi`, `G2:en`, `G3:pa` or `G5`; prompt and output are stored only
  as SHA-256 hashes. `validation_passed` is 1 or 0, or NULL when the call failed (no answer).
- `forecasts` adds `yhat_lower` and `yhat_upper` (§8.3 "error bar"). Filled by F14 every hour:
  `made_at` is the end of the last complete 10-minute step; `target_ts` is the end of the
  forecast step (`made_at` + 10 min ... + 6 h); the band is 1.96 x the model's validation RMSE
  at that step; `model_version` is e.g. `lstm-tds-jd-node-01-20261101T0400` (UTC).
- The allowed values for compliance status, verdict, parameter and event type come from the
  structured-result enums.

**SD card record (§3.2 amended by P-17, F01):** `/jd/data.csv`, one header line, then
`timestamp,boot_id,uptime_ms,device_id,area_id,pH,pH_mV,TDS_ppm,tds_mV,temp_C,turb_pct,turb_mV,quality_flag`
(timestamp 0 = not yet known). The `synced` column of §3.2 is replaced by the sync-pointer file
`/jd/sync.ptr` (byte offset of the first unsynced row), which §3.1 allows.

---

## 7. Interfaces

**Storage / ingestion (F02):**
- `ReadingSource` (`backend/ingest/source.py`): `device_ids()` and `fetch(device_id, start_key, limit)`.
  Implemented by `FirebaseSource` (Admin SDK) and by an in-memory fake in the tests.
- `Pipeline` (`backend/ingest/worker.py`): `process(device_id, from_ts)` means "recompute this device
  from this time onward". Implemented by `QcPipeline` (`backend/pipeline.py`), which the worker uses;
  `NoPipeline` remains for tests.
- `backend/store.py`: `connect()`, `insert_raw_readings()`, `latest_raw_ts()`.

**LLMClient (§8.1, F16):** `backend/genai/client.py`.
- `generate(system, user, *, json_mode=False, tools=None, turns=()) -> LLMResult` (text, model,
  latency_ms, stop_reason, token counts, `tool_calls`, `raw`).
- Tools (F17): `tools` is a list of `ToolSpec` (name, description, JSON Schema; sent as strict
  tools to Claude, function declarations to Gemini).
  - `turns` carries the earlier rounds of the §8.3 loop: the model's own reply, replayed
    unchanged (thinking blocks included), and the `ToolResult`s (D-100).
- Implemented by `ClaudeClient` and `GeminiClient`, and by a scripted fake in the tests.
- `client_from_env()` picks the client from `LLM_PROVIDER`; empty means no LLM (templates only).

**AlertChannel (§9.1, F10):** `backend/alerts/channels/base.py`.
- `async send(recipient_id, text, *, lang) -> DeliveryResult` (status sent / failed / blocked,
  attempts, error). It is async because python-telegram-bot is (D-081).
- Implemented by `TelegramChannel` and `SmsChannel` (a disabled stub), and by a fake in the tests.

---

## 8. Configuration and secrets (names only)

Backend (`.env`, template `.env.example`):
`FIREBASE_PROJECT_ID`, `FIREBASE_DATABASE_URL`, `GOOGLE_APPLICATION_CREDENTIALS`, `DATABASE_URL`,
`TELEGRAM_TOKEN`, `TELEGRAM_ADMIN_CHAT_IDS`, `TELEGRAM_TEST_GROUP_ID`, `LLM_PROVIDER`,
`ANTHROPIC_API_KEY`, `GEMINI_API_KEY`.

Cloud app (P-30, the Streamlit Secrets box, names only): the same names, plus
`FIREBASE_SERVICE_ACCOUNT_JSON` (the key file's JSON text, instead of `GOOGLE_APPLICATION_CREDENTIALS`)
and optional `RUN_BOT` (`0` keeps the bot on the laptop). `DATABASE_URL` is set by the app itself.

Document-search settings: `rag:` in `config/llm.yaml`. The embedding model (about 470 MB) is
downloaded once from Hugging Face into the user's cache; no token is needed.

Forecasting settings: `forecast:` in `config/thresholds.yaml`. The PyTorch CPU build is
installed from PyTorch's own package index (`--extra-index-url` in `requirements.txt`).

Gemini (free tier) and Claude (paid) are both configured; `LLM_PROVIDER` chooses (D-131).

Non-secret LLM settings (model, effort, max tokens, timeout, G1 retry, assistant limits, G3
sentences and retry, G5 reason length and retry): `config/llm.yaml`. The G5 knowledge base: `config/maintenance_kb.yaml`.

Firmware (`firmware/include/config.h`, template `config.example.h`):
`WIFI_SSID`, `WIFI_PASSWORD`, `FIREBASE_API_KEY`, `FIREBASE_DATABASE_URL`, `FIREBASE_USER_EMAIL`,
`FIREBASE_USER_PASSWORD` (the device's own account, D-022), `DEFAULT_DEVICE_ID` (must match the
device_id claim), `DEFAULT_AREA_ID`. Non-secret settings: `firmware/include/jd_settings.h`. NVS
(Preferences, namespace `jd`): device_id, area_id, tds_corr, boot_id, anc0..anc7.

Git-ignored secret patterns: `.env`, `.env.*` (except the example), `**/config.h` (except the example),
`*serviceAccount*.json`, `*service-account*.json`, `*-firebase-adminsdk-*.json`, `*.pem`, `*.key`, `secrets/`.

---

## 9. Data sources and labelling

| Folder | Holds | Status |
|---|---|---|
| `data/raw/` | Real device logs; never modified (project rules §7) | empty |
| `data/raw/legacy/` | Legacy data from the mid-sem system | `firebase_WaterMonitoring_export_2026-10-30.json`: the old Firebase sketch's single latest-values snapshot (pH, TDS, Temperature, Turbidity; no timestamps), copied unchanged (D-064). No `water_data.csv` exists. |
| `data/cleaned/` | QC-passed data | empty |
| `data/labelled/` | Labelled data for ML | empty |
| `data/public/guidelines/` | IS 10500:2012, WHO documents, CPCB criteria, for F19. Not measurements | fetched (S-26), git-ignored, listed in `data/public/SOURCES.json` |
| `data/public/datasets/` | Hourly Indian river data (Kaggle, used for the F14 evaluation), Kaggle potability and processed CPCB NWMP 2024 (not used by code) — prototyping only, never claimed accuracy | fetched, git-ignored, listed in `data/public/SOURCES.json` |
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

**Firmware build:** `pio run -d firmware -e esp32dev` (needs `firmware/include/config.h`; F01 sketch
verified SUCCESS on 2026-10-30: RAM 15 %, flash 78 %). **Host tests:** `pio test -d firmware -e native`
(needs a C++ compiler; runs in CI). **Serial monitor:** `pio device monitor -d firmware` (115200 baud).
**Flash:** `pio run -d firmware -e esp32dev -t upload --upload-port COMx`. Only after the team confirms
the board and port.

**Tests including Firebase rules:** plain `pytest` starts the Firebase emulator itself (needs the
Firebase CLI and Java; demo project, no keys), or reuses one already running on port 9000. CI runs
`firebase emulators:exec --only database --project demo-jal-drishti "pytest"` with
`REQUIRE_EMULATOR=1`, so the emulator tests can never be skipped there.

**Ingestion worker (needs `.env`):** `python -m backend.ingest.worker` (polls every 30 s),
`--once` (single pass), `--once --resync` (re-read all history).

**Deploy the security rules:** either `firebase deploy --only database --project <FIREBASE_PROJECT_ID>`
(needs `firebase login`), or, as done in S-11, a PUT of `config/database.rules.json` to
`<FIREBASE_DATABASE_URL>/.settings/rules.json` with the service account's access token (D-063). Live
rules were last deployed and verified on 2026-10-30.

**Calibration (team, after F01 is logging raw mV):** see `python -m scripts.calibrate --help` and
HT-11..HT-15. Subcommands: `window-stats` (mean/SD of a raw column over a time window), `ph`, `tds`,
`turbidity` (fit, print, and store with `--save`), `validate` (MAE/RMSE/R^2 on check samples).

**Tag a device account (team, needs the service-account key):**
`python -m scripts.set_device_claim --email <device email> --device-id jd-node-01`.

**Recompute clean data (after saving a calibration):** `python -m backend.pipeline --device jd-node-01
--from 0`. **QC thresholds:** edit `config/thresholds.yaml` (validated on start-up), then recompute.
**EC/TDS factor:** `config/chemistry.yaml` (P-11); change only with a new decision, then recompute.
**IS 10500 limits:** `config/limits_is10500.json`; any change needs a decision and a new `version`,
then recompute.

**Dashboard (F09):** `streamlit run dashboard/app.py`, then open the address it prints (usually
http://localhost:8501). Choose "Live database" (needs the ingestion worker running:
`python -m backend.ingest.worker`) or "Synthetic demo" (create it once with
`python -m scripts.make_demo_data`).

**G1 plain-language reports (F16):** `python -m backend.genai.g1_report --device jd-node-01 --lang all`.
Each language makes one or two paid API calls when `LLM_PROVIDER` is set. Add `--template-only`
for the fixed templates (no API call), or `--db data/synthetic/demo.sqlite` for the demo data.

**Assistant (F17):** Telegram `/ask <question>` (or any text to the bot), or the dashboard's
Assistant page. Tool-call evaluation: `python -m scripts.evaluate_assistant` (shows the cost),
then with `--yes --write` after HT-28 approval.

**Anomaly explanations (F18):** `python -m backend.genai.anomaly_explainer --lang all
--template-only` explains the last 24 hours' events (add `--db data/synthetic/demo.sqlite` for
the demo; without `--template-only` each event and language costs one or two paid calls). The
bot adds them to anomaly and drift alerts; the dashboard's Analytics page has "Explain this
event".

**Sensor-health checklist (F20):** `python -m backend.genai.sensor_health --template-only`
prints today's cases and checklists (add `--db data/synthetic/demo.sqlite` for the demo;
without `--template-only` each case with two or more checks costs one or two paid calls). The
bot sends checklists to admins with MAINTENANCE alerts; the dashboard's Admin page keeps the
log. The dashboard's Reports page also makes the PDF report.

**PDF reports (F22):** `python -m backend.reports.pdf --device jd-node-01 --period daily --lang all`
(`--period weekly`; `--template-only` for no LLM call; `--db data/synthetic/demo.sqlite` for the
demo). Files go to `data/reports/` (git-ignored).

**Forecasting (F14):** the ingestion worker retrains the models that are due (daily check;
weekly) and makes forecasts every hour. By hand: `python -m backend.ml.forecast.train
--device jd-node-01` (prints MAE / RMSE per model and horizon; add `--write` for
`docs/evaluation.md`, real data only). The synthetic demo: `--db data/synthetic/demo.sqlite`
(models go to `data/synthetic/models/`).

**Anomaly detection (F11):** the ingestion worker runs it every 15 min. By hand:
`python -m backend.ml.anomaly.events --device jd-node-01`. Detector evaluation on real logs
(needs 48 h or more): `python -m scripts.evaluate_detectors --device jd-node-01 [--write]`.

**Document search (F19):** `python -m backend.genai.rag.index` (re)builds the index; restart the
bot and dashboard afterwards. `python -m backend.genai.rag.index --search "What does high TDS
mean?"` searches it. `python -m scripts.evaluate_rag [--write] [--sheet]` measures it locally;
`--sheet --answers --yes` adds LLM answers to the sheet (84+ paid calls, so ask first).

**Forecasting on public data (F14):** `python -m scripts.evaluate_forecast_public [--write]` (a few
minutes; saves no model).

**Public documents and datasets:** `python -m scripts.fetch_public_sources` downloads what is
missing into `data/public/` and rejects any file whose checksum differs; `--check` only checks
what is on disk (no network).

**Bot (F10):** after HT-25, run the ingestion worker and, in a second terminal,
`python -m bot.main`. While `alerts.test_mode` is true in `config/thresholds.yaml`, alerts,
summaries and broadcasts go only to `TELEGRAM_TEST_GROUP_ID`. Chat IDs for `.env`:
`python -m scripts.telegram_chat_ids` (stop the bot first). Before the node has logged data:
`python -m scripts.make_demo_data --days 30 --with-forecasts`, then `python -m bot.main --demo`
(SYNTHETIC data, every reply labelled).

**Free cloud link (P-30):** follow `docs/deploy_cloud.md` (main file `cloud/streamlit_app.py`,
Python 3.11, secrets by name). To try the cloud build locally: install `cloud/requirements.txt` in a
new environment and run `streamlit run cloud/streamlit_app.py` with `RUN_BOT=0`.

---

## 11. Open issues, HUMAN TASKS and pre-setup status

### Pre-setup status (project rules §0), re-checked by the coding assistant on 2026-10-30 (S-11)

| Item | Status | Notes |
|---|---|---|
| Git | PRESENT | 2.43.0.windows.1 |
| GitHub repository for CI | PRESENT | private repo Kashish101204/jal-drishti; CI green (run 41023324622) |
| Python 3.11 | PRESENT | 3.11.9; project venv `.venv` created; suite passes on it |
| PlatformIO Core CLI | PRESENT | 6.1.16; `pio run` SUCCESS |
| ESP32 serial port | NOT FOUND | no board plugged in at check time |
| Node.js LTS | PRESENT | v20.12.2 |
| Firebase CLI | PRESENT | 14.11.0; not logged in, and not needed: rules were deployed with the service account (D-063) |
| Java JDK >= 11 | PRESENT | Temurin 17.0.20.1 |
| Legacy sketches + `water_data.csv` (§0.2) | PARTIAL | no sketches or CSV; the old Firebase snapshot was exported to `data/raw/legacy/` (D-064) |
| Firebase project details (§0.3) | PRESENT | project `water-monitoring-f01eb`, database in asia-southeast1; values only in `.env` / `config.h` |
| Service-account JSON outside repo (§0.3) | PRESENT | outside the repo (OneDrive Desktop; moving it to a non-synced folder is advised). Its contents were pasted into chat once; the team chose not to rotate it (see S-11). |
| `.env` and `config.h` created (§0.4) | PRESENT | created and filled by the team; both git-ignored |
| Blueprint PDF in `docs/blueprint/` | PRESENT | copied in S-28 |

### HUMAN TASKS

Closed in S-28, by the team's instruction of 2026-11-02 ("consider all documents to be approved",
D-129): HT-18 (limits, checked by the coding assistant against the text), HT-29 (knowledge base), HT-31
(sources), HT-32 (notes). These were accepted without the team's line-by-line review. HT-05 closed:
the blueprint PDF is in `docs/blueprint/`. HT-24 closed: key added, first real runs done (S-30). HT-22 closed: the pilot location is "Thapar Institute of Engineering and Technology" (S-34). HT-28 closed: assistant evaluation run, 21/21 (S-39). Summary of what is left: `docs/final_checklist.md`.

Closed in S-01 (done by the coding assistant at the team's request): HT-01 Python 3.11, HT-02 PlatformIO and
firmware build, HT-03 Firebase CLI and Java installs, HT-06 legacy files (confirmed not available).
Closed in S-02: HT-04 (team logged in to GitHub; the coding assistant created the private repo and pushed).
Closed in S-11:
- HT-07: `.env` and `config.h` created by the team.
- HT-08: rules deployed by the coding assistant with the service account, with the team's go-ahead.
- HT-09: device account tagged `device_id = jd-node-01`.
- HT-10: anonymous read and write of `/`, `/WaterMonitoring` and `/readings` all return "Permission
  denied".
- HT-03b is no longer needed.

Open:
- **HT-02b Serial port.** Plug the ESP32 in by USB and run `pio device list`; report the COM port.
  Needed before flashing (HT-20).
- **HT-20 DONE (S-13):**
  - The board joins the 2.4 GHz iPhone hotspot (`config.h` updated by the team).
  - NTP synced; rows are uploaded, including a back-filled pre-NTP row (P-17 confirmed on hardware).
  - All four sensors read plausibly in tap water with q=0 at the firmware: pH about 7.5 (initial
    equation), TDS about 207 ppm, 24.8 C, turbidity about 0.5 % (2.48 V).
  - Rows from earlier boots that never reached NTP stay on SD as untimed (expected).
- **Wi-Fi requirement:** the hotspot must be 2.4 GHz (OnePlus: no band option was found; iPhone:
  "Maximize Compatibility" ON). For 24/7 logging, use an always-on 2.4 GHz network.
- **HT-20 history (S-12):**
  - **Done:** CH340 driver installed (COM5); old firmware backed up OUTSIDE the repo
    (`C:\Users\HP\jal-drishti-legacy\`, 0x000000-0x150000); new firmware flashed (hash-verified).
    The board logs a row every 60 s to SD (`ts=0` until NTP).
  - **Wi-Fi:** the board reports reason 201 "network not found". College Wi-Fi (enterprise login
    or captive portal) cannot be used. A phone hotspot with the same name and password as
    `config.h` must broadcast on **2.4 GHz**.
  - **Sensors:** GPIO33 (pH) and GPIO35 (TDS) read the ADC floor (142 mV, flag 16).
    - The pH module LED is OFF: it is powered from the **AC adapter**, as in the mid-sem setup;
      reconnect the adapter.
    - The TDS module is on; a dry TDS probe gives about 0 V, so put the probes in water.
    - Temperature (26.5 C) and turbidity (about 1.5 V) work.
  - **For 24/7 logging:** a 2.4 GHz router or 4G dongle near the node, or a college IT device
    network for MAC 8c:94:df:b9:a3:34.
  - **Manual flashing mode** if auto-reset fails: hold BOOT, press and release EN, release BOOT.
- **HT-20 First flash and run (F01).** Needs HT-02b and HT-07 (`config.h` with Wi-Fi and the device's
  own Firebase account; `DEFAULT_DEVICE_ID` must equal the claim set in HT-09). Insert a FAT32 SD card.
  1. Tell the coding assistant the COM port; it asks for confirmation, then flashes with
     `pio run -d firmware -e esp32dev -t upload --upload-port COMx`.
  2. Open `pio device monitor -d firmware` and report the lines you see in the first 3 minutes. Expected:
     a `JAL-DRISHTI F01-1 device=... boot=1 sd=ok` line, `[wifi] connected`, `[time] NTP synced`, then
     one `[sd] row` line per minute, and no `[up] ... failed` lines.
  3. In the Firebase console, check `/readings/jd-node-01/` has new 10-digit keys and
     `/devices/jd-node-01/latest` updates.
  4. Then START CONTINUOUS LOGGING and leave the node running: real data starts accumulating
     (raw mV stays usable after later calibration).
- **HT-19 Measure V_clear for relative turbidity (P-18; after HT-20).** Put the turbidity probe in
  distilled water for 5 minutes and get the mean `turb_mv`
  (`python -m scripts.calibrate window-stats --device jd-node-01 --column turb_mv --start S --end E`).
  Then dip it in visibly muddy water: `turb_mv` must DROP (if it rises, report it; the formula
  direction changes). Report both numbers; the coding assistant sets `TURB_V_CLEAR_MV` and you reflash.
- **HT-21 §3.4 acceptance tests (F01; amended by P-17).** Report what you observe for each:
  1. **Wi-Fi outage:** switch the router (or hotspot) off for 30 minutes, then on. Expected: within a
     few minutes every missed row appears in Firebase in order, about 60 s apart, with no duplicates.
     Check with `python -m backend.ingest.worker --once` (report its counts).
  2. **SD card pulled:** remove the card for 5 minutes, then reinsert. Expected: uploads continue
     while it is out (rows carry flag 32), `[sd] re-mounted` appears, and logging resumes.
  3. **Power cycle with Wi-Fi:** unplug for 1 minute, plug in. Expected: `boot=` increases, time
     resumes after NTP, old rows are not uploaded again (sync pointer intact).
  4. **Power cycle WITHOUT Wi-Fi:** Wi-Fi off, unplug and plug in, wait 10 minutes, Wi-Fi on.
     Expected: those 10 rows appear in Firebase with back-filled times about 60 s apart.
  5. **Two power cycles without Wi-Fi:** as 4, but unplug once more before Wi-Fi returns. Expected
     (P-17): rows of the first of those boots stay on the SD card only (untimed), and later rows upload.
  6. **TDS probe unplugged:** expected: TDS row flagged (16 and/or 2), the other values unaffected.
  F01 stays PROTOTYPE until these are reported.
- **HT-15 pH-TDS probe interference test (P-6; do this FIRST, about 30 min, tap water only).**
  1. Put both probes in a cup of room-temperature tap water. Wait 5 minutes.
  2. Note the time; log 10 minutes; note the time. Window A: TDS probe IN.
  3. Lift ONLY the TDS probe out of the water (leave it connected). Note the time; log 10 minutes;
     note the time. Window B: TDS probe OUT.
  4. Put the TDS probe back. Note the time; log 10 minutes; note the time. Window C: TDS probe IN again.
  5. For each window run `window-stats --device jd-node-01 --column ph_mv --start S --end E`.
  6. Report the three `n= mean= sd=` lines. The coding assistant compares them and proposes what to do next.
- **HT-11 pH buffer calibration (after HT-15).** Buffers 4.01, 6.86, 9.18; distilled water for rinsing.
  1. Rinse the pH probe; put it in buffer 6.86 (with the TDS probe in or out as HT-15 decides).
     Wait 5 minutes, then note the time; log 5 minutes; note the time. Also note the buffer temperature
     (DS18B20 reading or a thermometer).
  2. Repeat for 4.01 and 9.18, rinsing between buffers.
  3. `window-stats ... --column ph_mv` for each window gives MV1..MV3 (the means).
  4. `ph --device jd-node-01 --point MV:4.01 --point MV:6.86 --point MV:9.18 --temp-c T --operator "name"`.
     Check that the output looks sensible, then run it again with `--save`.
  5. Validation: later the same day, measure buffer 6.86 again (and a tap-water sample checked with a
     handheld pH meter, if one is available). Run
     `validate --device jd-node-01 --parameter ph --check MV:6.86:T [...]`.
  6. Report the outputs of steps 3-5. The coding assistant logs them in decisions.md.
- **HT-12 TDS reference solutions (no lab needed; about 30 minutes).** Buy a ready-made TDS
  calibration solution: 342 ppm NaCl (§5.1), or a 1413 µS/cm conductivity standard, which is 707 ppm
  on this system's NaCl scale (k = 0.5, `config/chemistry.yaml`). Also distilled water (chemist or
  battery shop) and a 10 or 20 mL syringe for measuring.
  1. Dilution by syringe: 20 mL standard + 20 mL distilled water = half the strength (171 or 353 ppm);
     optionally 10 mL + 30 mL = a quarter.
  2. For each solution, probe in, wait 5 minutes, log 5 minutes, then run `window-stats` for tds_mv
     AND temp_c. Measure with the handheld TDS meter too, if you have one, and write it down.
  3. `tds --device jd-node-01 --point MV:PPM:T --point MV:PPM:T ... --operator "name"` (at least 2
     points), check, then `--save`. Report the outputs.
  - With a 0.01 g jewellery scale instead: 3.42 g NaCl in 10.0 L of distilled water = 342 ppm.
- **HT-13 Turbidity curve: not possible (team, 2026-11-13: no lab or turbidimeter access).**
  Turbidity stays "relative" and its IS 10500 status stays CANNOT_ASSESS, as every page and report
  already says.
- **HT-14 Repeatability and drift.** On three different days, measure buffer 6.86 for 5 minutes and
  run `window-stats` (SD = repeatability) and `validate`. Report the outputs; the drift per day is then
  computed and recorded.
- **HT-23 DONE (team, 2026-11-25):** the team reported the native-speaker check of the Hindi and Punjabi
  texts done, with no corrections. Steps kept for reference. For each
  language, one fluent team member:
  1. Runs `python -m backend.genai.g1_report --lang hi --template-only` (then `--lang pa`) and
     reads the report. With `--db data/synthetic/demo.sqlite`, other verdicts can be seen too.
  2. Reads the verdict sentences and advice for all four verdicts in `backend/genai/templates.py`,
     and the disclaimer in `backend/genai/prompts.py`.
  3. Checks the "safe" word list in `backend/genai/validator.py` (`_SAFE_CLAIMS`): are common ways
     of saying "safe" or "drinkable" missing?
  4. Also reads the bot texts in `bot/texts.py` and the alert texts in
     `backend/alerts/messages.py` (F10).
  5. PDFs (F22): runs `python -m backend.reports.pdf --lang all --template-only` (and with
     `--db data/synthetic/demo.sqlite --period weekly`). In `data/reports/`, it opens the
     Hindi and Punjabi PDFs and checks that every word looks right (vowel signs, joined
     letters), and reads the labels in `backend/reports/texts.py`.
  6. Dashboard (F09): chooses Hindi, then Punjabi, in the sidebar, opens each page, and reads the labels in
     `dashboard/i18n.py`. A review the team supplied on 2026-11-13 was applied (S-33: 13 strings in each
     language), done with Gemini, an AI-assisted review that covered all 316 keys and the class note.
  7. S-36: the texts of steps 1 to 5 were exported to `data/reports/translation_review.csv` and given an
     AI-assisted (Gemini) review; its corrections are applied (22 strings, 11 safe-word patterns).
  - Done 2026-11-25 (no corrections reported; documents now say "native-speaker reviewed", D-140).
    Before that: a fluent teammate was to read the Hindi and Punjabi dashboard pages, the PDFs in
    `data/reports/` and the review sheet, and report corrections or "approved"; until then the
    documents said "AI-assisted review; native-speaker check pending".
  6. Assistant (F17): the refusal and fallback texts and the word lists that recognise
     drinking and medical questions in `backend/genai/assistant.py` (`_DRINKING`,
     `_MEDICAL`), and the Hindi and Punjabi questions in
     `data/labelled/assistant_questions.json`.
  7. Anomaly explanations (F18): run `python -m backend.genai.anomaly_explainer --db
     data/synthetic/demo.sqlite --template-only --lang all` and read the Hindi and Punjabi
     sentences (e.g. "ਉੱਚਾ ਭਰੋਸੇ ਨਾਲ" should probably be "ਉੱਚੇ ਭਰੋਸੇ ਨਾਲ"). Check the
     template texts and the word lists (`TEMPLATE`, `CAUSE_WORDS`, `UNCERTAIN_WORDS`) in
     `backend/genai/anomaly_explainer.py`.
  8. Forecasts (F14): the early-warning sentences in `backend/alerts/messages.py` and the
     forecast lines in `backend/reports/texts.py` (e.g. "1 ਘੰਟਿਆਂ" should be singular after
     1).
  9. Document search (F19): `NOT_COVERED` in `backend/genai/assistant.py`, and the Hindi and
     Punjabi questions in `data/labelled/guidance_questions.json`.
  10. Reports corrections as text in the chat; the coding assistant applies them and re-runs the tests.
- **HT-34 done (S-42, S-46):** G1 measured on Gemini; the third run answered all 102 reports (91 % on the
  first try). Results in `docs/evaluation.md`.
- **HT-27 One logging session for the detector evaluation (F11; one day, mostly waiting).**
  The team cannot keep the node running for days (2026-11-13), so one session replaces the 3 days.
  1. After the calibration sitting, put the probes in ordinary water and leave the node logging for
     at least 6 hours: that gives one 4-hour window after a 2-hour baseline. 10 hours gives two. The laptop is not needed meanwhile: the node keeps every
     reading on its SD card and uploads by itself when it has Wi-Fi. It needs USB power, and Wi-Fi at
     start-up for the clock.
  2. During it, do the HT-21 Wi-Fi outage test (hotspot off for 30 minutes, then on).
  3. Write down anything you do to the water or the probes (time, what).
  4. Afterwards, run `python -m backend.ingest.worker --once` and tell the coding assistant. The coding assistant then
     runs `python -m scripts.evaluate_detectors --window-hours 4 --baseline-hours 2 --repeats 10
     --write` (S-37): injected events on the real readings, and the table says which windows were
     used. The production setting (24 h against the previous 24 h) needs two days of data and stays
     unmeasured on real data.
- **HT-37 Publish the free cloud link (F24, P-30; about 20 minutes).** Follow `docs/deploy_cloud.md`:
  sign in at share.streamlit.io with GitHub, create the app (main file `cloud/streamlit_app.py`, Python
  3.11), paste the secrets yourselves, deploy, make it public, stop the laptop's bot. Tell the coding assistant
  the link (it is not a secret) and what each page shows.
- **HT-35 Translation ratings (F23, §8.9 "Native speaker rates 20 Hindi and 20 Punjabi outputs (1 to 5)";
  about 1 hour per language).** Made by `python -m scripts.make_rating_sheets --yes` (S-46).
  1. Open `data/labelled/translation_ratings.csv` in Excel. The guide is in
     `data/labelled/ratings_and_survey_HOWTO.txt`.
  2. A native speaker of each language rates each AI-written report 1 to 5, marks "Meaning wrong?"
     yes/no against the English reference, and adds initials.
  3. Save and tell the coding assistant "ratings done"; it runs `python -m scripts.score_human_ratings --write`.
- **HT-36 Readability survey (F23, §8.9 "Short survey of 5 to 10 non-technical people vs a plain
  template"; about 2 hours including finding people).**
  1. Print `data/reports/readability_survey_<language>_form1.pdf` and `..._form2.pdf`.
  2. Give each person (not the team; family, neighbours, campus staff) one form in the language
     they read best, alternating form 1 and form 2. Do not say which report is AI-written.
  3. Type the answers into `data/labelled/readability_responses.csv` (P1, P2, ...; no names).
  4. Tell the coding assistant "survey done"; it scores both sheets into `docs/evaluation.md`.
- **HT-33 Groundedness check (F19, §8.5; about 1 hour).** The answers are in (S-39).
  1. Open `data/labelled/groundedness_sheet.csv` (Excel). For each of the 44 rows, compare the answer with the
     retrieved passages and fill in grounded (yes/partly/no), right source (yes/no) and your name.
  2. Look closely at no05 (boiling and TDS): the right answer is "not covered", and the answer adds general
     TDS facts.
  3. Report the counts; the coding assistant adds them to `docs/evaluation.md`, and F19 can then be IMPLEMENTED.
- **HT-30 Forecasting on this node's data: not possible within the project (team, 2026-11-13).**
  A first PRELIMINARY model needs about a week of unbroken logging, a full one 21 days. F14 stays
  PROTOTYPE: evaluated on public Indian river data (`docs/evaluation.md`) and demonstrated on the
  labelled synthetic demo.
- **HT-25 DONE (team, 2026-11-25):** bot token, test group ID and three admin IDs are in `.env`
  (names checked with `scripts/check_setup.py`; the token answered the chat-ID helper). Steps kept
  for reference:
  1. In Telegram, open @BotFather, send /newbot and follow the steps. Put the token in `.env` as
     `TELEGRAM_TOKEN=` (never in chat).
  2. Create a private group (e.g. "JAL-DRISHTI test"), add the bot and all team members.
  3. Each member sends any message to the bot, and one member writes in the group. Then run
     `python -m scripts.telegram_chat_ids` and copy the IDs into `.env`: the group's
     (negative) ID as `TELEGRAM_TEST_GROUP_ID`, the members' IDs, comma-separated, as
     `TELEGRAM_ADMIN_CHAT_IDS`.
  4. Tell the coding assistant "HT-25 done" (no IDs or token needed in chat).
- **HT-26 F10 live checks in the test group (after HT-25; about 1 hour, mostly waiting).**
  0. DONE (team, 2026-11-25: all checks done, no problems reported). No hardware needed (S-41): rebuild the demo (`python -m scripts.make_demo_data --days 30
     --with-forecasts`, about 2 minutes) and start `python -m bot.main --demo`. Each member does step 1
     below in a private chat; every reply must start with the SYNTHETIC banner. Post screenshots of
     anything wrong in the group. Then stop the bot (Ctrl+C).
  Start the ingestion worker and `python -m bot.main` (test mode stays on).
  1. In a private chat with the bot, try /start, /subscribe (each language once), /status,
     /report, /trend, /language, /severity, /help, /stop. Admins: /stats, /mute on and off,
     /broadcast hello.
  2. DONE (team, 2026-11-30, with vinegar in tap water instead of the buffer, which the team does not
     have): pH fell to about 4.5, the first two readings were flagged as sudden jumps, and a
     "[CRITICAL]" alert went to the test group at 16:05 (2 of the 3 language messages delivered; one
     failed while the laptop's hotspot connection dropped). Original step: put the pH probe in the
     pH 4.01 buffer for 5 minutes. Within about 3 minutes a "[CRITICAL]" message should reach the
     test group, once in each language.
  3. Rinse and put the probe back in normal water. About 30 minutes later a "[INFO] Back to
     normal" message should arrive, once per language, and nothing in between (cooldown).
  4. Report: did each step happen, how do the messages look on a phone, and any wording issues.
     Then the team decides when to switch `test_mode` off (the coding assistant changes it only on
     your instruction).
- **HT-17 Verify the DO-saturation table (F06; about 10 minutes; no hardware).** In APHA Standard Methods,
  section 4500-O, find the table of oxygen solubility in fresh water at 1 atm (library or mentor).
  Compare these values (mg/L) used in `tests/test_chemistry.py`: 0 C 14.621, 5 C 12.770, 10 C 11.288,
  15 C 10.084, 20 C 9.092, 25 C 8.263, 30 C 7.559, 35 C 6.950, 40 C 6.412. Also compare the five
  Benson-Krause coefficients in blueprint §5.3 with the source (§13.2 asks for this). Report
  "all match" or the differences, and the edition you used.
- **Report wording (P-14, P-15):** describe the WQI as reduced-parameter, show the |Vi - Videal|
  fix and Si = acceptable limit, and explain with the example (pH 6.40 + TDS 920 → WQI 42.4 "Good"
  while the verdict is EXCEEDED) why the verdict always comes first.
- **Report wording (P-23):** the runoff signature (§7.3) is reported with low confidence because
  the system has no rainfall data; say so next to the signature table.
- **Report wording (P-22):** show the class table of architecture.md §5.12 and say the class is
  advisory and dashboard-only; "Safe" means within the acceptable limits for pH, TDS and
  turbidity only.
- **Report wording (P-20):** where the report says "temperature 0-0.3", add: current Claude
  models do not accept a temperature setting, so none is sent; consistent, faithful wording is
  enforced by the fixed prompt and the validator (Gemini still uses 0.2).
- **Report wording (P-11):** wherever the project report says EC = TDS / 0.65, change it to the single
  factor 0.5 and add the one-line reason (it matches the TDS formula and the NaCl standard).
- **HT-16 Tune QC thresholds (F05, after F01 has logged at least a few days).** Nothing to do now.
  Once real logs exist, the coding assistant will report the flag rates per check, and the team decides which
  PROVISIONAL values in `config/thresholds.yaml` to change. The same applies to the `alerts:`,
  `anomaly:` and `attribution:` values once HT-26 and HT-27 have produced real alerts and events.
- **Housekeeping (team, when convenient):**
  - Move the service-account key from the OneDrive Desktop (synced to the cloud) to a non-synced
    folder, and update `GOOGLE_APPLICATION_CREDENTIALS` in `.env`.
  - Because the key's contents were pasted into the chat in S-11, rotating it is advised. The
    team decided not to; the decision is theirs and is recorded.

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
| 2026-10-30 | S-04 | F02: security rules + emulator tests, ingestion worker, SQLite store (all tables + readings_raw); P-2..P-4 approved; PROTOTYPE until live deploy |
| 2026-10-30 | S-05 | F04: calibration maths (pH + Nernst, TDS, turbidity), metrics, history, apply, calibrate CLI; P-5, P-6 approved; PROTOTYPE until real calibration |
| 2026-10-30 | S-06 | F05: QC checks, per-sensor flag bits (schema 1.1.0), thresholds.yaml, pipeline raw -> calibrate -> QC -> readings_clean; P-7..P-10 approved |
| 2026-10-30 | S-07 | F06: EC, salinity, Benson-Krause DO saturation with basis/limitation, in the pipeline; single EC<->TDS factor 0.5 (P-11); PROTOTYPE until HT-17 |
| 2026-10-30 | S-08 | F07: IS 10500 engine (inclusive limits, P-13 flag rules, worst-of + NOT_ASSESSABLE), 44-item not-assessed list (P-12), compliance table, verdict sentences; PROTOTYPE until HT-18 |
| 2026-10-30 | S-09 | F08: reduced-parameter WQI with P-14 fixes (abs, Si = acceptable, >= 2 params, gap-free classes), strict flags (P-15), wqi table, 24 h average; deterministic core complete |
| 2026-10-30 | S-10 | F01: unified firmware (millis() scheduler, SD store-and-forward with sync pointer, NTP + back-fill (P-17), FirebaseClient (P-16), relative turbidity (P-18)); builds; 21/21 host tests in CI; PROTOTYPE until flashed and HT-21 |
| 2026-10-30 | S-11 | Live Firebase: legacy snapshot exported to data/raw/legacy; public rules replaced by the repo rules (verified: anonymous access denied); device account tagged jd-node-01; ingestion worker runs against the live project |
| 2026-10-31 | S-12 | F01 on hardware: CH340 driver, old firmware backed up (outside repo), firmware flashed and logging to SD; diagnostic log lines; upload_speed 115200; Wi-Fi and pH power pending |
| 2026-10-31 | S-13 | First real data end to end: board on 2.4 GHz hotspot → Firebase (rules) → ingestion → calibration/QC/chemistry/IS 10500/WQI; F02 IMPLEMENTED; HT-20 done |
| 2026-10-31 | S-14 | F09: Streamlit dashboard (Live, Trends, Compliance + Calibration, Data & export), structured-result builder, synthetic demo dataset; Must pages verified on real data |
| 2026-10-31 | S-15 | F16: LLMClient (Claude, Gemini; official libraries P-19), G1 reports in EN/HI/PA with the §8.2 prompt, mandatory validator, one retry, fixed templates, llm_log; 97 tests with simulated LLM answers; PROTOTYPE until the first real run (HT-24, P-20) |
| 2026-10-31 | S-16 | P-20 approved: no temperature sent to Claude 5 models (config null); Gemini keeps 0.2 |
| 2026-10-31 | S-17 | F10: alert engine (§9.3 rules, cooldown, hysteresis, recovery, quiet mode), AlertChannel with Telegram and SMS stub, bot commands (§9.2), EN/HI/PA messages, /trend chart (P-21 matplotlib); test mode on; 72 tests; PROTOTYPE until HT-25/26 |
| 2026-10-31 | S-18 | F13 rule-based class (P-22: verdict + WQI), label generator; dashboard Analytics (class after verdict) and Alerts (F10 history) pages; F13 rule-based IMPLEMENTED |
| 2026-10-31 | S-19 | F11 detectors (EWMA, CUSUM, PELT, Isolation Forest, drift) and F12 §7.3 attribution (P-23), events table, anomaly/drift alerts, dashboard overlay and table, injection harness, docs/evaluation.md; F11 PROTOTYPE, F12 IMPLEMENTED |
| 2026-10-31 | S-20 | F22 PDF reports EN/HI/PA (§10.2 sections; ReportLab + HarfBuzz shaping, P-24; Noto fonts), numbers tested against the structured result; /report PDF, daily-summary PDF, weekly PDF job; PROTOTYPE until HT-23/HT-26 |
| 2026-10-31 | S-21 | F17 assistant: tool calling in LLMClient (turns), seven validated §8.3 tools, verdict first, medical refusal, answer checks, limits; Telegram /ask and dashboard chat; 21-question tool-call set and paid-run harness; PROTOTYPE until HT-24/HT-28 |
| 2026-10-31 | S-22 | F20 sensor-health assistant: deterministic diagnosis, draft knowledge base (HT-29), LLM ordering of knowledge-base checks only (validated, KB-order fallback), maintenance_log table (P-25, schema 2), checklists with admin MAINTENANCE alerts, dashboard Admin maintenance section; F09 PDF button (F22); PROTOTYPE |
| 2026-11-01 | S-23 | F18 anomaly explainer (G3): event + nearby readings + flags + rule cause -> checked 1-2 sentence explanation in EN/HI/PA (cause kept, uncertainty said, numbers from input), template fallback; in anomaly and drift alerts, dashboard Analytics and a command line; PROTOTYPE |
| 2026-11-01 | S-24 | F14 forecasting pipeline: PyTorch CPU LSTM + persistence, moving average, Holt-Winters; MAE/RMSE per model and horizon; versioned models; hourly forecasts and weekly retraining in the worker; synthetic models kept from real data; no real results yet (HT-30); PROTOTYPE |
| 2026-11-01 | S-25 | F14 outputs: WARNING-only early alert (skilled models only, D-120), assistant get_forecast, forecasts in the structured result, G1 input and PDF, forecast vs actual on Trends; PROTOTYPE until HT-30 |
| 2026-11-01 | S-26 | Fetched the F19 source documents and public datasets into data/public (git-ignored), with a checksum manifest and a fetch script; checks raised as HT-31 |
| 2026-11-01 | S-27 | F19 document search: pypdf (P-26), multilingual embeddings, ChromaDB, re-ranking, citation check and fixed refusal; hit rate 79 % measured; draft notes; groundedness sheet; PROTOTYPE until HT-24/HT-31/HT-32/HT-33 |
| 2026-11-02 | S-28 | Handover: F14 evaluated on public Indian river data, Holt-Winters fitting bug fixed, official CPCB table, documents approved and optional features dropped by the team, final checklist, demo script, README |
| 2026-11-02 | S-29 | Fresh-clone check passed; Gemini free-tier model configured (not yet run with a real key); dashboard reads .env in demo mode too |
| 2026-11-02 | S-30 | First real AI runs on Gemini, synthetic data: reports and assistant with tools work; not a measured pass rate |
| 2026-11-02 | S-31 | F09 redesigned for the evaluation: twelve pages, design system, three languages, Overview and new Forecasting, Reports and Document pages; no calculation changed |
| 2026-11-13 | S-32 | F19 citations: "pH" recognised as a heading, multi-page passages cite both pages; hit rate 29/36 kept, refusals 7/8 (was 6/8) |
| 2026-11-13 | S-33 | Hindi and Punjabi dashboard labels corrected from the team's review (13 strings per language); HT-23 stays open |
| 2026-11-13 | S-34 | Pilot location named (HT-22 closed); HT-23 dashboard step reported done by the team |
| 2026-11-14 | S-35 | Human tasks re-planned for no lab access and no multi-day logging: bought TDS standard, one logging session; HT-13 and HT-30 not possible |
| 2026-11-14 | S-36 | AI-assisted (Gemini) review of PDF, alert, bot and explainer texts applied; WQI class and period in the report language; 11 safe-word patterns; HT-23 native-speaker check still open |
| 2026-11-14 | S-37 | Detector evaluation can use one logging session: shorter windows and repeated injections, labelled in the output |
| 2026-11-14 | S-38 | Fresh-clone check repeated on 714953c: README only, 1012 passed, demo and dashboard ok |
| 2026-11-14 | S-39 | AI evaluations on Gemini: assistant tool calls 21/21; groundedness answers written for the team's grading; evaluation now names the real model |
| 2026-11-14 | S-40 | G1 report evaluation script (§8.9 number consistency and verdict fidelity); run awaits approval (HT-34) |
| 2026-11-24 | S-41 | Hindi and Punjabi outputs without English words (backend/terms.py); demo replays the alert engine (45 messages recorded, none sent); assistant drinking answers start with a fixed facts block; lab-confirmation line removed (D-145); bot --demo |
| 2026-11-25 | S-42 | G1 evaluated on Gemini: first run 51 % (a format slip: `limitations` as a list); prompt fixed; second run 39/40 first try (98 %), verdict fidelity 100 %; 62 reports unanswered (free-tier limit) |
| 2026-11-25 | S-43 | Alert note reworded at the team's request (P-28): "not a substitute for laboratory testing" instead of "confirm with laboratory testing" |
| 2026-11-25 | S-43 | HT-25 done by the team: Telegram token, test group and admin IDs set |
| 2026-11-25 | S-44 | Team checked every bot command live in the test group on the SYNTHETIC demo (HT-26 step 0): no problems reported |
| 2026-11-25 | S-45 | HT-23 done: Hindi and Punjabi native-speaker reviewed by the team (no corrections); F16 and F22 IMPLEMENTED |
| 2026-11-25 | S-46 | G1 third run, all 102 answered: 91 % first try (aim 95 %; failures were Hindi/Punjabi written in English), verdict fidelity 100 %. §8.9 human evaluations prepared: translation-rating sheet (20 hi + 20 pa AI-written reports), blind A/B readability survey forms in 3 languages, scoring script (HT-35, HT-36) |
| 2026-11-30 | S-47 | Hardware day started: live data on the dashboard; worker fix (scheduled polls failed after the first, SQLite thread error); first real CRITICAL alert to the test group (vinegar test, HT-26 step 2) |
| 2026-12-01 | S-48 | Free cloud link (P-30): Streamlit Community Cloud entry point, cloud collector and bot thread, packed SYNTHETIC demo, slim fully pinned requirements; checked locally as the cloud runs it (HT-37 to publish) |
| 2026-12-03 | S-50 | P-31: `scripts/make_cloud_secrets.py` builds the Streamlit Secrets block from .env and the key file (git-ignored output, names-only printing); checked locally: the cloud entry point fetched all 104 readings with it |
| 2026-12-05 | S-51 | P-33: "Co-Authored-By" line removed from all 54 commit messages (history rewritten, files unchanged, force-pushed); team correction: the 30 Nov acid test used lemon juice, not vinegar |
| 2026-12-06 | S-52 | README rewritten for visitors: live-app link, architecture diagram, dashboard and Telegram screenshots, node photo (EXIF removed), real lemon-juice test chart, results, team |
| 2026-12-06 | S-53 | README reorganised around the software: at-a-glance table, verdict invariant from the schema, AI safety flow (Mermaid), repository layout, testing and CI; hardware moved to a short section |
| 2026-12-06 | S-54 | Assistant's product name removed from tracked files ("the coding assistant"); rules moved to docs/project_rules.md and referenced as "project rules §n"; instruction file and report prompt untracked |
