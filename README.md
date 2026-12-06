<div align="center">

# JAL-DRISHTI

### Intelligent Water-Quality Monitoring System for Indian Freshwater Sources

[![Open the live app](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://jal-drishti-tiet.streamlit.app)
[![CI](https://github.com/Kashish101204/jal-drishti/actions/workflows/ci.yml/badge.svg)](https://github.com/Kashish101204/jal-drishti/actions/workflows/ci.yml)
![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![Tests](https://img.shields.io/badge/tests-1075%20passing-0a8ea0)
![Pydantic](https://img.shields.io/badge/Pydantic-typed%20schema-E92063?logo=pydantic&logoColor=white)
![Code style](https://img.shields.io/badge/code%20style-ruff%20%2B%20black-261230?logo=ruff&logoColor=white)
![Languages](https://img.shields.io/badge/UI-English%20%7C%20Hindi%20%7C%20Punjabi-0b2545)

**An end-to-end data and AI system: IoT readings stream into the cloud, a typed and fully tested Python
pipeline turns them into a verdict against India's drinking-water standard (IS 10500:2012), and a validated
LLM layer explains that verdict in English, Hindi and Punjabi across a Streamlit dashboard, a Telegram bot
and PDF reports.**

**Live app: [jal-drishti-tiet.streamlit.app](https://jal-drishti-tiet.streamlit.app)**

<img src="docs/images/dashboard_live.png" alt="Live Monitoring page of the dashboard showing the IS 10500 verdict EXCEEDED for pH 4.43, with gauges for pH, TDS, relative turbidity and temperature" width="900">

</div>

---

## At a glance

| | |
|---|---|
| **Codebase** | 20k+ lines of Python, 11k+ lines of tests (55 pytest modules), ESP32 firmware in C++ |
| **Quality** | 1075 automated tests; CI on every push runs pytest with the Firebase emulator, ruff, a gitleaks secret scan and the firmware build |
| **Interfaces** | Typed `Protocol`s for the LLM provider, alert channels, the reading source and the embedder |
| **Data contract** | One frozen Pydantic `StructuredResult` (schema 1.1.0) that every output reads |
| **AI** | Provider-agnostic LLM client (Gemini, Claude), a validator on every output, 7-tool assistant, cited document search |
| **Product** | 12-page dashboard, 13-command Telegram bot with automatic alerts, PDF reports, all in 3 languages |
| **Deployment** | Free public app on Streamlit Community Cloud with fully pinned dependencies |

## The core design rule

> **Deterministic, tested code decides every number and every safety verdict. AI only explains it.**

Calibration, quality control, chemistry, the IS 10500 compliance check and the Water Quality Index are plain,
unit-tested functions. Machine learning and the LLM sit downstream: they detect, explain and communicate, and
they can never change, soften or strengthen the verdict. The rule is enforced in the data model itself. The
validated record refuses to exist if its verdict does not match its own compliance table
([`backend/structured_result.py`](backend/structured_result.py)):

```python
# Every compliance number is exactly the number in the reading.
for row in self.compliance:
    field = READING_FIELD[row.parameter]
    reading_value = getattr(self.reading, field)
    if row.status != ParameterStatus.CANNOT_ASSESS and row.value != reading_value:
        raise ValueError(...)

# The verdict is the worst of the table; nothing downstream may soften it.
expected = overall_verdict(row.status for row in self.compliance)
if self.verdict != expected:
    raise ValueError(f"verdict {self.verdict} does not match the compliance table (expected {expected})")
```

## Architecture

<p align="center">
  <img src="docs/images/architecture.png" alt="Architecture: sensor node to Firebase to ingestion worker, then a deterministic pipeline (calibrate, quality control, chemistry, IS 10500 verdict, WQI, analytics) producing one structured result that feeds the dashboard, Telegram bot, PDF reports and generative AI" width="820">
</p>

- **Ingestion.** An APScheduler worker polls Firebase Realtime Database every 30 s. Writes are idempotent
  (deduplicated on device and timestamp), late back-filled rows are processed in order, and each scheduled job
  opens its own SQLite connection, so polling is safe across threads.
- **Deterministic pipeline.** Pure, individually tested stages: calibration, quality control (range, Hampel
  spike, flatline, rate-of-change checks as per-sensor bit flags), derived chemistry, IS 10500 compliance and
  the WQI. Every constant lives in a versioned config file, never in the code.
- **Analytics.** Hampel, EWMA, CUSUM, PELT (ruptures) and Isolation Forest (scikit-learn) against each device's
  own baseline, with rule-based likely causes reported with a confidence level.
- **Outputs.** The dashboard, the bot, the PDF generator and the LLM layer all render the same validated
  record, so a number is identical in every channel.

## The AI layer, built to be safe

Every AI-written report passes a deterministic validator before anyone sees it:

<p align="center">
  <img src="docs/images/ai_validation_flow.png" alt="AI validation flow: structured result, prompt in JSON mode, LLM (Gemini or Claude), validator; pass shows the text to the user, fail retries once with the errors, and a second failure falls back to a fixed template report" width="820">
</p>

- **Validator checks:** every number must appear in the input; the verdict keyword must be exact, with no other
  verdict named; no "safe" or "drinkable" claim (word lists in all three languages) unless the verdict is
  ACCEPTABLE; laboratory testing must be mentioned; and the script must match the language (Devanagari,
  Gurmukhi).
- **Provider-agnostic client:** one `LLMClient` protocol with Gemini and Claude implementations. Model, token
  limits and time-outs come from `config/llm.yaml`, and every call is logged with hashes, not text.
- **Tool-calling assistant:** the model may call only seven whitelisted tools (`get_latest`, `get_trend`,
  `check_compliance`, `get_events`, `get_forecast`, `get_sensor_health`, `search_guidelines`), with argument
  validation, per-user rate limits and a cap on tool calls. "Can I drink it?" questions get a facts block
  written by code first.
- **Retrieval (RAG):** IS 10500, WHO and CPCB documents are parsed with pypdf, chunked, embedded with
  `multilingual-e5-small` and stored in ChromaDB. Answers come only from the top passages above a similarity
  threshold, with document and page citations; anything else gets "not covered".

## See it working

<table>
  <tr>
    <td width="50%"><img src="docs/images/dashboard_charts.png" alt="Last-hour charts of pH, TDS, turbidity and temperature with IS 10500 limit lines"></td>
    <td width="50%"><img src="docs/images/assistant_punjabi.png" alt="AI assistant answering a question about the latest pH in Punjabi"></td>
  </tr>
  <tr>
    <td align="center"><sub>Last hour of real readings with IS 10500 limits; red points are flagged jumps</sub></td>
    <td align="center"><sub>Assistant answering in Punjabi from the <code>get_latest</code> tool</sub></td>
  </tr>
  <tr>
    <td colspan="2"><img src="docs/images/reports_cloud.png" alt="Reports page of the public cloud app previewing a daily report"></td>
  </tr>
  <tr>
    <td colspan="2" align="center"><sub>Daily water-quality report on the public cloud app</sub></td>
  </tr>
</table>

<table>
  <tr>
    <td align="center" width="50%"><img src="docs/images/telegram_alert_hindi.jpg" alt="Automatic CRITICAL alert in Hindi in the Telegram group" width="300"></td>
    <td align="center" width="50%"><img src="docs/images/telegram_can_i_drink.jpg" alt="Telegram bot answering Can I drink this water with the verdict and each reading against its limit" width="300"></td>
  </tr>
  <tr>
    <td align="center"><sub>Automatic <b>CRITICAL</b> alert in Hindi (real reading, 30 Nov 2026)</sub></td>
    <td align="center"><sub>"Can I drink this water?": the verdict comes from code, not the AI (synthetic demo)</sub></td>
  </tr>
</table>

## Results

Measured on fixed test sets and real readings; details in [docs/evaluation.md](docs/evaluation.md).

| What we measured | Result |
|---|---|
| AI reports that kept the verdict exactly | **102 / 102** |
| AI reports passing every check on the first try | 93 / 102 (91 %); all failures caught and retried or replaced |
| Assistant questions routed to the right tool with the right arguments | **21 / 21** |
| Document-search questions that found the right page | 29 / 36 (81 %); 7 / 8 out-of-scope questions refused |
| Automated tests | **1075 passing** |
| Live end-to-end test (30 Nov 2026) | Lemon juice dropped pH from 7.5 to 4.4; a CRITICAL Telegram alert went out at 16:05 after two confirming readings |

<p align="center">
  <img src="docs/images/lemon_test_ph.png" alt="Real pH readings on 30 Nov 2026 falling from about 7.5 to 4.4 after lemon juice was added, with flagged jumps and a CRITICAL alert at 16:05" width="780">
</p>

## Repository layout

```
backend/
  ingest/                        Firebase reader and the scheduled ingestion worker
  calibration/ qc/ chemistry/    deterministic pipeline stages
  compliance/ wqi/               IS 10500 verdict and Water Quality Index
  ml/                            anomaly detection, likely-cause rules, classification, forecasting (prototype)
  genai/                         LLM client, validator, report generator, assistant and tools, RAG
  alerts/                        alert rules and channels (Telegram, SMS stub)
  reports/                       multilingual PDF reports
  structured_result.py           the validated record every output reads
bot/                             Telegram bot (python-telegram-bot)
dashboard/                       Streamlit app: pages, charts, translations
cloud/                           Streamlit Community Cloud entry point and pinned requirements
config/                          versioned limits, thresholds, LLM settings, Firebase security rules
firmware/                        ESP32 firmware (PlatformIO, C++) with native unit tests
scripts/                         evaluation, demo-data, calibration and setup tools
tests/                           pytest suite
docs/                            design blueprint, evaluation, schema, guides
```

## Testing and CI

- **Unit tests** with hand-computed expected values for every deterministic stage, including the worked
  example from the design spec (pH 6.40, TDS 920 mg/L, turbidity 6.5 NTU → EXCEEDED).
- **Adversarial AI tests** with scripted model outputs: an invented number, a softened verdict, a false "safe"
  claim, a missing lab note, the wrong script. No test calls a paid API.
- **Integration tests** for the pipeline, ingestion (duplicate and late rows), bot handlers and every dashboard
  page in all three languages.
- **Security rules** tested on the Firebase Emulator; **gitleaks** scans every push for secrets.
- **Firmware** builds in CI, and its pure logic (TDS conversion, flag bits, sync pointer, timestamp back-fill)
  runs as native unit tests.

```
pytest            # whole suite (emulator tests skip without Java and the Firebase CLI)
ruff check .      # lint
```

## Tech stack

| Layer | Tools |
|---|---|
| Backend | Python 3.11, Pydantic, pandas, NumPy, SciPy, APScheduler, SQLite |
| Analytics | scikit-learn, ruptures, statsmodels |
| AI | Google Gemini, Anthropic Claude, sentence-transformers, ChromaDB, pypdf |
| Frontend | Streamlit, Plotly |
| Messaging and reports | python-telegram-bot, ReportLab with HarfBuzz text shaping |
| Cloud | Firebase Realtime Database (with tested security rules), Streamlit Community Cloud |
| Quality | pytest, ruff, black, gitleaks, GitHub Actions |
| Device | ESP32, C++ with the Arduino framework, PlatformIO |

## Run it yourself

### Quick start (Windows; on Linux or macOS use `source .venv/bin/activate`)

Needs Python 3.11. No keys or hardware are needed for any of this.

```
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
pytest                                   # the emulator tests skip without Java and the Firebase CLI
ruff check .

python -m scripts.fetch_public_sources   # documents and public data (git-ignored); rerun if a download fails
python -m backend.genai.rag.index        # search index; first run downloads about 470 MB
python -m scripts.make_demo_data --days 30 --with-forecasts   # SYNTHETIC demo data (about 2 minutes)
streamlit run dashboard/app.py           # opens http://localhost:8501; in the sidebar, choose "Synthetic demo"
```

Optional measurements: `python -m scripts.evaluate_rag` and `python -m scripts.evaluate_forecast_public`.

### With real services

Copy `.env.example` to `.env` and `firmware/include/config.example.h` to `config.h`, and fill in the values
yourselves (never commit them, or paste them anywhere). Then see `architecture.md` section 10:

- the node and `python -m backend.ingest.worker` for real readings;
- for AI-written text, either `LLM_PROVIDER=gemini` and `GEMINI_API_KEY` (free key from Google AI Studio;
  free limits are low and content may be used by Google), or `LLM_PROVIDER=claude` and `ANTHROPIC_API_KEY` (paid);
- `TELEGRAM_TOKEN` and the chat IDs, then `python -m bot.main`, for alerts.

## The sensor node

<img align="right" src="docs/images/sensor_node.jpg" alt="The JAL-DRISHTI sensor node: an ESP32 board with pH, TDS and turbidity boards, a temperature probe and an SD card module, with the probes in a cup of water" width="360">

The data source is a single ESP32 node on the TIET campus. Its firmware takes one reading a minute, writes it
to the SD card before uploading (store-and-forward with a sync pointer), back-fills timestamps after NTP sync,
sets per-sensor quality flags and recovers from Wi-Fi drops on its own.

| Sensor | Connection |
|---|---|
| pH module + probe | Analog, GPIO33 |
| TDS module | Analog, GPIO35 |
| Turbidity module | Analog, GPIO32 |
| DS18B20 temperature | OneWire, GPIO13 |
| Micro-SD module | SPI, CS GPIO5 |

<br clear="right">

## Status and limitations

- The sensors are not yet calibrated against buffer solutions, so verdicts on real data are indicative;
  turbidity stays on a relative scale until it is calibrated to NTU.
- Only pH, TDS, turbidity and temperature are measured. Every result lists the IS 10500 parameters that still
  need a laboratory test, including bacteria.
- Alerts run in test mode (the team's group only), and this is a single pilot node.
- The free cloud app sleeps after about 12 hours without visitors and wakes in a minute or two.

## Documentation

- [architecture.md](architecture.md): the system as built, module by module, and how to run every part
- [decisions.md](decisions.md): every step and design decision, in order
- [docs/project_rules.md](docs/project_rules.md): the team's working rules (testing, honesty, secrets, proposals)
- [docs/evaluation.md](docs/evaluation.md): measured results
- [docs/schema/](docs/schema/): the structured-result JSON Schema and an example
- [docs/deploy_cloud.md](docs/deploy_cloud.md): deploying the free cloud app
- `docs/blueprint/JAL-DRISHTI_Software_Blueprint.pdf`: the design source of truth
