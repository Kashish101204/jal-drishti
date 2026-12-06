# JAL-DRISHTI — Evaluation results

Real results only (project rules §8, F23). Synthetic data may test a pipeline, never support a claimed
accuracy; nothing measured on synthetic data is recorded here. Each section names the data used.
Blueprint §11 lists the test levels; §8.9 the GenAI metrics.

| Test level (§11) | Status |
|---|---|
| Unit (deterministic modules) | Automated in `tests/`; counts in `decisions.md` step records |
| Integration / offline | Emulator and offline tests in CI; physical offline test is HT-21 |
| Sensor validation (MAE, RMSE, R², repeatability, drift) | Pending calibration measurements (HT-11 to HT-13) |
| Detector tests (detection rate, false alarms, delay) | Pending real logs (HT-27); harness ready |
| ML (vs baselines) | Not started (F13 ML part, F14) |
| GenAI (number consistency, verdict fidelity, translation) Measured on Gemini (S-46, all 102 reports answered): validator pass on the first try 93/102 (91 %, below the 95 % aim), verdict fidelity 100 %; every failure was a Hindi or Punjabi text written mostly in English, caught by the validator. Translation: native-speaker reviewed by the team (2026-11-25, no corrections); numeric ratings of 20 + 20 outputs not done |
| Alerts (test Telegram group) | Commands, languages, PDF and broadcast checked live by the team on the SYNTHETIC demo (2026-11-25, no problems reported); a real-sample alert waits for the node (HT-26 steps 2-3) |
| End to end (real sample to Telegram alert) | Pending HT-26 |
| Security (rules test, secrets scan) | Automated in CI: Firebase rules emulator tests and gitleaks pass |

## Detector tests (F11)

Method (§11 "Inject synthetic spikes, steps and drifts into real logs"):
`python -m scripts.evaluate_detectors --device jd-node-01 --write`.

- Every 24 h window with a 24 h baseline before it is analysed once as it is; events found there
  are real events or false alarms.
- It is then analysed once per kind with one injected event (spike 15, step 5, drift 10 baseline
  SDs; random field, sign and time, fixed by the seed), after re-running the real QC.
- Detection: an event naming the injected parameter within 15 min of the injected span.
- Delay: event start minus injection start (at least 0).

No results yet: only a few real readings exist (2026-10-31). The table below is appended by the
script once at least 48 h of real logs exist.

## F19 guidance search: retrieval (2026-11-01)

- Corpus: 81 chunks; embedding model `intfloat/multilingual-e5-small`; top 4, minimum similarity 0.8.
- Retrieval hit rate: 27/34 = 79% (en 22/24, hi 3/6, pa 2/4).
- Refused when not covered: 6/8.
- Missed: en05, en23, hi01, hi02, hi04, pa01, pa02.
- Answered although not covered: no05, no06.
- Limits: the coding assistant wrote the questions and expected pages, and chose the threshold on this same set, so this is optimistic. Hit rate is retrieval only; answer groundedness needs the team's manual check.

## F19 guidance search: retrieval (2026-11-02)

- Corpus: 84 chunks; embedding model `intfloat/multilingual-e5-small`; top 4, minimum similarity 0.8.
- Retrieval hit rate: 29/36 = 81% (en 24/26, hi 3/6, pa 2/4).
- Refused when not covered: 6/8.
- Missed: en05, en23, hi01, hi02, hi04, pa01, pa02.
- Answered although not covered: no05, no06.
- Limits: the coding assistant wrote the questions and expected pages, and chose the threshold on this same set, so this is optimistic. Hit rate is retrieval only; answer groundedness needs the team's manual check.

## F19 guidance search: retrieval (2026-11-13)

- Corpus: 84 chunks; embedding model `intfloat/multilingual-e5-small`; top 4, minimum similarity 0.8.
- Retrieval hit rate: 29/36 = 81% (en 24/26, hi 3/6, pa 2/4), unchanged.
- Refused when not covered: 7/8 (was 6/8: no06 is now refused).
- Missed: en05, en23, hi01, hi02, hi04, pa01, pa02.
- Answered although not covered: no05.
- What changed (S-32): the heading "pH" is now recognised (plain headings had to start with a capital),
  so the team notes' pH section is no longer cited as "TDS". Citations of passages that run onto the
  next page now show both pages (38 of 84 passages).
- Tried and not used: also naming the clause of the overlap a chunk starts with. Alone, it lowered the
  hit rate to 28/36 (pa04 lost) and left refusals at 6/8, because the longer label is embedded with the
  text.
- Limits: as before. The coding assistant wrote the questions and expected pages and chose the threshold on this
  same set, so this is optimistic. The hit rate is retrieval only; groundedness needs the team (HT-33).

## F14 forecasting on public Indian river data (2026-11-02)

Public hourly data from Indian river stations (Kaggle `durvadongre/water-quality-india`, CC BY-SA 4.0, with CPCB-style station codes; not checked against CPCB). Prototyping only: it says nothing about this project's sensors or water. Stations were chosen by a rule fixed before any model ran: at least 3000 rows, at most 10% repeated hours, the 5 longest, at most 2 per state. All are reported.

| target | horizon | LSTM beat persistence | beat moving average | beat Holt-Winters |
|---|---|---|---|---|
| pH | 1 h | 0 of 5 | 4 of 5 | 1 of 5 |
| pH | 3 h | 2 of 5 | 3 of 5 | 2 of 5 |
| pH | 6 h | 3 of 5 | 3 of 5 | 3 of 5 |
| TDS estimated from conductivity (mg/L) | 1 h | 0 of 5 | 1 of 5 | 0 of 5 |
| TDS estimated from conductivity (mg/L) | 3 h | 1 of 5 | 3 of 5 | 2 of 5 |
| TDS estimated from conductivity (mg/L) | 6 h | 3 of 5 | 3 of 5 | 4 of 5 |

### F14 forecasting: JH/11812 (JH82_Birsa Pool, Damodar River Bank,Pathardih) (public data, prototyping only; not this project's water)

**pH:** 3749 readings over 179.8 days (16 Sep 2025, 21:30 IST to 15 Mar 2026, 17:30 IST); 2744 training, 594 validation and 185 test windows; LSTM trained for 41 epochs.

| model | horizon | MAE | RMSE | forecasts |
|---|---|---|---|---|
| persistence | 1 h | 0.071 | 0.105 | 185 |
| persistence | 3 h | 0.159 | 0.221 | 185 |
| persistence | 6 h | 0.255 | 0.346 | 185 |
| moving_average | 1 h | 0.157 | 0.217 | 185 |
| moving_average | 3 h | 0.224 | 0.307 | 185 |
| moving_average | 6 h | 0.292 | 0.398 | 185 |
| holt_winters | 1 h | 0.086 | 0.115 | 185 |
| holt_winters | 3 h | 0.143 | 0.193 | 185 |
| holt_winters | 6 h | 0.204 | 0.263 | 185 |
| lstm | 1 h | 0.099 | 0.133 | 185 |
| lstm | 3 h | 0.158 | 0.207 | 185 |
| lstm | 6 h | 0.216 | 0.261 | 185 |

LSTM beats persistence (lower test RMSE): 1 h no, 3 h yes, 6 h yes.

**TDS estimated from conductivity (mg/L):** 3749 readings over 179.8 days (16 Sep 2025, 21:30 IST to 15 Mar 2026, 17:30 IST); 2744 training, 594 validation and 185 test windows; LSTM trained for 57 epochs.

| model | horizon | MAE | RMSE | forecasts |
|---|---|---|---|---|
| persistence | 1 h | 1.6 | 2.2 | 185 |
| persistence | 3 h | 2.5 | 3.3 | 185 |
| persistence | 6 h | 3.0 | 3.8 | 185 |
| moving_average | 1 h | 2.4 | 2.9 | 185 |
| moving_average | 3 h | 2.9 | 3.6 | 185 |
| moving_average | 6 h | 3.2 | 4.1 | 185 |
| holt_winters | 1 h | 1.7 | 2.4 | 185 |
| holt_winters | 3 h | 2.5 | 3.4 | 185 |
| holt_winters | 6 h | 2.9 | 4.0 | 185 |
| lstm | 1 h | 3.0 | 3.6 | 185 |
| lstm | 3 h | 3.0 | 3.7 | 185 |
| lstm | 6 h | 2.8 | 3.7 | 185 |

LSTM beats persistence (lower test RMSE): 1 h no, 3 h no, 6 h yes.


### F14 forecasting: JH/11813 (JH83_Sahebganj) (public data, prototyping only; not this project's water)

**pH:** 3733 readings over 179.8 days (16 Sep 2025, 21:30 IST to 15 Mar 2026, 17:30 IST); 2811 training, 594 validation and 185 test windows; LSTM trained for 14 epochs.

| model | horizon | MAE | RMSE | forecasts |
|---|---|---|---|---|
| persistence | 1 h | 0.021 | 0.025 | 185 |
| persistence | 3 h | 0.028 | 0.037 | 185 |
| persistence | 6 h | 0.030 | 0.039 | 185 |
| moving_average | 1 h | 0.023 | 0.031 | 185 |
| moving_average | 3 h | 0.027 | 0.035 | 185 |
| moving_average | 6 h | 0.028 | 0.035 | 185 |
| holt_winters | 1 h | 0.025 | 0.033 | 185 |
| holt_winters | 3 h | 0.033 | 0.044 | 185 |
| holt_winters | 6 h | 0.037 | 0.049 | 185 |
| lstm | 1 h | 0.023 | 0.030 | 185 |
| lstm | 3 h | 0.027 | 0.035 | 185 |
| lstm | 6 h | 0.028 | 0.036 | 185 |

LSTM beats persistence (lower test RMSE): 1 h no, 3 h yes, 6 h yes.

**TDS estimated from conductivity (mg/L):** 3733 readings over 179.8 days (16 Sep 2025, 21:30 IST to 15 Mar 2026, 17:30 IST); 2811 training, 594 validation and 185 test windows; LSTM trained for 29 epochs.

| model | horizon | MAE | RMSE | forecasts |
|---|---|---|---|---|
| persistence | 1 h | 1.5 | 1.8 | 185 |
| persistence | 3 h | 1.8 | 2.3 | 185 |
| persistence | 6 h | 1.8 | 2.4 | 185 |
| moving_average | 1 h | 1.4 | 1.7 | 185 |
| moving_average | 3 h | 1.5 | 1.9 | 185 |
| moving_average | 6 h | 1.6 | 2.1 | 185 |
| holt_winters | 1 h | 1.8 | 2.4 | 185 |
| holt_winters | 3 h | 2.1 | 2.8 | 185 |
| holt_winters | 6 h | 2.2 | 2.9 | 185 |
| lstm | 1 h | 5.6 | 6.8 | 185 |
| lstm | 3 h | 6.0 | 7.2 | 185 |
| lstm | 6 h | 6.2 | 7.5 | 185 |

LSTM beats persistence (lower test RMSE): 1 h no, 3 h no, 6 h no.


### F14 forecasting: BR/11819 (BH72_River Ganga at Chausa, U/s of Buxar ) (public data, prototyping only; not this project's water)

**pH:** 3722 readings over 179.8 days (16 Sep 2025, 21:30 IST to 15 Mar 2026, 17:30 IST); 2304 training, 362 validation and 174 test windows; LSTM trained for 36 epochs.

| model | horizon | MAE | RMSE | forecasts |
|---|---|---|---|---|
| persistence | 1 h | 0.059 | 0.105 | 174 |
| persistence | 3 h | 0.119 | 0.189 | 174 |
| persistence | 6 h | 0.154 | 0.221 | 174 |
| moving_average | 1 h | 0.102 | 0.155 | 174 |
| moving_average | 3 h | 0.127 | 0.187 | 174 |
| moving_average | 6 h | 0.152 | 0.212 | 174 |
| holt_winters | 1 h | 0.094 | 0.136 | 174 |
| holt_winters | 3 h | 0.164 | 0.223 | 174 |
| holt_winters | 6 h | 0.212 | 0.276 | 174 |
| lstm | 1 h | 0.100 | 0.143 | 174 |
| lstm | 3 h | 0.137 | 0.207 | 174 |
| lstm | 6 h | 0.140 | 0.205 | 174 |

LSTM beats persistence (lower test RMSE): 1 h no, 3 h no, 6 h yes.

**TDS estimated from conductivity (mg/L):** 3722 readings over 179.8 days (16 Sep 2025, 21:30 IST to 15 Mar 2026, 17:30 IST); 2304 training, 362 validation and 174 test windows; LSTM trained for 16 epochs.

| model | horizon | MAE | RMSE | forecasts |
|---|---|---|---|---|
| persistence | 1 h | 2.9 | 5.6 | 174 |
| persistence | 3 h | 6.7 | 11.1 | 174 |
| persistence | 6 h | 9.2 | 13.6 | 174 |
| moving_average | 1 h | 6.3 | 9.3 | 174 |
| moving_average | 3 h | 8.3 | 11.9 | 174 |
| moving_average | 6 h | 9.1 | 12.3 | 174 |
| holt_winters | 1 h | 4.1 | 6.9 | 174 |
| holt_winters | 3 h | 7.3 | 11.3 | 174 |
| holt_winters | 6 h | 8.9 | 12.7 | 174 |
| lstm | 1 h | 8.4 | 10.8 | 174 |
| lstm | 3 h | 8.6 | 11.3 | 174 |
| lstm | 6 h | 8.8 | 11.4 | 174 |

LSTM beats persistence (lower test RMSE): 1 h no, 3 h no, 6 h yes.


### F14 forecasting: BR/11804 (BH73_Bridge on Ghagra near Manjhi, Chappra) (public data, prototyping only; not this project's water)

**pH:** 3663 readings over 179.8 days (16 Sep 2025, 21:30 IST to 15 Mar 2026, 17:30 IST); 2135 training, 535 validation and 166 test windows; LSTM trained for 40 epochs.

| model | horizon | MAE | RMSE | forecasts |
|---|---|---|---|---|
| persistence | 1 h | 0.099 | 0.142 | 166 |
| persistence | 3 h | 0.215 | 0.263 | 166 |
| persistence | 6 h | 0.362 | 0.437 | 166 |
| moving_average | 1 h | 0.231 | 0.274 | 166 |
| moving_average | 3 h | 0.328 | 0.392 | 166 |
| moving_average | 6 h | 0.435 | 0.537 | 166 |
| holt_winters | 1 h | 0.099 | 0.149 | 166 |
| holt_winters | 3 h | 0.180 | 0.250 | 166 |
| holt_winters | 6 h | 0.307 | 0.419 | 166 |
| lstm | 1 h | 0.128 | 0.175 | 166 |
| lstm | 3 h | 0.223 | 0.283 | 166 |
| lstm | 6 h | 0.381 | 0.461 | 166 |

LSTM beats persistence (lower test RMSE): 1 h no, 3 h no, 6 h no.

**TDS estimated from conductivity (mg/L):** 3669 readings over 179.8 days (16 Sep 2025, 21:30 IST to 15 Mar 2026, 17:30 IST); 2194 training, 535 validation and 166 test windows; LSTM trained for 81 epochs.

| model | horizon | MAE | RMSE | forecasts |
|---|---|---|---|---|
| persistence | 1 h | 1.4 | 5.7 | 166 |
| persistence | 3 h | 3.4 | 10.2 | 166 |
| persistence | 6 h | 6.0 | 14.7 | 166 |
| moving_average | 1 h | 3.6 | 9.5 | 166 |
| moving_average | 3 h | 5.4 | 12.8 | 166 |
| moving_average | 6 h | 7.7 | 16.6 | 166 |
| holt_winters | 1 h | 4.4 | 9.4 | 166 |
| holt_winters | 3 h | 6.5 | 12.9 | 166 |
| holt_winters | 6 h | 9.6 | 17.5 | 166 |
| lstm | 1 h | 5.5 | 10.6 | 166 |
| lstm | 3 h | 6.5 | 11.9 | 166 |
| lstm | 6 h | 7.5 | 13.4 | 166 |

LSTM beats persistence (lower test RMSE): 1 h no, 3 h no, 6 h yes.


### F14 forecasting: UK/11811 (BH81_Road Bridge on Gandak, Hajipur) (public data, prototyping only; not this project's water)

**pH:** 3656 readings over 179.8 days (16 Sep 2025, 21:30 IST to 15 Mar 2026, 17:30 IST); 1964 training, 462 validation and 164 test windows; LSTM trained for 11 epochs.

| model | horizon | MAE | RMSE | forecasts |
|---|---|---|---|---|
| persistence | 1 h | 0.033 | 0.044 | 164 |
| persistence | 3 h | 0.051 | 0.067 | 164 |
| persistence | 6 h | 0.059 | 0.074 | 164 |
| moving_average | 1 h | 0.043 | 0.054 | 164 |
| moving_average | 3 h | 0.049 | 0.063 | 164 |
| moving_average | 6 h | 0.054 | 0.070 | 164 |
| holt_winters | 1 h | 0.041 | 0.062 | 164 |
| holt_winters | 3 h | 0.057 | 0.080 | 164 |
| holt_winters | 6 h | 0.061 | 0.087 | 164 |
| lstm | 1 h | 0.090 | 0.103 | 164 |
| lstm | 3 h | 0.099 | 0.112 | 164 |
| lstm | 6 h | 0.098 | 0.113 | 164 |

LSTM beats persistence (lower test RMSE): 1 h no, 3 h no, 6 h no.

**TDS estimated from conductivity (mg/L):** 3623 readings over 179.8 days (16 Sep 2025, 21:30 IST to 15 Mar 2026, 17:30 IST); 1807 training, 399 validation and 164 test windows; LSTM trained for 31 epochs.

| model | horizon | MAE | RMSE | forecasts |
|---|---|---|---|---|
| persistence | 1 h | 0.4 | 0.5 | 164 |
| persistence | 3 h | 0.7 | 0.9 | 164 |
| persistence | 6 h | 0.9 | 1.1 | 164 |
| moving_average | 1 h | 0.6 | 0.8 | 164 |
| moving_average | 3 h | 0.8 | 0.9 | 164 |
| moving_average | 6 h | 1.0 | 1.1 | 164 |
| holt_winters | 1 h | 0.3 | 0.5 | 164 |
| holt_winters | 3 h | 0.6 | 1.1 | 164 |
| holt_winters | 6 h | 0.9 | 1.6 | 164 |
| lstm | 1 h | 0.4 | 0.6 | 164 |
| lstm | 3 h | 0.6 | 0.8 | 164 |
| lstm | 6 h | 1.0 | 1.2 | 164 |

LSTM beats persistence (lower test RMSE): 1 h no, 3 h yes, 6 h no.

Notes: turbidity is not tested, because the dataset has none. Hourly steps: 48 in, 6 out, as in §7.4's example. The dataset's location labels are inconsistent, so the station names are as listed and not verified. Reading: the LSTM never beat persistence at 1 h, and beat it at 6 h on 3 of 5 stations for each target; Holt-Winters is often as good or better.

### Assistant tool-call correctness, 2026-11-14 (21 questions, model gemini-3.5-flash-lite)

- Questions: 21 (data/labelled/assistant_questions.json)
- Right tool: 21 (100 %)
- Right tool and arguments: 21 (100 %)
- Per tool (right tool / questions): check_compliance 4/4, get_events 3/3, get_forecast 2/2, get_latest 4/4, get_sensor_health 3/3, get_trend 3/3, search_guidelines 2/2
- Wrong: none
- No answer from the API: none (counted as wrong above)
- Limits: the coding assistant wrote the 21 questions and their expected tools and arguments; only the model's first
  turn is scored; one run of one model (gemini-3.5-flash-lite, free tier, calls 4.5 s apart). A small set,
  so 100 % here is not a guarantee.

### F19 answers for the groundedness check, 2026-11-14 (gemini-3.5-flash-lite)

- The 44 questions of `data/labelled/guidance_questions.json` (36 answerable, 8 not covered) through the real
  assistant; 88 calls, no API errors. Written to `data/labelled/groundedness_sheet.csv`.
- 43 answers, 1 fixed "could not answer reliably" reply (hi05).
- All 8 off-topic questions were declined. Some declines suggest a doctor for unrelated topics (cricket,
  France), copied from the refusal wording.
- 16 of the 36 answerable questions begin with the node's IS 10500 verdict, because they mention drinking water
  and the assistant puts the verdict first for any question about drinking (§8.3; D-142).
- Groundedness and citations: not graded yet. The team fills in the sheet (HT-33).


### G1 report evaluation, first run, 2026-11-25 (102 reports, model gemini-3.5-flash-lite)

- Results: 3 real readings and 31 SYNTHETIC demo readings (chosen to cover every verdict), each in English, Hindi and Punjabi.
- Number consistency (validator pass on the first try, §8.9): 28/55 (51 %); target above 95 %.
- Passed after the one retry: 23; fixed template after two failures: 4.
- No answer from the API: 47 (left out of the rate).
- Verdict fidelity (the shown report names the engine's verdict and no other): 100 % of 102.
- First try by language: en 14/21, hi 9/19, pa 5/15
- Verdicts: ACCEPTABLE 42, EXCEEDED 30, PERMISSIBLE_ONLY 30
- Most common validator problems: The JSON must have exactly the fields headline, verdict_sentence, key_points[], advice[] a (27); The text must be written in Hindi (Devanagari script); only 41% of its letters are. (1); The text must be written in Punjabi (Gurmukhi script); only 23% of its letters are. (1)
- Limits: one run of one model; the demo readings are scripted SYNTHETIC data; the rate measures the validator's checks (numbers, verdict, safe words, laboratory mention, language), not readability, which needs the §8.9 survey.
- Why the first run failed so often: 27 of the validator failures were one format slip. The model wrote
  `limitations` as a one-item list, where §8.2 asks for one text (`{headline, verdict_sentence, key_points[],
  advice[], limitations}`). The content was not the problem. Fixed in the prompt's "how to apply" block
  (S-42): "headline", "verdict_sentence" and "limitations" are each one string, not a list. The validator
  was not relaxed. The API errors were "503 overloaded" answers from the free tier, spread over the run.

### G1 report evaluation, second run, 2026-11-25 (102 reports, model gemini-3.5-flash-lite)

- Results: 3 real readings and 31 SYNTHETIC demo readings (chosen to cover every verdict), each in English, Hindi and Punjabi.
- Number consistency (validator pass on the first try, §8.9): 39/40 (98 %); target above 95 %.
- Passed after the one retry: 1; fixed template after two failures: 0.
- No answer from the API: 62 (left out of the rate), after 62 reports were asked again once.
- Verdict fidelity (the shown report names the engine's verdict and no other): 100 % of 102.
- First try by language: en 17/17, hi 10/11, pa 12/12
- Verdicts: ACCEPTABLE 42, EXCEEDED 30, PERMISSIBLE_ONLY 30
- Most common validator problems: The text must be written in Hindi (Devanagari script); only 20% of its letters are. (1)
- Limits: one run of one model; the demo readings are scripted SYNTHETIC data; the rate measures the validator's checks (numbers, verdict, safe words, laboratory mention, language), not readability, which needs the §8.9 survey.
- Why only 40 reports were answered: besides scattered "503 overloaded" answers, every call from 00:31 IST
  failed (93 in a row), most likely because the free tier's daily request limit ran out. The 62 reports without an answer
  were asked again once and failed again; the reader saw the fixed template, which names the verdict by
  construction. So the first-try rate rests on 40 reports (17 English, 11 Hindi, 12 Punjabi), and verdict
  fidelity is 100 % both for those 40 AI-written reports and for the 62 templates.
- To reach all 102 AI-written reports, the same command can be run again after the daily limit resets.

### G1 report evaluation, third run, 2026-11-25 (102 reports, model gemini-3.5-flash-lite)

- Results: 3 real readings and 31 SYNTHETIC demo readings (chosen to cover every verdict), each in English, Hindi and Punjabi.
- Number consistency (validator pass on the first try, §8.9): 93/102 (91 %); target above 95 %.
- Passed after the one retry: 7; fixed template after two failures: 2.
- No answer from the API: 0 (left out of the rate), after 5 reports were asked again once.
- Verdict fidelity (the shown report names the engine's verdict and no other): 100 % of 102.
- First try by language: en 34/34, hi 28/34, pa 31/34
- Verdicts: ACCEPTABLE 42, EXCEEDED 30, PERMISSIBLE_ONLY 30
- Most common validator problems: The text must be written in Punjabi (Gurmukhi script); only 30% of its letters are. (2); The text must be written in Hindi (Devanagari script); only 26% of its letters are. (1); The text must be written in Hindi (Devanagari script); only 17% of its letters are. (1)
- Limits: one run of one model; the demo readings are scripted SYNTHETIC data; the rate measures the validator's checks (numbers, verdict, safe words, laboratory mention, language), not readability, which needs the §8.9 survey.
- This is the first run in which every report got an answer (the API re-asked 5 reports after
  "503 overloaded" and all 5 then answered, `--api-retries 2`), so it is the result to quote: 91 % on the
  first try, below the §8.9 aim of 95 %. The second run's 98 % rested on 40 reports.
- All 9 first-try failures were the language check: asked for Hindi or Punjabi, the model wrote mostly in
  English (17 % to 30 % of the letters in the right script). English was 34/34. The one retry fixed 7;
  the other 2 readers got the fixed template in their language. No report ever reached a reader in the
  wrong language, with a changed number or with another verdict.
- Not changed after this run: tuning the prompt on the same 102 cases and measuring again on them would
  overstate the result. A fix (repeating the language instruction next to the data) needs a new set of
  readings to be measured fairly.
