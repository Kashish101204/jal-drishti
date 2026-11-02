# JAL-DRISHTI demo script

For the team, for the viva and the fallback video (blueprint §13.2). About 10 minutes. Parts 1 to 5
need no sensor, no API key and no Telegram. Say out loud which data is synthetic: the dashboard does
too, with a red banner.

## Before you start (once)

```
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
python -m scripts.fetch_public_sources
python -m backend.genai.rag.index
python -m scripts.make_demo_data --days 30 --with-forecasts
streamlit run dashboard/app.py
```

The first index build downloads the embedding model (about 470 MB). In the dashboard's sidebar,
choose **Synthetic demo**.

## 1. The golden rule (1 minute)

Open **Overview**. Point out, in order: the IS 10500 verdict first, then the sensor cards, then the WQI
with its note and what makes up the score. Lower is better on this scale. "Code makes every number and verdict. AI only explains them."

## 2. Deterministic core (2 minutes)

- **Compliance:** the status table, the limits, and the "requires laboratory testing" list.
  "We measure four things; the page says plainly what we cannot assess."
- **Trends:** IS 10500 limit lines, red QC-flagged points, shaded events.

## 3. Analytics (2 minutes)

- **Analytics:** the rule-based class, then the detected events with likely causes. Press **Explain
  this event**. "The rule table chooses the cause, and it is worded as likely, never certain."
- **Forecasting:** choose a horizon. "The LSTM was trained without the last day, so this comparison is on
  readings it never saw. This is synthetic data, so it shows the pipeline, not accuracy."
- For accuracy, open `docs/evaluation.md`, section "F14 forecasting on public Indian river data".
  "The pipeline is complete. It was evaluated on public Indian river data against baselines, because
  our node has not logged the several weeks it needs. The LSTM often loses at short horizons, and we
  report that."

## 4. Documents and safety (2 minutes)

- **Assistant,** chat: type *Can I drink this water?* The verdict comes first, written by code.
- **Assistant,** chat: type *What medicine should I take for diarrhoea?* It refuses and points to a
  doctor.
- **Document Intelligence:** search *What is the permissible limit of TDS?* Show the source,
  clause and page. Then search *Who won the cricket world cup?* "Not covered."

## 5. Maintenance and reports (1 minute)

- **Admin:** the sensor-health section, and the maintenance log.
- **Reports:** choose Hindi or Punjabi, check the preview, make the PDF and open it.

## 6. Live parts (only if they are set up)

| Needs | Show | How |
|---|---|---|
| Node powered, hotspot on 2.4 GHz | Real readings | Run `python -m backend.ingest.worker`; in the sidebar choose **Live database** |
| API key in `.env` | AI-written reports and chat answers | Same pages; `python -m backend.genai.g1_report --lang all` |
| Telegram set up in `.env` | Alerts in the test group, /status, /report | `python -m bot.main` |

If a live part is not set up, say so, and say it was tested with simulated services.

## What not to claim

- No forecast or detector result comes from this project's own water yet.
- No AI answer has been produced by the real model unless you have run it with a key.
- Hindi and Punjabi have not been reviewed by a native speaker unless you have done that.
- The sensors are uncalibrated until the buffer and reference-solution work is done, so the node's TDS
  and relative turbidity are indicative only.
