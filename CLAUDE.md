# CLAUDE.md — JAL-DRISHTI (CPG 109, TIET Patiala)

> Read this whole file at the start of every session, before doing anything else.
> It defines how you work in this repository and overrides your defaults.
> If this file and the blueprint ever conflict, stop and raise it as a proposal (Section 3).

---

## 0. Pre-actions before starting the software

> The hardware and the Firebase project are already built. These are the only things the team must finish before F00. Prerequisites that matter only for a later feature (for example the Telegram bot or lab materials) are listed under that feature in Section 10 as "Team prerequisites".
> **Claude Code:** while building F00, check the items you can verify (tool versions, files present) and report what is missing. Before starting any feature, remind the team of its open "Team prerequisites". Never mark a team item done yourself.

### 0.1 Tools on the laptop the ESP32 plugs into
- [ ] Git (`git --version`) and a GitHub repository for the project (CI runs there).
- [ ] Python 3.11 (`python --version`, or `py -3.11 --version` on Windows).
- [ ] PlatformIO Core CLI (`pip install platformio`, then `pio --version`), used to build and flash the firmware from the command line.
- [ ] The ESP32 shows up as a serial port (a COM port on Windows, `/dev/ttyUSB*` or `/dev/cu.*` on Linux / macOS). On Windows, flash from native Windows, not WSL, which cannot see USB serial ports without extra setup.
- [ ] Node.js LTS, Firebase CLI (`npm install -g firebase-tools`, then `firebase login`) and Java JDK 11 or newer, for the Realtime Database emulator used in security-rules tests.

### 0.2 Existing code and data
- [ ] The current SD-logging sketch, the Firebase sketch and any existing `water_data.csv` copied into one folder. F00 imports them unchanged into `firmware/legacy/` and `data/raw/legacy/`. Keep the originals.

### 0.3 Firebase details for the new code
- [ ] Project ID, database URL, Web API key and the device's current sign-in details, ready for the firmware config.
- [ ] Service-account private key (JSON) from Project settings → Service accounts, for the backend, stored **outside** the repository folder.

### 0.4 Right after F00 creates the templates
- [ ] Copy `.env.example` to `.env` and `config.example.h` to `config.h`, and fill in the real values yourselves.
- [ ] Run `python scripts/check_setup.py`. It reports which variables and tools are present or missing, never their values.

---

## 1. Project context

- **What we are building:** JAL-DRISHTI, an intelligent water-pollution monitoring system for Indian freshwater sources. An ESP32 node measures pH, TDS, relative turbidity and temperature (DS18B20), buffers every reading to an SD card and uploads to Firebase Realtime Database. The software turns those readings into calibrated values, quality flags, derived chemistry, an IS 10500:2012 compliance verdict, a Water Quality Index, ML analytics, GenAI explanations, Telegram alerts, a Streamlit dashboard and multilingual (English, Hindi, Punjabi) PDF reports.
- **Who:** BE final-year capstone team, Computer Engineering, Thapar Institute of Engineering and Technology, Patiala. Mentor: Dr. Rajesh Kumar (CSED).
- **Source of truth:** `docs/blueprint/JAL-DRISHTI_Software_Blueprint.pdf` (called "the blueprint" below). Every module, formula, threshold, table, interface and library choice comes from it. Cite the section (for example "§5.2") whenever you implement something from it.
- **Hardware is frozen.** No wiring, sensor or board changes, ever. Only firmware may change. Pins: pH GPIO33, TDS GPIO35, turbidity GPIO32, DS18B20 GPIO13, SD card on SPI with CS GPIO5.
- **This is an academic project that will be examined in a viva.** Code must be readable and explainable by students. Prefer clear, well-commented code over clever code.
- **The team owns the schedule.** There is no fixed timeline in this file. The team tells you which feature to build next.

---

## 2. The golden rule

**Deterministic code makes every number and every safety verdict. ML and GenAI only detect, predict, explain and communicate.**

- Unit conversion, calibration, derived chemistry, IS 10500 compliance and the WQI are plain, tested code.
- No ML output and no LLM output may change, override, soften or strengthen the IS 10500 verdict.
- Only pH, TDS, turbidity and temperature are measured. Everything else is either derived with a stated formula or reported as "requires laboratory testing". **Never invent a measurement.**
- The structured result (JSON, validated by a Pydantic schema) is the single source of truth. Every number in every output (dashboard, Telegram, PDF, GenAI text) must trace back to it.

---

## 3. Scope boundary — CONSULT FIRST, THEN ACT

The **approved context** is: this file + the blueprint + decisions marked `APPROVED` or `IN-SCOPE` in `decisions.md`.

### 3.1 What counts as "out of context" (you must consult before acting)

Any of the following:

- Using a library, framework, service, API, model or tool that is not named in blueprint §2.1, not listed in Section 6 of this file, and not approved in `decisions.md`.
- Changing any formula, constant, limit, threshold, schema, file format, record format, folder layout or interface defined in the blueprint.
- Adding a feature that is not in the Section 10 catalogue, or dropping / cutting down a feature that is in it.
- Anything that costs money, creates an external account, or sends project data to a third party not already named in the blueprint.
- Any hardware or wiring change (hardware is frozen — decline and explain instead).
- Deleting or overwriting anything in `data/raw/`, dropping database tables, rewriting git history, force-pushing.
- Touching secrets or credential files in any way.
- Modifying or reversing a decision already logged in `decisions.md`.
- Any workaround when the blueprint's approach does not work.
- Anything listed in Section 9 (known blueprint issues).

**If you are unsure whether something is in scope, treat it as out of scope and ask.**

**Build order:** the team chooses which feature to build next. If the features it depends on (Section 10, "Depends on") are not built yet, say so and suggest what to build first, or offer to use clearly labelled synthetic data / stubs, then follow the team's choice.

### 3.2 The consult procedure

1. **Stop** before writing any code for the out-of-context item.
2. **Post a proposal in chat** using exactly this template:

   ```
   PROPOSAL P-<n>: <short title>
   Blueprint reference: §x.y  (or "not covered by blueprint")
   What I want to do:
   Why (what is wrong with or missing from the current approach):
   Options considered:
     A) ...
     B) ...
     C) Keep the blueprint approach as is
   My recommendation and its trade-offs:
   Impact: files/modules affected, cost, reversibility, effect on the report
   ```

3. **Wait for explicit approval** from the team (for example "approved", "yes, go with B"). Silence, "ok continue", or a reply about something else is **not** approval. While waiting, you may continue with other work that is fully in scope; do not proceed with the proposal itself.
4. **Log the outcome** in `decisions.md` (type `APPROVED`, `REJECTED` or `DEFERRED`, with who approved and when) before or together with the code change.
5. If rejected, follow the blueprint approach or the team's instruction.

### 3.3 What you may decide yourself (then log it)

Implementation details that sit fully inside the blueprint: function, class and file names within the §12.1 layout; internal helpers; test cases; refactors confined to one module; standard-library usage; pinning versions of libraries already in the approved stack. Log every non-trivial one in `decisions.md` as type `IN-SCOPE`.

---

## 4. Documentation protocol — MANDATORY FOR EVERY STEP

A **step** is one unit of work the team asks for (usually one feature, or part of one). Steps are numbered in the order they happen: `S-00, S-01, ...`.

Two files live at the repository root: `architecture.md` and `decisions.md`.
**A step is not done until both are updated.** Create both files in the very first step (F00), before any other code.

### 4.1 `architecture.md` — the system as it exists right now

- Describes what is actually built, not intentions. Mark every feature from Section 10 with one status: `IMPLEMENTED` / `PROTOTYPE` / `PLANNED` / `FUTURE WORK` (these match the labels used in the project report).
- Update the affected sections in place after every step, and append a line to "Change history".
- Never write secret values; name environment variables only.

Required sections:

1. Overview and the golden rule
2. System diagram (Mermaid or ASCII): firmware → SD / Firebase → backend pipeline (ingest → calibrate → QC → chemistry → compliance → WQI → analytics) → structured result → GenAI / Telegram / dashboard / PDF
3. Repository layout (as it actually is)
4. Feature status table: every F-ID from Section 10 with its current status
5. Modules — one subsection per module, each containing:
   - Purpose and status
   - Inputs and outputs
   - Key files
   - Formulas and constants, each with its source (blueprint § or standard)
   - Config files used
   - Tests (file names and what they verify)
   - Known limitations
   - **Viva notes:** 3–5 plain-language lines on how it works and why it is designed this way
6. Data model: Firebase paths, SQL tables, SD record format, `quality_flag` bits, structured-result schema and its version
7. Interfaces: `LLMClient`, `AlertChannel`, storage
8. Configuration and secrets (names only)
9. Data sources and labelling (real / public / synthetic, where each lives)
10. How to run: setup, tests, firmware build and flash, backend, bot, dashboard
11. Open issues, pending HUMAN TASKS, and pre-setup (Section 0) status
12. Change history (date, step, one-line summary)

### 4.2 `decisions.md` — append-only log of every step and every decision

- **Never edit or delete past entries.** To change a decision, add a new entry that says `Supersedes D-xxx`.
- **Every step gets a step record. Every decision inside that step gets a decision record.**
- Numbering is global and sequential: steps `S-00, S-01, ...`; decisions `D-001, D-002, ...`; proposals `P-1, P-2, ...`.
- Get today's date from the system (`date`), never guess it.

Template:

```
## Step S-<nn> — <title>   (<YYYY-MM-DD>)
Feature(s): F-xx (<name>)
Blueprint sections: §...
Goal:
What was done:
Files created / changed:
Tests run: <exact command> → <actual result, e.g. "42 passed, 0 failed">
HUMAN TASKS raised:
Status: DONE | PARTIAL (why) | BLOCKED (on what)

### D-<nnn> — <decision title>
Type: IN-SCOPE | APPROVED (P-<n>, approved by <name>, <date>) | REJECTED (P-<n>) | DEFERRED
Context:
Options considered:
Decision:
Rationale:
Consequences / follow-ups:
```

If a step involved no decisions, write: `No new decisions; implemented as specified in §x.y.`

---

## 5. How to run every session

1. Read `CLAUDE.md`, `architecture.md`, the last five entries of `decisions.md`, and the blueprint sections for the feature the team asked for.
2. Tell the team: which feature you are working on, its dependencies and whether they are met, any open "Team prerequisites" for it, the blueprint sections involved, and any out-of-context item you foresee (raise it as a proposal now, not mid-way).
3. Plan before coding. Use plan mode for anything larger than a single file.
4. Build in small increments. For deterministic modules (calibration, QC, chemistry, compliance, WQI, GenAI validator, alert cooldown and hysteresis), **write the tests first** with known inputs and expected outputs.
5. Test the feature exactly as Section 5.1 requires, and report the **actual** output. Never claim tests pass without running them.
6. Update `architecture.md` and `decisions.md`.
7. Commit locally with the message `S-<nn> F-xx: <summary>`. Push only when the team asks.
8. End the session with: what was done, test results, HUMAN TASKS for the team, features whose dependencies are now met (so the team can pick the next one), and a 3–5 bullet "what to understand for the viva" summary.

### 5.1 Testing rule — no feature is done until it is tested

After implementing **every** feature (and every part of a feature), before calling it done:

1. **Write tests for it.** Every feature gets automated tests in `tests/`, mirroring the module layout:
   - Deterministic code (calibration, QC, chemistry, compliance, WQI, alert rules, GenAI validator): unit tests with known inputs and expected outputs, written **before** the code.
   - Pipelines and integrations (ingestion, end-to-end processing, bot handlers, dashboard data functions): integration tests with sample data or clearly labelled synthetic data.
   - Firmware: it must build cleanly (`pio run`), and pure logic (TDS conversion, `quality_flag` bits, sync-pointer handling, timestamp back-fill) gets host-side unit tests (`pio test -e native`).
   - GenAI: tests use mocked LLM responses, including adversarial ones. Normal test runs make no paid API calls.
2. **Tests must run offline, without secrets.** Mock or emulate Firebase (Emulator Suite), Telegram and LLM APIs.
3. **Run the whole suite, not just the new tests**: `pytest`, `ruff check .`, and `pio run` / `pio test` if firmware changed. This catches anything the new feature broke in earlier features.
4. **If anything fails, fix it before moving on.** Never delete, skip, weaken or mark a test as expected-to-fail to make the suite pass; doing so requires a proposal (Section 3.2). If the failure is in an earlier feature, report it to the team.
5. **Physical checks that cannot be automated** (bench tests, flashing behaviour, readings in real water, how Telegram messages look on a phone) are written as a HUMAN TASK checklist. The feature stays `PARTIAL` until the team reports the results.
6. **Record the results.** The step record in `decisions.md` lists the exact commands and the numbers passed / failed / skipped; the module's "Tests" subsection in `architecture.md` lists what the tests cover.
7. **CI stays green.** Never commit a step with failing tests.

A feature is marked `IMPLEMENTED` only when its tests exist, the full suite passes, and any HUMAN TASK checks have been reported.

---

## 6. Approved stack and engineering standards

**Approved stack** (from blueprint §2.1, plus dev tooling approved by this file):

- Firmware: PlatformIO, Arduino framework on ESP32; WiFi, SD, OneWire, DallasTemperature, time.h (NTP), Preferences (NVS). Firebase client library: see Section 9, item 1.
- Backend: Python 3.11, FastAPI, APScheduler, pandas, NumPy, SciPy, Pydantic, python-dotenv.
- Storage: Firebase Realtime Database (ingestion), SQLite (processed store; Postgres only if deployed).
- ML: scikit-learn, ruptures, statsmodels, TensorFlow/Keras or PyTorch (pick one when you reach F14 and log it), SHAP, XGBoost (optional).
- GenAI: Claude API or Gemini API behind `LLMClient`; optional local Ollama client; sentence-transformers + ChromaDB for RAG.
- Alerts: python-telegram-bot. Dashboard: Streamlit + Plotly. Reports: ReportLab with Noto Sans Devanagari and Noto Sans Gurmukhi.
- Dev tooling: Git, pytest, GitHub Actions, ruff, black, pre-commit, a secrets scanner (gitleaks or similar), Firebase Emulator Suite for rules tests, Docker (optional).

**Standards:**

- Repository layout exactly as blueprint §12.1.
- Type hints everywhere; Pydantic models for records and the structured result.
- **No magic numbers.** IS 10500 limits in `config/limits_is10500.json` (versioned), thresholds in `config/thresholds.yaml`, areas in `config/areas.json`, calibration coefficients in the database. Every constant carries a comment citing its source.
- Units in variable names: `temp_c`, `tds_ppm`, `tds_mv`, `turb_rel`, `turb_ntu_est`.
- Timestamps stored as UTC epoch seconds; displayed in IST.
- Pipeline stages are pure functions where possible, so each can be tested alone.
- LLM temperature 0–0.3; model names, max tokens and timeouts come from config. Every LLM call is logged to `llm_log`.
- Each feature must remain useful on its own (blueprint §7 and §12.3), so the project stays credible whatever subset gets finished.

---

## 7. Secrets and safety

- **Never read, print, open, or commit** `.env`, the real firmware `config.h`, Firebase service-account JSON, Telegram bot tokens or LLM API keys. Create `.env.example` and `config.example.h` with placeholder names only. `.gitignore` must cover all secret files from F00.
- If something needs a secret to run, ask the team to place it in `.env` and run the command themselves or let you run it. Never ask them to paste a secret into the chat.
- The only exception to "never open `.env`": `scripts/check_setup.py` may load it to report which variable **names** are present or missing. It must never print, log or return any value.
- Firebase security rules must never be left in public test mode.
- **Ask before:** installing system-level packages; flashing the ESP32 (confirm the board is connected and which serial port); sending Telegram messages to anyone other than the team's test group; bulk paid API calls (for example the 100+ result GenAI evaluation — state the estimated number of calls first).
- Never delete files you did not create in the current step. Never modify `data/raw/`.

---

## 8. Honesty rules

- Never fabricate sensor data, calibration results, metrics, survey answers, ratings or citations.
- Synthetic data is allowed only for testing pipelines, for developing a feature before its upstream data exists, and for injecting events into real logs to test detectors. It lives in `data/synthetic/` or carries `source=synthetic`, and is never used for claimed accuracy.
- Public datasets (Kaggle potability, CPCB, India-WRIS) live in `data/public/` and are labelled "prototyping only".
- ML and forecasting results are always reported against baselines. Report negative results plainly ("the LSTM did not beat persistence at the 6-hour horizon").
- Turbidity is "relative turbidity" until a calibration curve is fitted; after that, "estimated NTU" with its valid range.
- TDS keeps its quality flag until a correction fit against reference solutions exists.
- Dissolved oxygen is shown only as theoretical saturation at the measured temperature. COD is FUTURE WORK unless laboratory COD data exists.
- Anything physical you cannot do yourself (bench tests, calibration with buffers, collecting samples, lab measurements, native-speaker review, user surveys, recording the demo) must be written as a **HUMAN TASK** with exact step-by-step instructions, added to `architecture.md` §11, and never marked done until the team reports the result.

---

## 9. Known blueprint issues — raise each as a PROPOSAL when you reach its feature

Do **not** silently fix these. When the team starts the feature in brackets, present the item as a proposal (Section 3.2) with the recommendation below, wait for approval, then log it.

1. **[F01] Firebase library.** Blueprint §2.1 names `Firebase_ESP_Client`; its author has marked it obsolete and recommends the newer `FirebaseClient` library. Recommendation: use `FirebaseClient`.
2. **[F01] Timestamps after a power cycle.** There is no battery-backed RTC (hardware frozen), so the §3.4 test "Power-cycle: time resumes" cannot pass without Wi-Fi at boot. Recommendation: store `boot_id` + `millis()` with every record, back-fill epoch timestamps after the first NTP sync, mark rows that never get a sync as `untimed`, and amend the acceptance test.
3. **[F06] EC conversion factor.** The §3.3 polynomial produces EC and multiplies by 0.5 to get TDS, but §5.3 computes EC = TDS / 0.65. Recommendation: define one conversion factor once in config and use it in both firmware and backend.
4. **[F08] WQI formula.** With §6.2 as written, the pH sub-index becomes negative below pH 7 (e.g. pH 6.4 gives −40), which makes acidic water look better. Recommendation: use |Vi − Videal|. Also decide whether Si is the acceptable or permissible limit (recommend acceptable, the common practice), and return "WQI not computable" when only one valid parameter is available (for example turbidity uncalibrated and TDS flagged).
5. **[F07] Not-assessed parameter list.** §6.1 lists "organic carbon", which appears to come from the Kaggle potability dataset rather than IS 10500. Recommendation: build the list from the IS 10500:2012 text, and have the team verify every limit against the standard.
6. **[F01 / F04] pH–TDS probe interference.** Analog TDS probes in the same container as a pH probe are a commonly reported cause of noisy readings. Recommendation: write a small test procedure (log pH with the TDS probe in the water, then out of it) as a HUMAN TASK, record the result, and agree any mitigation with the team (hardware stays frozen).

---

## 10. Feature catalogue — what will be implemented

This is the full scope. The team decides the order and the schedule. Priority follows blueprint §12.3: **Must** (core of the project), **Should**, **If time** (optional extras). Each feature lists its blueprint sections, what it includes, what it depends on, and when it counts as done. **Every "Done when" below is in addition to the testing rule in Section 5.1**, which applies to every feature without exception.

### Foundation

**F00 — Project setup** · Must · §12.1
- Includes: verification of the Section 0 items with a present/missing table; repo skeleton per §12.1; `.gitignore`, `.env.example`, `config.example.h`, `requirements.txt`, `platformio.ini`; pytest setup; GitHub Actions running tests + secrets scan; legacy sketches copied into `firmware/legacy/` and existing CSV logs into `data/raw/legacy/` (copy only, unchanged); `scripts/check_setup.py`; `architecture.md` and `decisions.md` created; blueprint confirmed at `docs/blueprint/`.
- Depends on: nothing.
- Done when: `pytest` runs, CI is green, both docs exist, pre-setup status is recorded in `architecture.md` §11.

**F01 — Unified firmware** · Must · §3
- Includes: one non-blocking sketch (millis() scheduler or FreeRTOS tasks); NTP time; `device_id` / `area_id` in NVS; store-and-forward to SD with a sync pointer; raw mV plus converted values; TDS polynomial with temperature compensation and an NVS correction factor; `quality_flag` bit field; Wi-Fi reconnect with back-off; task watchdog; SD re-mount; git-ignored credentials. Optional extras (If time): OTA updates, remote calibration command via a Firebase node.
- Depends on: F00.
- Proposals to raise: Section 9 items 1, 2, 6.
- Done when: it builds cleanly; the §3.4 acceptance-test checklist is written as a HUMAN TASK; the team reports results; results are logged. Remind the team to start continuous logging as soon as this works (raw mV means early data stays usable after later calibration).

**F02 — Cloud data layer** · Must · §4
- Includes: Firebase schema (§4.1); security rules plus emulator rules tests; ingestion worker (dedup by device_id + ts; late back-filled rows processed in order with window recomputation); SQLite processed store with all §4.2 tables.
- Depends on: F00 (F01 for real data; synthetic records allowed for development).
- Done when: a record flows firmware → Firebase → ingestion → SQLite with correct units; dedup and late-arrival tests pass; no public database access.

**F03 — Structured result schema** · Must · §2, §8.2
- Includes: versioned Pydantic schema for the per-reading / per-window result (readings, quality flags, derived values, compliance table, verdict, not-assessed list, WQI, events, forecasts), used by every output channel.
- Depends on: F00.
- Done when: schema, example JSON and validation tests exist; documented in `architecture.md` §6.

### Deterministic core

**F04 — Calibration service** · Must · §5.1
- Includes: per-device calibration tables and history; pH 2/3-point fit (current equation as initial value) with temperature compensation; TDS linear correction against reference solutions; turbidity curve to estimated NTU only if references exist; MAE / RMSE / R², repeatability and drift metrics; calibration scripts.
- Depends on: F02, F03.
- Team prerequisites: pH buffer solutions 4.01, 6.86 and 9.18; a handheld TDS/EC meter; distilled water, NaCl and lab-balance access for the 342 ppm NaCl standard and dilutions; for estimated NTU, access to a turbidimeter or formazin standards (request through the mentor at the Civil / Environmental Engineering lab).
- Team tasks: the buffer and standard measurements themselves.
- Done when: calibration maths is unit-tested; real calibration results are logged once the team supplies them.

**F05 — Quality-control pipeline** · Must · §5.2
- Includes: physical range checks, Hampel spike filter, flatline, rate of change, gap handling (short-gap interpolation only), cross-checks, daily sensor-health score; flagged rows kept but excluded from ML training and from triggering alerts on their own.
- Depends on: F04.
- Done when: each check is unit-tested with crafted series.

**F06 — Derived chemistry** · Must · §5.3
- Includes: EC from TDS, coarse salinity, DO saturation (Benson-Krause, labelled as theoretical maximum), temperature-compensated pH; each value carries its basis and limitation text.
- Depends on: F05.
- Proposals to raise: Section 9 item 3.
- Done when: unit tests pass, including Benson-Krause against a published DO-saturation table.

**F07 — IS 10500 compliance engine** · Must · §6.1
- Includes: ACCEPTABLE / PERMISSIBLE_ONLY / EXCEEDED per parameter from versioned `config/limits_is10500.json`; "cannot assess (relative scale)" for uncalibrated turbidity; overall verdict as worst-of; not-assessed list always attached.
- Depends on: F06.
- Proposals to raise: Section 9 item 5.
- Done when: unit tests pass, including the §6.1 worked example (pH 6.40, TDS 920, turbidity 6.5).

**F08 — Water Quality Index** · Must · §6.2
- Includes: reduced-parameter weighted-arithmetic WQI from available unflagged parameters, class label, rolling 24-hour average, clearly labelled as reduced-parameter. Optional: CCME WQI for comparison.
- Depends on: F07.
- Proposals to raise: Section 9 item 4.
- Done when: unit tests with hand-computed values pass.

### User-facing outputs

**F09 — Dashboard (Streamlit + Plotly)** · Must for Live, Trends, Compliance; Should for the rest · §10.1
- Includes: Live (gauges, verdict badge, WQI, last update, sensor health); Trends (IS 10500 limit lines, events overlay, forecast vs actual); Compliance (status table + "requires laboratory testing" list); Analytics; Assistant chat panel; Alerts history; Calibration page; Data export (CSV, PDF button, raw vs cleaned); Admin (thresholds, areas, subscribers, maintenance mode, model versions).
- Depends on: F07, F08 (later pages depend on the features they show).
- Done when: the Must pages show real processed data end to end.

**F10 — Telegram bot and alert engine** · Must · §9
- Includes: `AlertChannel` interface with Telegram channel and a disabled SMS stub; commands /start, /subscribe, /status, /report, /trend, /ask, /language, /severity, /stop, /help and admin /broadcast, /mute, /stats; consent and deletion on /stop; severity levels INFO / WARNING / CRITICAL / MAINTENANCE; two-reading confirmation, hysteresis, cooldown, escalation, recovery message, quiet mode; 429 back-off and 403 → blocked; `alerts_log`; fixed EN / HI / PA templates (used until F16 exists and as fallback afterwards). SMS adapter demo is If time.
- Depends on: F07 (F16 for GenAI-written messages, F17 for /ask, F22 for /report PDFs, F14 for forecast warnings).
- Team prerequisites: a bot created with @BotFather and its token in `.env`; a private test group with the bot and all team members (all alert testing happens there); team members' Telegram chat IDs for the admin list.
- Done when: a real sample produces the correct alert in the test group, cooldown and recovery behave as specified, delivery is logged.

### Analytics and ML

**F11 — Anomaly and change-point detection** · Should · §7.1
- Includes: rolling z-score / Hampel, EWMA chart, CUSUM, PELT (ruptures), multivariate Isolation Forest, drift detector; `events` table rows with type, time span, magnitude, parameters; synthetic event-injection harness (spikes, steps, drifts on real logs).
- Depends on: F05 and logged data.
- Done when: detection rate, false-alarm rate and delay are measured and written to `docs/evaluation.md`.

**F12 — Source attribution (rule-based)** · Should · §7.3
- Includes: the signature table relative to each device's baseline, producing a likely cause category with confidence, never a certain diagnosis.
- Depends on: F11.
- Done when: each rule is tested on crafted or injected events.

**F13 — Pollution classification** · Should (rule-based) / If time (ML) · §7.2
- Includes: deterministic Safe / Marginal / Polluted / Unsafe class from compliance + WQI (also the label generator); ML model (Random Forest or XGBoost) on pH, TDS, turbidity, temperature and rolling features, reduced-feature variant on public data for prototyping; stratified k-fold, confusion matrix, per-class metrics vs the rule baseline; feature importance and SHAP. ML class is advisory only.
- Depends on: F07, F08 (ML part needs labelled data).
- Done when: the rule-based class is tested; ML results, if built, are reported against the baseline, including negative results.

**F14 — LSTM forecasting** · If time · §7.4
- Includes: resampling, short-gap filling, scaling fitted on train split, sliding windows, hour-of-day features; 1–2 LSTM layers; chronological split; mandatory baselines (persistence, moving average, ARIMA or Holt-Winters); MAE / RMSE per model and horizon; weekly retraining job; versioned model files; `forecasts` table; forecast vs actual on the dashboard; forecast limit crossings raise WARNING only, never CRITICAL.
- Depends on: F05 and several weeks of continuous QC-passed data.
- Done when: results for every model and horizon are reported honestly; if data is insufficient, the pipeline and preliminary results are reported and the feature is labelled PROTOTYPE.

**F15 — COD proxy** · If time (conditional) · §7.5
- Includes: proxy regression trained on laboratory COD paired with sensor readings, shown as "COD proxy (experimental)" with RMSE and valid range, excluded from the verdict.
- Depends on: lab COD values for at least a few dozen samples. Without them, label FUTURE WORK and do not build.
- Team prerequisites: COD testing arranged through the mentor at the Civil / Environmental Engineering lab.
- Done when: the regression is tested on held-out lab samples with RMSE and valid range reported, and tests confirm the COD proxy never enters the compliance verdict.

### Generative AI

**F16 — LLM client and plain-language reports (G1)** · Must · §8.1, §8.2
- Includes: `LLMClient` protocol with Claude and Gemini implementations (optional local Ollama); config-driven model settings; `llm_log`; G1 prompt per §8.2 with fixed JSON output (headline, verdict_sentence, key_points, advice, limitations); native writing in English, Hindi and Punjabi; mandatory post-generation validator; one retry; fixed-template fallback.
- Depends on: F03, F07, F08.
- Team prerequisites: an LLM API key for the application (Claude or Gemini) in `.env`, with a monthly spending limit set.
- Done when: validator tests include adversarial cases (invented number, softened verdict, "safe" claim when verdict is not ACCEPTABLE, missing not-assessed mention) and the fallback path is tested.

**F17 — Conversational assistant with tool calling (G2)** · Should · §8.3
- Includes: whitelisted tools (get_latest, get_trend, check_compliance, get_events, get_forecast, get_sensor_health, search_guidelines) with argument validation; deterministic verdict first for "can I drink it?" questions; per-user rate limits and max tool calls; refusals for unrelated or medical-treatment questions; available on Telegram (/ask) and the dashboard.
- Depends on: F16 (tools return "not available" until their features exist).
- Done when: tool-call correctness is tested on a set of questions with known correct tools and arguments.

**F18 — Anomaly explainer (G3)** · Should (priority not stated in §12.3) · §8.4
- Includes: one or two sentence explanation per event, wording the rule-chosen cause category and mentioning uncertainty; same validator.
- Depends on: F16, F11, F12.
- Done when: tests with mocked LLM output confirm the explanation keeps the rule-chosen category, mentions uncertainty, and passes the validator; the fallback template is tested.

**F19 — Retrieval-augmented guidance (G4)** · Should · §8.5
- Includes: ingestion of team-supplied documents; 300–500 token chunks with ~50 overlap and source / clause metadata; multilingual sentence-transformer embeddings; ChromaDB; top-k retrieval; answers only from retrieved text with citations; low-confidence refusal; 30–50 question evaluation set.
- Depends on: F16.
- Team prerequisites: source documents collected into one folder: IS 10500:2012, WHO drinking-water guideline summaries, CPCB water-quality criteria.
- Done when: retrieval hit rate is measured and a groundedness sheet exists for the team's manual check.

**F20 — Sensor-health assistant (G5)** · Should (priority not stated in §12.3) · §8.6
- Includes: ordered troubleshooting checklist from QC flags, health scores, calibration age and a team-written failure knowledge base; maintenance log.
- Depends on: F16, F05.
- Done when: tests with crafted sensor-fault cases (for example TDS flatlined at zero) and mocked LLM output produce a checklist drawn only from the knowledge base, and entries are written to the maintenance log.

**F21 — Voice notes (G6)** · If time · §8.7
- Includes: Telegram voice-note transcription and spoken replies in Hindi / Punjabi.
- Depends on: F17. Build only after F16–F20 are stable. Any speech service is a new third-party service, so propose it first.
- Done when: tests with recorded sample voice notes and a mocked speech service pass; the team checks a few real Hindi and Punjabi voice notes as a HUMAN TASK.

### Reports

**F22 — PDF reports (EN / HI / PA)** · Should · §10.2
- Includes: ReportLab reports following the §10.2 structure; Noto Sans Devanagari and Gurmukhi fonts; numbers and tables from the structured result, only the summary paragraph from F16; daily / weekly reports sent to Telegram.
- Depends on: F07, F08 (F16 for the summary paragraph; template text until then).
- Done when: all three languages render correctly and every number matches the structured result.

### Quality and handover

**F23 — Testing and evaluation** · Must (ongoing) · §8.9, §11
- Includes: unit tests for every deterministic module; integration and offline tests; end-to-end test from a real sample to a Telegram alert; detector metrics; GenAI number-consistency and verdict-fidelity rates (ask before bulk API runs); RAG groundedness and tool-call accuracy; security rules test and secrets scan in CI. All numbers go to `docs/evaluation.md` — real results only.
- Team tasks: native-speaker ratings (20 Hindi + 20 Punjabi outputs) and a 5–10 person readability survey.
- Done when: every test level in blueprint §11 has real results recorded in `docs/evaluation.md`.

**F24 — Hardening and handover** · Must · §12.4, §13
- Includes: the §13.2 final checklist; every feature labelled implemented / prototype / future in `architecture.md` and the report; complete how-to-run docs; demo script for the video; deployment on a laptop or Raspberry Pi.
- Done when: the full test suite passes on a fresh clone following only the how-to-run docs, and every item on the §13.2 checklist is ticked.

---

## 11. Communication style

- Keep status updates short and in plain language; the team are students preparing for a viva.
- When you are blocked on a HUMAN TASK, say exactly what the team must do and what result you need back.
- When you finish a step, always include the "what to understand for the viva" bullets and the list of features that are now unblocked.
