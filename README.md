<div align="center">

# JAL-DRISHTI

### Intelligent Water-Quality Monitoring System for Indian Freshwater Sources

[![Open the live app](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://jal-drishti-tiet.streamlit.app)
[![CI](https://github.com/Kashish101204/jal-drishti/actions/workflows/ci.yml/badge.svg)](https://github.com/Kashish101204/jal-drishti/actions/workflows/ci.yml)
![Python 3.11](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![Tests](https://img.shields.io/badge/tests-1075%20passing-0a8ea0)
![Languages](https://img.shields.io/badge/languages-English%20%7C%20Hindi%20%7C%20Punjabi-0b2545)

**A low-cost ESP32 sensor node and a tested Python pipeline that check drinking water every minute against
the Indian standard IS 10500:2012, and explain the result in English, Hindi and Punjabi through a live
dashboard, Telegram alerts and PDF reports.**

**Live app: [jal-drishti-tiet.streamlit.app](https://jal-drishti-tiet.streamlit.app)**

<img src="docs/images/sensor_node.jpg" alt="The JAL-DRISHTI sensor node: an ESP32 board with pH, TDS and turbidity boards, a temperature probe and an SD card module, with the probes in a cup of water" width="760">

<sub>Our sensor node: ESP32 with pH, TDS and turbidity boards, a DS18B20 temperature probe and an SD card module.</sub>

</div>

---

## Why we built it

- Periodic laboratory testing cannot detect sudden changes in water quality.
- Delayed reports prevent timely awareness and action.
- Technical results are often inaccessible to local communities.
- Unverified AI advice can create misleading safety conclusions.

**Our idea:** continuous water-quality monitoring with a reliable IS 10500 assessment, real-time alerts and
multilingual AI-assisted explanations.

## The golden rule

> **Tested code decides every number and every safety verdict. AI only explains it.**

The AI writes plain-language reports, answers questions and searches the standards, but it can never change,
soften or strengthen the IS 10500 verdict. Every AI answer is checked against the computed facts before
anyone sees it; if a check fails, a fixed template is used instead.

## How it works

<p align="center">
  <img src="docs/images/architecture.png" alt="Architecture: sensor node to Firebase to ingestion worker, then a deterministic pipeline (calibrate, quality control, chemistry, IS 10500 verdict, WQI, analytics) producing one structured result that feeds the dashboard, Telegram bot, PDF reports and generative AI" width="820">
</p>

1. **Sense.** The ESP32 reads pH, TDS, turbidity and temperature every minute and saves each reading to the
   SD card first, so nothing is lost when Wi-Fi drops.
2. **Store.** Readings upload to Firebase Realtime Database; a Python worker copies new ones every 30 seconds.
3. **Decide.** Calibration, quality control, derived chemistry, the IS 10500 verdict and a Water Quality Index,
   all in plain, unit-tested code, produce one validated record per reading.
4. **Inform.** The dashboard, the Telegram bot, the PDF reports and the AI all read that same record, so a
   number is identical everywhere.

## See it working

### Live dashboard

<table>
  <tr>
    <td width="50%"><img src="docs/images/dashboard_live.png" alt="Live Monitoring page showing verdict EXCEEDED for pH 4.43"></td>
    <td width="50%"><img src="docs/images/dashboard_charts.png" alt="Last-hour charts of pH, TDS, turbidity and temperature with IS 10500 limit lines"></td>
  </tr>
  <tr>
    <td align="center"><sub>Live monitoring during our lemon-juice test: verdict <b>EXCEEDED</b> for pH 4.43</sub></td>
    <td align="center"><sub>Last hour of real readings with IS 10500 limits; red points are flagged jumps</sub></td>
  </tr>
  <tr>
    <td><img src="docs/images/assistant_punjabi.png" alt="AI assistant answering a question about the latest pH in Punjabi"></td>
    <td><img src="docs/images/reports_cloud.png" alt="Reports page of the public cloud app previewing a daily report"></td>
  </tr>
  <tr>
    <td align="center"><sub>AI assistant answering in Punjabi, using only data from the system's own tools</sub></td>
    <td align="center"><sub>Daily water-quality report on the public cloud app</sub></td>
  </tr>
</table>

### Telegram alerts and assistant

<table>
  <tr>
    <td align="center" width="50%"><img src="docs/images/telegram_alert_hindi.jpg" alt="Automatic CRITICAL alert in Hindi in the Telegram group" width="300"></td>
    <td align="center" width="50%"><img src="docs/images/telegram_can_i_drink.jpg" alt="Telegram bot answering Can I drink this water with the verdict and each reading against its limit" width="300"></td>
  </tr>
  <tr>
    <td align="center"><sub>Automatic <b>CRITICAL</b> alert in Hindi, 30 Nov 2026 (real reading)</sub></td>
    <td align="center"><sub>"Can I drink this water?": the verdict comes from code, not from the AI (synthetic demo data)</sub></td>
  </tr>
</table>

### A real test: lemon juice in the water

<p align="center">
  <img src="docs/images/lemon_test_ph.png" alt="Real pH readings on 30 Nov 2026 falling from about 7.5 to 4.4 after lemon juice was added, with flagged jumps and a CRITICAL alert at 16:05" width="820">
</p>

In tap water the pH sat around 7.5. When we added lemon juice it fell to 4.4. The first sudden readings were
flagged as jumps and did not raise an alarm on their own; once two consecutive readings confirmed the drop, a
**CRITICAL alert reached Telegram at 16:05**. A pinch of salt raised TDS only from about 175 to 250 ppm, still
within the limit, so the system correctly stayed quiet.

## Features

| Area | What it does |
|---|---|
| **Sensor node** | ESP32 firmware: one reading per minute, SD-card store-and-forward, NTP time with back-fill, quality flags, Wi-Fi recovery |
| **Cloud pipeline** | Firebase Realtime Database with tested security rules; ingestion every 30 s without duplicates; SQLite store |
| **IS 10500 engine** | Per-parameter status (acceptable, permissible only, exceeded, cannot assess); verdict = worst parameter; lab-test list on every result |
| **Water Quality Index** | Reduced-parameter weighted-arithmetic WQI, always shown after the verdict |
| **Anomaly detection** | Hampel filter, EWMA, CUSUM, PELT and Isolation Forest, with rule-based likely causes |
| **Dashboard** | 12 pages in English, Hindi and Punjabi: live gauges, trends, compliance, analytics, assistant, documents, reports, alerts |
| **Telegram bot** | 13 commands, automatic alerts (two-reading confirmation, 6-hour cooldown, hysteresis), daily summaries, test mode |
| **AI that stays honest** | Plain-language reports, a tool-calling assistant and document search over IS 10500 and WHO guidelines, all validated |
| **PDF reports** | Daily and weekly reports in three languages with correctly shaped Devanagari and Gurmukhi text |
| **Free deployment** | Runs on a laptop or as a free public app on Streamlit Community Cloud |

## Results

Measured on real data and fixed test sets; details in [docs/evaluation.md](docs/evaluation.md).

| What we measured | Result |
|---|---|
| Live lemon-juice test (30 Nov 2026) | pH 7.5 → 4.4; CRITICAL Telegram alert at 16:05 after two confirming readings |
| Salt test | TDS 175 → 250 ppm, within the limit: correctly no warning |
| AI reports that kept the verdict exactly | **102 / 102** |
| AI reports passing every check on the first try | 93 / 102 (91 %) |
| Assistant questions sent to the right data tool | **21 / 21** |
| Document questions that found the right page | 29 / 36 (81 %) |
| Automated tests | **1075 passing**, run by CI on every push |

## Hardware

| Part | Connection |
|---|---|
| ESP32 development board (CH340) | Wi-Fi 2.4 GHz to Firebase |
| pH sensor module + probe | Analog, GPIO33 |
| TDS sensor module | Analog, GPIO35 |
| Turbidity sensor module | Analog, GPIO32 |
| DS18B20 temperature probe | OneWire, GPIO13 |
| Micro-SD card module | SPI, chip select GPIO5 |

## Tech stack

![ESP32](https://img.shields.io/badge/ESP32-E7352C?logo=espressif&logoColor=white)
![Arduino](https://img.shields.io/badge/Arduino-00878F?logo=arduino&logoColor=white)
![PlatformIO](https://img.shields.io/badge/PlatformIO-F5822A?logo=platformio&logoColor=white)
![Firebase](https://img.shields.io/badge/Firebase-DD2C00?logo=firebase&logoColor=white)
![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-F7931E?logo=scikitlearn&logoColor=white)
![Gemini](https://img.shields.io/badge/Google%20Gemini-8E75B2?logo=googlegemini&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-FF4B4B?logo=streamlit&logoColor=white)
![Plotly](https://img.shields.io/badge/Plotly-3F4F75?logo=plotly&logoColor=white)
![Telegram](https://img.shields.io/badge/Telegram-26A5E4?logo=telegram&logoColor=white)
![GitHub Actions](https://img.shields.io/badge/GitHub%20Actions-2088FF?logo=githubactions&logoColor=white)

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

## Status and limitations

- The sensors are not yet calibrated against buffer solutions, so verdicts on real data are indicative;
  turbidity stays on a relative scale until it is calibrated to NTU.
- Only pH, TDS, turbidity and temperature are measured. Every result lists the IS 10500 parameters that still
  need a laboratory test, including bacteria.
- Alerts run in test mode (the team's group only), and this is a single pilot node on the TIET campus.
- The free cloud app sleeps after about 12 hours without visitors and wakes in a minute or two.

## Documentation

- [architecture.md](architecture.md): the system as built, module by module, and how to run every part
- [decisions.md](decisions.md): every step and design decision, in order
- [docs/evaluation.md](docs/evaluation.md): measured results
- [docs/demo_script.md](docs/demo_script.md) and [docs/final_checklist.md](docs/final_checklist.md): demo and handover
- [docs/deploy_cloud.md](docs/deploy_cloud.md): deploying the free cloud app
- `docs/blueprint/JAL-DRISHTI_Software_Blueprint.pdf`: the design source of truth

## Team

Capstone Project, **CPG 2026-109**, Computer Science and Engineering Department,
Thapar Institute of Engineering and Technology, Patiala. Mentor: **Dr. Rajesh Kumar**.

| Name | Roll number |
|---|---|
| Chahat Jindal | 102303831 |
| Kashish Gupta | 102303830 |
| Bhavika Gupta | 102303820 |
| Ritvik Bajaj | 102303821 |
| Manas Saini | 102483075 |
