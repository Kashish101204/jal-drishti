# PROMPT: write the final Capstone Project Report for JAL-DRISHTI

> Copy everything below this line into the other Claude conversation. Attach the files listed in
> section 0 as well.

---

You are writing the **final Capstone Project Report (End-Semester Evaluation)** for a student
engineering project called **JAL-DRISHTI**, for the Computer Science and Engineering Department,
Thapar Institute of Engineering and Technology (TIET), Patiala. Write the complete report: every
chapter and section required by the institute's template, in the required format, using ONLY the
facts in this prompt and in the attached files. The report will be examined in a viva, so it must be
accurate, consistent and honest.

## 0. Files attached to this conversation (read them)

1. `Report Format Guidelines.pdf` — page and font rules (summarised in section 2 below).
2. `IEEE-reference-style-guide.pdf` — citation and reference style (summarised in section 2).
3. `Capstone File End Sem.pdf` — the TIET report template: cover page, front matter, the exact table
   of contents, sample tables (literature survey, assumptions, constraints, peer assessment, SO
   mapping, references, SDG mapping).
4. `Guidelines PPT Poster Video.pdf` — not for the report itself; ignore unless asked.
5. `JAL-DRISHTI_beginners_guide.pdf` — a 6-page plain-language overview with the architecture diagram.
6. (If attached) `architecture.md`, `decisions.md`, `docs/evaluation.md`, `docs/final_checklist.md`,
   `JAL-DRISHTI_Software_Blueprint.pdf` — the project's own engineering records. Where they and this
   prompt differ, the newest dated entry wins; ask if unsure.
7. (If attached) screenshots of the dashboard, the Telegram alerts and the hardware.

## 1. Rules you must follow

1. **Never invent anything**: no numbers, results, dates, names, roll numbers, survey answers,
   ratings, quotes or citations that are not given here or in the attached files. Where information is
   missing, write a clearly visible placeholder in square brackets, for example
   `[TO FILL: roll number of member 2]`, `[TO FILL: hardware cost in ₹]`, `[INSERT FIGURE: photo of the node]`.
2. **References must be real and verifiable.** Use the "known sources" in section 14 and any further
   papers you find; for every reference give enough detail to find it (authors, title, venue, year,
   volume/pages or DOI/URL). If you cannot verify a detail, mark it `[VERIFY]`. Never fabricate an
   author, title, DOI or page number. Every reference in the list must be cited in the text and vice versa.
3. **Be honest about status.** Each feature is IMPLEMENTED, PROTOTYPE, PARTIAL or FUTURE WORK (section 9).
   Say plainly what is not done (section 11). Report negative results (for example, the LSTM did not
   beat the persistence baseline at the 1-hour horizon). Synthetic (made-up) data is always called
   "synthetic" and never presented as a measured result.
4. **The golden rule of the project must be explained and never contradicted:** deterministic,
   tested code makes every number and every safety verdict; machine learning and generative AI only
   detect, predict, explain and communicate, and can never change, soften or strengthen the IS 10500 verdict.
5. Write in clear, formal academic English, in the first person plural ("we"). Explain every diagram,
   table and algorithm in the running text and refer to figures and tables by number (template note).
6. Output: produce the report as a **Word document (.docx)** that follows section 2 exactly. If you
   cannot create files, give the full text with clear markers for headings, tables, figures and page
   breaks so the team can paste it into Word.
7. Work chapter by chapter if the report is long; keep numbering, terminology and numbers consistent
   across chapters.

## 2. Format (from the TIET guidelines; follow exactly)

- Single-sided, coloured; A4 portrait.
- Margins: 1 inch top, bottom and right; 1.5 inch left.
- Font: Times New Roman throughout.
- Font sizes: chapter names 16 pt bold; headings 14 pt bold; normal text 12 pt.
- Line spacing 1.5 throughout (references: single spacing, see below).
- Page numbers at the bottom centre. Front matter in lower-case Roman numerals (i, ii, iii …), as in
  the template; chapters in Arabic numerals starting at 1.
- Table content 10 pt; table and figure captions 10 pt. Table captions ABOVE the table ("TABLE 1: …"),
  figure captions BELOW the figure ("FIGURE 1: …"), as in the template; number them consecutively.
- Each front-matter page and chapter starts on a new page with its title right-aligned in capitals
  over a thick horizontal rule, as in the template.
- References (Appendix A): heading "REFERENCES"; the list starts 2 lines below the heading; single
  spacing, justified; numbered in square brackets [1], [2] … in order of first citation; IEEE style.
  In the text: [1] on the same line before punctuation, with a space before the bracket; the same
  number is reused for the same source; several sources as [3], [4] or [3]-[5]; page numbers for
  quotes as [1, p. 3]. In the list, abbreviate to "et al." only with six or more authors.
  IEEE forms: book `[n] A. B. Surname, Title in Italics, xth ed. City: Publisher, Year.`;
  journal `[n] A. B. Surname, "Title," Abbrev. Journal in Italics, vol. x, no. x, pp. xx-xx, Mon. Year.`;
  conference `[n] A. B. Surname, "Title," in Proc. Conf. Name, City, Year, pp. xx-xx.`;
  standard `[n] Title of Standard, Standard number, Year.`;
  website `[n] Author/Organisation. (Year, Mon. Day). Title [Online]. Available: URL`;
  datasheet, report and thesis forms as in the attached IEEE guide.

## 3. Report structure (exactly the template's table of contents)

**Cover / title page** (template page 1): title "JAL-DRISHTI: Intelligent Water-Quality Monitoring
System for Indian Freshwater Sources" `[team may confirm title]`; "Capstone Project Report";
"End-Semester Evaluation"; "Submitted by:" then four lines `(<University Roll Number>) NAME`
`[TO FILL ×4]`; `[TO FILL: BE year and branch, e.g. "BE Fourth Year – BE CoE"]` (the template shows
"BE Third Year-BE CoE/CSE"; use the team's actual year); "CPG No: 109"; "Under the Mentorship of";
"Dr. Rajesh Kumar"; `[TO FILL: designation]`; second mentor only if the team names one; TIET logo
`[INSERT LOGO]`; "Computer Science and Engineering Department, Thapar Institute of Engineering and
Technology"; "December 2026".

**Front matter:** ABSTRACT (i) · DECLARATION (ii, template wording with the project title, mentor,
semester `[TO FILL]`, year 2026, roll-number/name/signature table, mentor counter-signature) ·
ACKNOWLEDGEMENT (iii, template wording; mentor Dr. Rajesh Kumar; Head of Department `[TO FILL]`) ·
TABLE OF CONTENTS · LIST OF FIGURES · LIST OF TABLES · LIST OF ABBREVIATIONS.

**Chapter 1 INTRODUCTION:** 1.1 Project Overview (3-4 pages) with 1.1.1 Technical terminology,
1.1.2 Problem statement, 1.1.3 Goal, 1.1.4 Solution · 1.2 Need Analysis (one page, with references) ·
1.3 Research Gaps (at least five, with references) · 1.4 Problem Definition and Scope · 1.5 Assumptions
and Constraints (as tables, like the template samples) · 1.6 Standards · 1.7 Objectives (approved by
mentor/panel) · 1.8 Methodology Used · 1.9 Project Outcomes and Deliverables · 1.10 Novelty of Work.

**Chapter 2 REQUIREMENT ANALYSIS:** 2.1 Literature Survey — 2.1.1 Related Work, 2.1.2 Research Gaps of
Existing Literature, 2.1.3 Detailed Problem Analysis (and the literature table in the template's
format: S. No., Roll Number, Name, Paper Title, Tools/Technology, Findings, Citation — about six papers
per team member, member names/roll numbers as placeholders), 2.1.4 Survey of Tools and Technologies
Used, 2.1.5 Summary (how our work builds on and differs from previous work) · 2.3 Software Requirements
Specification — 2.3.1 Introduction (2.3.1.1 Purpose, 2.3.1.2 Intended Audience and Reading Suggestions,
2.3.1.3 Project Scope), 2.3.2 Overall Description (2.3.2.1 Product Perspective, 2.3.2.2 Product
Features), 2.3.3 External Interface Requirements (2.3.3.1 User, 2.3.3.2 Hardware, 2.3.3.3 Software),
2.3.4 Other Non-functional Requirements (2.3.4.1 Performance, 2.3.4.2 Safety, 2.3.4.3 Security) ·
2.4 Cost Analysis · 2.5 Risk Analysis. (Keep the template's numbering, including the jump from 2.1 to 2.3.)

**Chapter 3 METHODOLOGY ADOPTED:** 3.1 Investigative Techniques (paragraphs only, NO table: name the
technique, justify it in the first paragraph, then the methodology — see section 12) · 3.2 Proposed
Solution · 3.3 Work Breakdown Structure · 3.4 Tools and Technologies Used.

**Chapter 4 DESIGN SPECIFICATIONS:** 4.1 System Architecture (block/component diagram) · 4.2 Design
Level Diagrams (data-flow, sequence, class/module, database schema, state diagram for alerts) ·
4.3 User Interface Diagrams.

**Chapter 5 IMPLEMENTATION AND EXPERIMENTAL RESULTS:** 5.1 Experimental Setup · 5.2 Experimental
Analysis — 5.2.1 Data (sources, cleaning, pruning, feature-extraction workflow), 5.2.2 Performance
Parameters · 5.3 Working of the Project — 5.3.1 Procedural Workflow (at least one page, with a
diagram), 5.3.2 Algorithmic Approaches Used (algorithms and pseudocode with explanation), 5.3.3 Project
Deployment (component and deployment diagrams), 5.3.4 System Screenshots · 5.4 Testing Process —
5.4.1 Test Plan, 5.4.2 Features to be Tested, 5.4.3 Test Strategy, 5.4.4 Test Techniques, 5.4.5 Test
Cases, 5.4.6 Test Results · 5.5 Results and Discussions (graphs, and comparison with related work) ·
5.6 Inferences Drawn · 5.7 Validation of Objectives.

**Chapter 6 CONCLUSIONS AND FUTURE DIRECTIONS:** 6.1 Conclusions · 6.2 Environmental, Economic and
Societal Benefits · 6.3 Reflections · 6.4 Future Work.

**Chapter 7 PROJECT METRICS:** 7.1 Challenges Faced · 7.2 Relevant Subjects · 7.3 Interdisciplinary
Knowledge Sharing · 7.4 Peer Assessment Matrix (template format, ratings 1-5, `[TO FILL by team]`) ·
7.5 Role Playing and Work Schedule · 7.6 Student Outcomes Description and Performance Indicators
(the template's SO table with SO 1.1, 1.2, 2.1, 2.2, 3.1, 3.3, 4.1, 4.3, 5.1, 5.2, 6.1, 6.2, 7.1; fill
the "Outcome" column only for SOs this project achieved, with project-specific evidence) ·
7.7 Brief Analytical Assessment.

**SUSTAINABLE DEVELOPMENT GOALS (SDG) MAPPING REPORT** (template page 7 format: CPG No, Project Title,
SDGs mapped with a paragraph each, Technologies Used) — see section 13.

**APPENDIX A: REFERENCES** · **APPENDIX B: PLAGIARISM REPORT** (`[TO ATTACH by team]`; write all text
originally, never copy sentences from sources).

## 4. Project identity

- Project: JAL-DRISHTI ("water vision"), an intelligent water-pollution monitoring system for Indian
  freshwater sources. CPG No. 109. Mentor: Dr. Rajesh Kumar, Computer Science and Engineering
  Department (CSED), TIET Patiala. Team: four students `[TO FILL names and roll numbers]`.
- Pilot location: Thapar Institute of Engineering and Technology campus, Patiala (one sensor node,
  device id `jd-node-01`).
- Timeline: the hardware node and a first SD-logging sketch plus a Firebase upload sketch existed
  from the mid-semester stage `[TO FILL: dates of the hardware phase]`. The full software system was
  built from 30 Oct 2026 to 1 Dec 2026 in 48 documented steps (S-00 to S-48), see section 10.7.
- Development method: a written software blueprint (the source of truth for every formula, threshold
  and interface), test-driven development for all deterministic code, two living records kept after
  every step (`architecture.md` = the system as built; `decisions.md` = an append-only log of 48 steps,
  155 decisions and 30 formal change proposals P-1 to P-30, each approved or rejected by the team),
  continuous integration on GitHub, and an AI coding assistant (Claude Code) used under these rules,
  with all physical work, approvals and reviews done by the team. `[Team: state how you describe the
  AI assistant's role in the report; be transparent.]`

## 5. Problem, need and goal (facts to build Chapter 1 on)

- Many Indian freshwater sources (tanks, ponds, wells, canals, campus supplies) are checked rarely and
  only by laboratory tests that are slow and costly; residents usually learn about bad water late, and
  official information is mostly in English. `[Support every general claim with a real cited source,
  for example WHO, CPCB, BIS, Jal Jeevan Mission reports; do not quote statistics without a source.]`
- Low-cost sensors can measure a few parameters continuously, but raw sensor numbers mean little to a
  resident; they need a clear, trustworthy answer in their own language, and alerts when something
  changes.
- Risk the project addresses directly: AI systems can produce confident but wrong statements; for
  drinking-water safety an AI must never decide or soften a verdict.
- Goal: a low-cost, end-to-end system that measures pH, TDS, turbidity and temperature every minute,
  judges each reading against India's drinking-water standard IS 10500:2012 with deterministic code,
  and communicates the result in English, Hindi and Punjabi through a dashboard, a Telegram bot with
  automatic alerts and PDF reports, with AI used only to explain, search documents, detect anomalies
  and forecast.
- Objectives (derived from the blueprint; `[team: confirm these are the mentor-approved objectives]`):
  1. Build a reliable sensor node (ESP32) that logs every minute, never loses data when Wi-Fi drops,
     and uploads to a cloud database.
  2. Build a deterministic processing pipeline: calibration, quality control, derived chemistry,
     IS 10500 compliance verdict and a Water Quality Index, with a single validated "structured result".
  3. Detect anomalies, name likely causes, classify pollution level and forecast parameters, always
     against baselines and without changing the verdict.
  4. Use generative AI to write plain-language reports and answer questions in EN/HI/PA, with a
     validator that rejects any invented number or softened verdict, and retrieval from official
     documents with citations.
  5. Deliver the results through a multilingual dashboard, a Telegram bot with rule-based alerts and
     multilingual PDF reports.
  6. Test and evaluate every part honestly, and deploy the system for use without a terminal.

## 6. Hardware and firmware (hardware is frozen; only firmware changed)

- Microcontroller: ESP32 development board (USB serial chip CH340), programmed in C++ with the Arduino
  framework using PlatformIO.
- Sensors (all analog except temperature) and pins: pH sensor module on GPIO33 (the module is powered
  from an AC adapter); TDS sensor module on GPIO35; turbidity sensor module on GPIO32; DS18B20 digital
  temperature probe (OneWire) on GPIO13; micro-SD card module on SPI with chip-select GPIO5.
  `[TO FILL: exact module models, photos, wiring diagram, and component costs]`
- Connectivity: Wi-Fi, 2.4 GHz only (a phone hotspot with "Maximize Compatibility"); college
  enterprise Wi-Fi with a login page cannot be used by the node.
- Firmware F01 (unified sketch, replacing the two legacy sketches):
  - non-blocking `millis()` scheduler; one reading per minute; raw millivolts AND converted values are
    stored, so calibration can be redone later in software;
  - time from the internet (NTP); no battery-backed clock, so each record carries `boot_id` +
    `millis()` and timestamps are back-filled after the first NTP sync; rows that never get a sync stay
    on the SD card as "untimed" (proposal P-17);
  - store-and-forward: every row is written to the SD card first; a sync pointer tracks what has been
    uploaded; after a Wi-Fi outage the backlog uploads in order without duplicates;
  - TDS converted with the standard module polynomial and temperature compensation;
  - a bit-field `quality_flag` per reading (1 pH out of range, 2 TDS out of range, 4 turbidity out of
    range, 8 temperature sensor error, 16 ADC saturated, 32 SD error recovered; the backend adds its
    own QC bits from 64 upwards);
  - Wi-Fi reconnect with back-off, task watchdog, SD re-mount;
  - uploads to Firebase with the FirebaseClient library (proposal P-16: the blueprint's
    Firebase_ESP_Client library is obsolete), signing in with the device's own Firebase account;
  - credentials in a git-ignored `config.h`; settings (device id, area id, TDS correction, boot id)
    in non-volatile storage (NVS).
- Firmware tests: it builds cleanly in CI (`pio run`, about 15 % RAM and 78 % flash used) and its pure
  logic (TDS conversion, flag bits, sync pointer, timestamp back-fill) has host-side unit tests
  (`pio test -e native`, 21 tests at S-10).
- Real behaviour observed: first real data end to end on 31 Oct 2026 (board on a 2.4 GHz hotspot →
  Firebase → ingestion → processing); typical tap-water readings pH about 7.5 (uncalibrated initial
  equation), TDS about 160-185 ppm (uncorrected), temperature about 22-25 °C, relative turbidity about
  0.5-1 %. On 30 Nov 2026 the node uploaded continuously and recovered by itself after hotspot drops.

## 7. Software architecture (end to end)

Data path: **sensor node → Firebase Realtime Database (cloud) → ingestion worker (Python, every 30 s)
→ SQLite processed store → processing pipeline (calibrate → quality control → derived chemistry →
IS 10500 compliance → WQI → analytics) → structured result → outputs (dashboard, Telegram bot and
alerts, PDF reports, generative-AI explanations).** The beginner's guide (attached) has the diagram;
redraw it professionally as Figure "System architecture".

### 7.1 Cloud data layer (F02)
- Firebase Realtime Database paths: `/readings/{device_id}/{ts}` (pH, pH_mV, TDS_ppm, tds_mV, temp_C,
  turb_pct, turb_mV, q; key = 10-digit epoch seconds; only that device may write, never delete; only
  the backend reads), `/devices/{id}/latest`, `/devices/{id}/meta` (area, location, firmware version),
  `/devices/{id}/calib`. Security rules are versioned in the repository and tested on the Firebase
  Emulator; public test mode was replaced at the start.
- Ingestion worker (Python, firebase-admin SDK, APScheduler): polls every 30 s, deduplicates by
  device id + timestamp, processes late back-filled rows in order and recomputes the affected window;
  also runs anomaly detection every 15 minutes, forecasts and a weekly retraining check.
  (Bug found on the hardware day and fixed in S-47: the scheduler ran polls in worker threads while the
  SQLite connection belonged to the main thread, so every poll after the first failed; each scheduled
  job now opens its own connection; a regression test runs every job from another thread.)
- SQLite store, tables: readings_raw, readings_clean, compliance, wqi, events, forecasts, subscribers,
  alerts_log, calibration_history, maintenance_log, llm_log. Timestamps stored as UTC epoch seconds,
  displayed in IST. Column names carry units (temp_c, tds_ppm, turb_rel …).

### 7.2 Structured result (F03)
One versioned, Pydantic-validated JSON record (schema 1.1.0) per reading or window: source label
(real / synthetic / public), device and area, reading values and raw millivolts, quality flags, window
statistics, derived values (each with basis and limitation), compliance table, overall verdict,
not-assessed list (never empty), WQI, events, forecasts. Every number in every output traces back to it.

### 7.3 Deterministic core
- **Calibration (F04):** pH = slope × V + offset from 2- or 3-point buffer fits (4.01, 6.86, 9.18);
  temperature compensation by the Nernst relation pH_T = 7 + (pH_cal − 7) × (T_cal + 273.15)/(T + 273.15)
  (P-5); TDS from the module polynomial with temperature compensation (comp = 1 + 0.02(T − 25)) and a
  linear correction against reference solutions; turbidity becomes "estimated NTU" only after a fit
  against references and only inside the calibrated range, otherwise it is "relative turbidity (%)";
  metrics MAE, RMSE, R², repeatability and drift; every calibration kept with operator and references;
  a command-line tool for the team. **No real calibration has been performed yet** (section 11).
- **Quality control (F05):** physical range checks (pH 0-14, TDS 0-5000 ppm, temperature 0-50 °C,
  turbidity 0-100 %); Hampel spike filter (window 7, ±3 × MAD); flatline detection (10 samples with
  near-zero standard deviation); rate-of-change limits per minute (pH 0.5, TDS 100 ppm, turbidity 20 %,
  temperature 1 °C); gap handling (only gaps under 5 minutes interpolated, for charts/ML only, marked);
  temperature plausibility 5-40 °C; daily per-sensor health score. Flags are per sensor bits; flagged
  rows are kept, never deleted, and cannot trigger an alert on their own. Thresholds live in
  `config/thresholds.yaml`, many marked PROVISIONAL until real logs exist.
- **Derived chemistry (F06):** electrical conductivity EC = TDS / k with one factor k = 0.5 used
  everywhere (P-11 fixed an inconsistency in the blueprint: 0.5 in one place, 0.65 in another);
  coarse salinity; theoretical dissolved-oxygen saturation by the Benson-Krause equation (a
  theoretical maximum, NOT a measurement of oxygen). Each value carries its basis and limitation text;
  a value is skipped, never guessed, when its input sensor is faulty.
- **IS 10500 compliance engine (F07):** per parameter ACCEPTABLE / PERMISSIBLE_ONLY / EXCEEDED /
  CANNOT_ASSESS from the versioned limits file `config/limits_is10500.json`: pH acceptable 6.5-8.5 with
  no relaxation; TDS acceptable ≤ 500 mg/L, permissible ≤ 2000 mg/L (only when no alternative source);
  turbidity acceptable ≤ 1 NTU, permissible ≤ 5 NTU, but "cannot assess" while turbidity is on the
  relative scale. Overall verdict = the worst parameter (P-1: NOT_ASSESSABLE when nothing can be
  assessed). The list of 44 IS 10500 parameters the node cannot measure (organoleptic, general, toxic,
  radioactive, pesticides, microbiological including E. coli and coliforms) is attached to every result
  as "requires laboratory testing" (P-12; "organic carbon" from a Kaggle dataset was removed because it
  is not an IS 10500 parameter). Fixed verdict sentences never use the word "safe". Worked example from
  the blueprint: pH 6.40, TDS 920, turbidity 6.5 NTU → EXCEEDED.
- **Water Quality Index (F08):** reduced-parameter weighted-arithmetic WQI from available, completely
  unflagged parameters: Qi = 100 × |Vi − Videal| / (Si − Videal), Videal = 7 for pH and 0 otherwise;
  Si = acceptable limit (pH 8.5, TDS 500, turbidity 1); K = 1/Σ(1/Si); Wi = K/Si; WQI = Σ(QiWi)/ΣWi.
  Classes: ≤25 Excellent, ≤50 Good, ≤75 Poor, ≤100 Very poor, >100 Unfit for drinking. Rolling 24 h
  average. Fixes approved as P-14/P-15: the absolute value (without it, pH below 7 gave a negative
  sub-index, making acidic water look better), Si = acceptable limit, and "not computable" with fewer
  than two usable parameters. Rule: the WQI is always shown after the verdict, never alone (the worked
  example's WQI is 42.4 "Good" while its verdict is EXCEEDED).

### 7.4 Analytics and machine learning
- **Anomaly and change-point detection (F11):** rolling z-score/Hampel, EWMA control chart, CUSUM,
  PELT change-point detection (ruptures), multivariate Isolation Forest (scikit-learn) and a drift
  detector, each against the device's own baseline (24 h compared with the previous 24 h in
  production). Events stored with type (spike, level shift, drift, sensor fault), time span, magnitude
  in baseline standard deviations, severity (low/moderate/high) and parameters. A synthetic
  event-injection harness inserts spikes (15 SD), steps (5 SD) and drifts (10 SD) into real logs to
  measure detection rate, false alarms and delay.
- **Likely cause (F12):** rule-based signatures from the blueprint (table §7.3) relative to the
  device baseline, with a confidence level, never a certain diagnosis. Categories: dissolved-salt input
  (saline or industrial discharge, groundwater mixing); surface runoff or sediment; acidic discharge or
  organic decay; alkaline or detergent-type discharge; thermal discharge or sensor placement effect;
  sensor fault (not pollution); possible sensor drift. Runoff is reported with low confidence because
  there is no rainfall data (P-23).
- **Pollution class (F13, rule-based):** Safe / Marginal / Polluted / Unsafe from the verdict and the
  WQI (P-22); advisory, dashboard only, after the verdict. "Safe" means within the acceptable limits
  for pH, TDS and turbidity only. The ML classifier part was dropped as future work (D-130).
- **Forecasting (F14):** PyTorch LSTM (1 layer, 32 units, dropout 0.2, learning rate 0.001, batch 64;
  on the node's data 10-minute steps, 48 inputs, 36 outputs = 6 hours), chronological train/validation/
  test split, scaling fitted on the training split, horizons 1-6 h, compared with three mandatory
  baselines (persistence, moving average, Holt-Winters via statsmodels) by MAE and RMSE per model and
  horizon; versioned model files; weekly retraining; forecasts stored hourly and shown as "forecast vs
  actual"; a forecast crossing a limit can raise only a WARNING (never CRITICAL) and only from models
  that beat the baseline. Results: section 10.5. The node itself has too little data (needs weeks), so
  forecasting is demonstrated on the synthetic demo and evaluated on public Indian river data.

### 7.5 Generative AI (F16-F20) — explains, never decides
- **LLM client:** one `LLMClient` interface with Google Gemini (model `gemini-3.5-flash-lite`, free
  tier, temperature 0.2, used for all runs) and Anthropic Claude (configured, `claude-opus-5-5`);
  model, token limits and timeouts in `config/llm.yaml`; every call logged in `llm_log` (hashes, not
  text). (P-20: no temperature is sent to Claude 5 models, which do not accept one.)
- **G1 plain-language reports (F16):** the blueprint's system prompt word for word — "1. Use ONLY facts
  in the provided JSON. Never add, change or estimate numbers. 2. Copy the field "verdict" exactly as
  the verdict. Do not soften or strengthen it. 3. Never claim water is safe unless verdict ==
  "ACCEPTABLE". Mention "not_assessed" items need laboratory testing. 4. Write in {language}, simple
  words, max {n} sentences. End with the standard disclaimer. 5. Output valid JSON: {headline,
  verdict_sentence, key_points[], advice[], limitations}" — plus "how to apply" details. A mandatory
  post-generation validator checks: every number appears in the input JSON, the verdict keyword is
  present and no other verdict is named, no "safe/drinkable" claim unless ACCEPTABLE (word lists in
  English, Hindi and Punjabi), the laboratory-testing mention, and the language/script (Devanagari for
  Hindi, Gurmukhi for Punjabi). One retry with the errors appended, then a fixed template report.
- **G2 conversational assistant (F17):** on Telegram (/ask or any message) and on the dashboard; the
  model may only call seven whitelisted, argument-validated tools: get_latest, get_trend,
  check_compliance, get_events, get_forecast, get_sensor_health, search_guidelines; answers may only use
  numbers the tools returned; "Can I drink it?" questions get a fixed facts block written by code first
  (verdict, each reading against its limit, advice), and the model may add only what is new; medical
  questions are refused and unrelated questions declined; per-user rate limits and a maximum number of
  tool calls.
- **G3 anomaly explainer (F18):** one or two sentences per event in the reader's language that keep the
  rule-chosen cause and say "likely"; checks reject a changed cause, a missing uncertainty word,
  invented numbers and "safe" claims; template fallback.
- **G4 document search, RAG (F19):** sources IS 10500:2012; WHO Guidelines for drinking-water quality
  (4th ed. with addenda), chapter 10; WHO TDS fact sheet (2022); WHO TDS background document
  (WHO/SDE/WSH/03.04/16); WHO pH background document (WHO/SDE/WSH/07.01/1); WHO turbidity review
  (WHO/FWC/WSH/17.01); CPCB Designated Best Use Water Quality Criteria; team notes. PDFs read with pypdf
  (P-26); chunks of 300-500 tokens with about 50 overlap and source/page metadata (84 chunks);
  multilingual embeddings `intfloat/multilingual-e5-small` (sentence-transformers); ChromaDB vector
  store; top 4 passages, minimum similarity 0.8, re-ranking; answers only from retrieved text with
  citations (document and page); low confidence → "not covered in the guidelines I have".
- **G5 sensor-health assistant (F20):** code derives each sensor's symptoms (QC flags, health score,
  calibration age, drift, missing data); the checks come only from a team-approved knowledge base
  (`config/maintenance_kb.yaml`); the LLM may only order them and give reasons (validated); the
  checklist goes to admins with a MAINTENANCE alert and into a maintenance log shown on the Admin page.
- Voice notes (F21) were dropped as future work.

### 7.6 Outputs
- **Dashboard (F09, Streamlit + Plotly):** twelve pages — Overview, Live Monitoring (auto-refresh every
  30 s), Historical Trends (IS 10500 limit lines, event overlay, forecast vs actual), IS 10500 Compliance
  (status table and laboratory list), Analytics (statistics, trend comparison, correlation, class
  distribution, events with likely causes and AI explanations), Forecasting, AI Assistant, Document
  Intelligence, Reports (PDF download and CSV export), Alerts (history and delivery), Calibration, Admin
  & Devices (settings, subscribers, maintenance log, model versions). Three interface languages
  (English, Hindi, Punjabi); a "Live database" / "Synthetic demo" switch; synthetic data always shows
  a red "SYNTHETIC DEMO DATA" banner; device status (online, offline) comes from timestamps, never faked.
- **Telegram bot and alert engine (F10, python-telegram-bot):** commands /start, /subscribe (area,
  language, consent), /status, /report (PDF), /trend (chart image, matplotlib), /ask, /language,
  /severity, /stop (unsubscribe and delete the record), /help; admin /broadcast, /mute (quiet mode),
  /stats. Severities INFO, WARNING, CRITICAL, MAINTENANCE. Rules (`config/thresholds.yaml`):
  EXCEEDED needs two consecutive confirming readings → CRITICAL; PERMISSIBLE_ONLY for 30 minutes →
  WARNING; cooldown 6 hours per rule; hysteresis (clears only when back inside the limit by a margin —
  pH 6.6-8.4, TDS ≤ 475 mg/L — for 30 minutes) → INFO "back to normal"; no data for 15 minutes →
  MAINTENANCE to admins; sensor-health warnings; forecast early warnings (WARNING only); escalation;
  quiet mode; daily summary at 08:00 IST; weekly PDF on Mondays; HTTP 429 back-off and 403 → subscriber
  marked blocked; every alert logged in `alerts_log`. **Test mode** is on: every alert, summary and
  broadcast goes only to the team's private test group, never to residents, until the team decides.
  Alert footnote: "Automated advisory from a single sensor node (pilot); not a substitute for
  laboratory testing." Privacy: only chat id, area, language, alert level and consent time are stored;
  nothing before "I agree"; chat ids hashed in logs. An SMS channel exists only as a disabled stub.
- **PDF reports (F22, ReportLab):** daily and weekly reports in English, Hindi and Punjabi with seven
  sections (measured inputs, derived chemistry, IS 10500 compliance and verdict, WQI, events and
  forecasts, laboratory-testing list, plain-language summary from G1); Noto Sans, Noto Sans Devanagari
  and Noto Sans Gurmukhi fonts with HarfBuzz text shaping so Indic letters join correctly (P-24); every
  number comes from the structured result.
- **Multilingual handling:** all fixed texts in three languages; engine words (verdicts, statuses,
  severities, event types, lab-test names, flags, dates) translated through one shared module; Hindi
  and Punjabi texts reviewed by AI (Gemini) and then by a native-speaker team member (25 Nov 2026, no
  corrections). The AI report keeps the English verdict keyword because the validator checks it.

### 7.7 Engineering and deployment
- Python 3.11; repository layout fixed by the blueprint; type hints and Pydantic models; constants
  only in versioned config files with their sources; units in variable names.
- Testing and CI: 1069 automated tests (pytest) passing at S-48, including Firebase security-rules
  tests on the Firebase Emulator; GitHub Actions runs three jobs on every push — pytest + ruff with the
  Firebase emulator, a gitleaks secret scan, and the firmware build + native tests; black formatting.
- Secrets never in the repository (`.env`, `config.h`, service-account key git-ignored and scanned);
  the Firebase service-account key stored outside the project folder.
- Deployment: (a) on a laptop (collector, bot and dashboard as separate programs; one-command start);
  (b) a free public link on Streamlit Community Cloud (P-30, S-48): the cloud app reads the node's
  readings from Firebase itself every 30 s, runs the Telegram bot in a background thread, and shows the
  same dashboard; a slim dependency set (no PyTorch/ChromaDB; every package pinned to the tested
  version) and a packed synthetic demo; keys stored in the platform's secrets. Limits: the free app
  sleeps after about 12 hours without visitors (wakes in 1-2 minutes on the next visit; no alerts while
  asleep); document search and forecast training run only in the laptop version. Hugging Face Spaces
  (P-29) was considered and dropped because Docker Spaces now need a paid plan. Public link:
  `[TO FILL: https://<name>.streamlit.app once the team publishes it]`.

## 8. Data used (label every dataset correctly)

- **Real data:** readings from the project's own node (pilot, TIET campus): 3 readings on 31 Oct 2026;
  about 100+ readings on 30 Nov 2026 including tap water, a salt test and a vinegar test. Not enough for
  model training or detector evaluation.
- **Synthetic data:** a 30-day demo generated by `scripts/make_demo_data.py` with a daily cycle and
  scripted events (acid discharge → EXCEEDED, runoff, a pH spike, a salt step → PERMISSIBLE_ONLY),
  processed by the real pipeline, with synthetic calibrations labelled as such, LSTM forecasts and a
  replay of the real alert engine (15 alerts, 45 messages recorded, none sent). Used for demos, tests and
  the G1 evaluation inputs; never for claimed accuracy.
- **Public data (prototyping only):** Kaggle "water potability" dataset (3276 rows; not used for
  claims); Kaggle `durvadongre/water-quality-india` hourly data from Indian river stations (CC BY-SA 4.0,
  Sep 2025-Mar 2026, CPCB-style station codes, used for the forecasting evaluation); a processed
  CPCB-NWMP 2024 dataset of 683 lake/pond/tank stations (Mendeley Data, DOI 10.17632/6rhkyn9phm.2).

## 9. Feature list and status (25 planned features)

| ID | Feature | Priority | Status |
|---|---|---|---|
| F00 | Project setup (repo, CI, setup checker) | Must | IMPLEMENTED |
| F01 | Unified firmware | Must | PROTOTYPE (runs on the board and uploads; acceptance tests pending) |
| F02 | Cloud data layer | Must | IMPLEMENTED |
| F03 | Structured result schema | Must | IMPLEMENTED |
| F04 | Calibration service | Must | PROTOTYPE (maths and tools tested; real calibration pending) |
| F05 | Quality-control pipeline | Must | IMPLEMENTED |
| F06 | Derived chemistry | Must | PROTOTYPE (oxygen table check pending) |
| F07 | IS 10500 compliance engine | Must | PROTOTYPE (built and tested incl. the worked example; real calibrated data pending) |
| F08 | Water Quality Index | Must | IMPLEMENTED |
| F09 | Dashboard | Must/Should | IMPLEMENTED |
| F10 | Telegram bot and alert engine | Must | PROTOTYPE (every command checked live; real CRITICAL alert seen; recovery check pending) |
| F11 | Anomaly and change-point detection | Should | PROTOTYPE (real-log evaluation pending) |
| F12 | Source attribution (rules) | Should | IMPLEMENTED |
| F13 | Pollution classification | Should | IMPLEMENTED (rule-based); ML part FUTURE WORK |
| F14 | LSTM forecasting | If time | PROTOTYPE (evaluated on public data; node data insufficient) |
| F15 | COD proxy | If time | FUTURE WORK (no laboratory COD data) |
| F16 | LLM client and G1 reports | Must | IMPLEMENTED |
| F17 | Conversational assistant (G2) | Should | IMPLEMENTED |
| F18 | Anomaly explainer (G3) | Should | PROTOTYPE (no real-model evaluation yet) |
| F19 | Document search, RAG (G4) | Should | PROTOTYPE (retrieval measured; groundedness grading pending) |
| F20 | Sensor-health assistant (G5) | Should | PROTOTYPE |
| F21 | Voice notes (G6) | If time | FUTURE WORK |
| F22 | PDF reports EN/HI/PA | Should | IMPLEMENTED |
| F23 | Testing and evaluation | Must | PARTIAL |
| F24 | Hardening and handover (incl. deployment) | Must | PARTIAL |

Summary: 11 IMPLEMENTED, 10 PROTOTYPE, 2 PARTIAL, 2 FUTURE WORK (plus the ML part of F13).

## 10. Results (use exactly these numbers; make graphs where useful)

### 10.1 Automated testing
1069 tests pass (pytest, Python 3.11) as of 1 Dec 2026; CI green on GitHub (three jobs). Test levels:
unit tests with hand-computed values for every deterministic module (calibration, QC, chemistry
including Benson-Krause against a published table, compliance including the worked example, WQI,
alert rules, validator incl. adversarial cases such as an invented number, a softened verdict, a "safe"
claim and a missing laboratory mention); integration tests (pipeline, ingestion with late and duplicate
rows, bot handlers, dashboard pages in three languages); Firebase rules on the emulator; firmware host
tests; GenAI tests with scripted (mocked) LLM answers, so normal runs make no paid API calls.

### 10.2 Plain-language reports (G1), blueprint §8.9 targets: first-try validator pass > 95 %, verdict fidelity 100 %
Inputs: 34 results (3 real readings + 31 synthetic readings chosen to cover every verdict) × 3
languages = 102 reports; model gemini-3.5-flash-lite (free tier).
- Run 1 (25 Nov 2026): first try 28/55 answered (51 %); 47 API failures ("503 overloaded"). Cause of
  27 failures: the model returned `limitations` as a one-item list instead of one string (a format slip,
  not wrong content). Fixed in the prompt; the validator was not relaxed.
- Run 2: 39/40 (98 %) on the 40 reports the API answered; the free tier's daily limit ran out midway.
- **Run 3 (the result to quote): all 102 answered; first try 93/102 = 91 % (below the 95 % aim); 7 more
  passed after the one retry; 2 fell back to the template; verdict fidelity 100 % (102/102).** By
  language first try: English 34/34, Hindi 28/34, Punjabi 31/34. All 9 failures were Hindi/Punjabi
  texts written mostly in English (17-30 % of letters in the right script), caught by the validator; no
  reader ever received a wrong number, another verdict or the wrong language. The prompt was not tuned on
  the same cases afterwards (that would overstate the result).

### 10.3 Assistant tool-call correctness (G2), 14 Nov 2026
21 questions with known correct tools and arguments (all seven tools, three languages): right tool
21/21 (100 %), right tool and arguments 21/21 (100 %). Limits: small set written by the developers;
first turn only; one model.

### 10.4 Document search (G4)
Retrieval hit rate 29/36 = 81 % (English 24/26, Hindi 3/6, Punjabi 2/4); correctly refused 7/8
questions the documents do not cover. 44 real answers generated for the groundedness check (43 answers,
1 fixed "could not answer reliably"; all 8 off-topic questions declined); the team's manual groundedness
grading is pending. Limits: questions and threshold chosen by the developers on the same set
(optimistic); Hindi/Punjabi retrieval weaker.

### 10.5 Forecasting (F14) on public Indian river data (prototyping only, not this project's water)
Five stations chosen by a fixed rule before any model ran (≥ 3000 rows, ≤ 10 % repeated hours, five
longest, ≤ 2 per state); hourly steps, 48 in, 6 out; ~180 days (16 Sep 2025-15 Mar 2026) per station.
Number of stations (of 5) where the LSTM had lower test RMSE than each baseline:

| Target | Horizon | vs persistence | vs moving average | vs Holt-Winters |
|---|---|---|---|---|
| pH | 1 h | 0 | 4 | 1 |
| pH | 3 h | 2 | 3 | 2 |
| pH | 6 h | 3 | 3 | 3 |
| TDS (from conductivity) | 1 h | 0 | 1 | 0 |
| TDS (from conductivity) | 3 h | 1 | 3 | 2 |
| TDS (from conductivity) | 6 h | 3 | 3 | 4 |

Reading: the LSTM never beat persistence at 1 h, beat it at 6 h on 3 of 5 stations for each target,
and Holt-Winters was often as good or better — a negative/mixed result to report honestly.
Example (station JH/11812, pH, test RMSE): persistence 0.105 / 0.221 / 0.346, Holt-Winters 0.115 /
0.193 / 0.263, LSTM 0.133 / 0.207 / 0.261 at 1 / 3 / 6 h. Per-station MAE/RMSE tables are in
`docs/evaluation.md` (attached) — use them for a results table and a grouped bar chart.

### 10.6 Live hardware and alert results (30 Nov 2026)
- Live readings appeared on the dashboard within about 1 minute of measurement; verdict ACCEPTABLE in
  tap water.
- Automatic MAINTENANCE alert "no data for 15 minutes" (caused by the worker bug, see 7.1) and its INFO
  recovery were sent to the test group.
- Vinegar test: pH fell to about 4.5; the first two sudden readings were flagged as jumps (by design);
  a CRITICAL "pH limit exceeded" alert reached the Telegram test group at 16:05 (2 of the 3 language
  messages delivered; one failed while the laptop's hotspot connection dropped).
- Salt test: a pinch of salt raised TDS only from about 175 to about 250 ppm (below 500), so correctly
  no WARNING.
- The bot's commands, languages, PDF and broadcast were checked live by the team (25 Nov 2026).
- `[INSERT FIGURES: dashboard Live Monitoring screenshot with real readings; Telegram CRITICAL alert
  screenshot; vinegar-test pH graph]`

### 10.7 Timeline (for the work schedule / Gantt chart)
30 Oct 2026: project setup, structured result, cloud layer, calibration, QC, chemistry, compliance,
WQI, firmware (S-00-S-11). 31 Oct: firmware on hardware, first real data end to end, dashboard, LLM
reports, alerts and bot, classification, anomaly detection, PDF reports, assistant, sensor-health
assistant (S-12-S-22). 1-2 Nov: anomaly explainer, forecasting, document search, handover, first real AI
runs, dashboard redesign (S-23-S-31). 13-14 Nov: citations, translation reviews, re-planning for no lab
access, evaluations (S-32-S-40). 24-25 Nov: full Hindi/Punjabi outputs, G1 evaluation, Telegram setup
and live check, native-speaker review, rating/survey sheets (S-41-S-46). 30 Nov-1 Dec: hardware day,
worker fix, first real alert, free cloud deployment (S-47-S-48). `[TO FILL: team roles per member and
the hardware/mid-semester phase dates]`

## 11. Limitations and pending work (state these honestly)

- **No sensor calibration yet**: the team had no pH buffer solutions, TDS reference solution or
  laboratory access; pH uses the initial equation, TDS is flagged "uncorrected", turbidity stays on the
  relative scale (no turbidimeter or formazin standards, so no NTU curve). Verdicts on real data are
  therefore indicative. Planned: buffers 4.01/6.86/9.18 and a 342 ppm or 1413 µS/cm standard.
- Detector evaluation on real logs not yet done (needs a long logging session; the harness is ready).
- Forecasting on this node needs weeks of continuous data; not possible within the project timeline.
- G1 first-try pass 91 % (aim 95 %); groundedness grading, native-speaker numeric ratings (20 Hindi +
  20 Punjabi outputs) and the 5-10 person readability survey are not done (sheets are prepared).
- Single node; frozen hardware; no battery-backed clock; dependence on a 2.4 GHz hotspot; IS 10500
  covers dozens of parameters, the node measures only four.
- Free tiers: Gemini quota and "503 overloaded" errors; Streamlit Cloud sleeps without visitors.
- Alerts remain in test mode (team group only) until calibration and the recovery test are done.
- The firmware acceptance tests (Wi-Fi outage, SD removal, power cycles) and the real recovery alert are
  scheduled for the remaining hardware day.

## 12. Methodology guidance for Chapter 3

- **Investigative technique: EXPERIMENTAL** (justify in the first paragraph): the project tests
  hypotheses with controlled comparisons and measured dependent variables — LSTM forecasts against
  control baselines (persistence, moving average, Holt-Winters) on a chronological test split
  (independent variable: model and horizon; dependent: MAE/RMSE); detectors on real logs with and
  without injected events (control vs injected; detection rate, false-alarm rate, delay); the G1
  validator pass rate and verdict fidelity on a fixed set of 102 reports; tool-call accuracy on a fixed
  question set; retrieval hit rate on a fixed question set. Then describe the methodology in paragraphs
  (no table in 3.1, as the template requires).
- Proposed solution, WBS (firmware, cloud, core, analytics, GenAI, outputs, testing, deployment) and
  tools (section 15).
- Design decisions worth explaining (each was a formal proposal approved by the team): P-1 verdict
  when nothing is assessable; P-2 Firebase Admin SDK; P-5 pH temperature compensation once, in
  calibration; P-6 pH-TDS probe interference test (analog TDS probes can disturb pH readings in the same
  container); P-8 backend quality-flag bits; P-10 never store invented values; P-11 one EC/TDS factor;
  P-12 not-assessed list from the IS 10500 tables; P-13 how QC flags affect compliance; P-14/P-15 WQI
  fixes; P-16 FirebaseClient library; P-17 timestamps without a clock; P-18 relative turbidity formula;
  P-22 rule-based class; P-23 runoff without rainfall data; P-24 Indic text shaping; P-25 maintenance
  log; P-26 pypdf; P-28 alert footnote wording; P-29/P-30 free cloud hosting.

## 13. SDG mapping (template page 7 format)

Suggested (write one paragraph each, specific to this project): **SDG 6 Clean Water and Sanitation**
(primary: continuous monitoring of drinking-water quality against IS 10500, early alerts);
**SDG 3 Good Health and Well-Being** (earlier warning of unsafe water, laboratory-testing guidance,
refusal of medical advice); **SDG 9 Industry, Innovation and Infrastructure** (low-cost IoT + cloud +
AI infrastructure, open tools); **SDG 11 Sustainable Cities and Communities** (community-level
information in local languages). Technologies used: ESP32 IoT sensing, Firebase cloud, Python data
pipeline, machine learning (anomaly detection, LSTM), generative AI with validation and RAG, Streamlit
dashboard, Telegram alerts, multilingual PDF reports. CPG No: 109.

## 14. Known sources (verify each before citing; add real papers for the literature survey)

Standards and official documents:
- Bureau of Indian Standards, Drinking Water — Specification (Second Revision), IS 10500:2012.
- World Health Organization, Guidelines for Drinking-water Quality, 4th ed. incorporating the first
  and second addenda, Geneva, 2022 (chapter 10, Acceptability aspects).
- WHO, Total dissolved solids: chemical fact sheet, 2022.
- WHO, Total dissolved solids in drinking-water, background document WHO/SDE/WSH/03.04/16, 2003.
- WHO, pH in drinking-water, background document WHO/SDE/WSH/07.01/1, 2007.
- WHO, Water quality and health — review of turbidity, WHO/FWC/WSH/17.01, 2017.
- Central Pollution Control Board, Designated Best Use Water Quality Criteria.
- APHA, Standard Methods for the Examination of Water and Wastewater (oxygen solubility table, 4500-O)
  `[VERIFY edition]`.
Methods (verify details):
- B. B. Benson and D. Krause, "The concentration and isotopic fractionation of oxygen dissolved in
  freshwater and seawater in equilibrium with the atmosphere," Limnol. Oceanogr., vol. 29, no. 3,
  pp. 620-632, 1984.
- F. R. Hampel, "The influence curve and its role in robust estimation," J. Amer. Statist. Assoc.,
  vol. 69, no. 346, pp. 383-393, 1974.
- E. S. Page, "Continuous inspection schemes," Biometrika, vol. 41, no. 1/2, pp. 100-115, 1954 (CUSUM).
- S. W. Roberts, "Control chart tests based on geometric moving averages," Technometrics, vol. 1,
  no. 3, pp. 239-250, 1959 (EWMA).
- R. Killick, P. Fearnhead and I. A. Eckley, "Optimal detection of changepoints with a linear
  computational cost," J. Amer. Statist. Assoc., vol. 107, no. 500, pp. 1590-1598, 2012 (PELT).
- F. T. Liu, K. M. Ting and Z.-H. Zhou, "Isolation forest," in Proc. 8th IEEE Int. Conf. Data Mining
  (ICDM), Pisa, 2008, pp. 413-422.
- S. Hochreiter and J. Schmidhuber, "Long short-term memory," Neural Comput., vol. 9, no. 8,
  pp. 1735-1780, 1997.
- P. R. Winters, "Forecasting sales by exponentially weighted moving averages," Manage. Sci., vol. 6,
  no. 3, pp. 324-342, 1960 (Holt-Winters).
- P. Lewis et al., "Retrieval-augmented generation for knowledge-intensive NLP tasks," in Advances in
  Neural Information Processing Systems 33 (NeurIPS), 2020.
- L. Wang et al., "Multilingual E5 text embeddings: a technical report," arXiv:2402.05672, 2024.
- A weighted-arithmetic WQI reference, e.g. S. Tyagi, B. Sharma, P. Singh and R. Dobhal, "Water
  quality assessment in terms of water quality index," Amer. J. Water Resour., vol. 1, no. 3, pp. 34-38,
  2013 `[VERIFY]`.
Datasets: Kaggle "Water Potability"; Kaggle `durvadongre/water-quality-india` (CC BY-SA 4.0); Mendeley
Data CPCB-NWMP 2024 processed dataset, DOI 10.17632/6rhkyn9phm.2.
Software (cite official documentation websites with access dates): ESP32/Espressif, PlatformIO,
Firebase Realtime Database and security rules, SQLite, pandas, NumPy, SciPy, Pydantic, APScheduler,
scikit-learn, ruptures, statsmodels, PyTorch, Google Gemini API, Anthropic Claude API,
sentence-transformers, ChromaDB, pypdf, Streamlit, Plotly, python-telegram-bot, ReportLab, HarfBuzz,
Noto fonts, GitHub Actions, pytest, ruff, black, gitleaks, Streamlit Community Cloud.
Literature survey topics to search (real papers only, 2015-2026 preferred): IoT/low-cost sensor water
quality monitoring (ESP32/Arduino, pH/TDS/turbidity); Indian water-quality monitoring and WQI studies;
anomaly/change-point detection in water-quality time series; LSTM and deep learning for water-quality
forecasting compared with baselines; LLMs and RAG for environmental or public-health information,
hallucination and output validation; multilingual (Indian-language) information delivery; Telegram or
SMS alerting for environmental monitoring.

## 15. Tools and technologies (for 2.1.4 and 3.4)

Hardware: ESP32, analog pH/TDS/turbidity modules, DS18B20, micro-SD module. Firmware: C++ (Arduino
framework), PlatformIO, FirebaseClient, OneWire/DallasTemperature, NTP, NVS (Preferences). Cloud and
data: Firebase Realtime Database + security rules + Emulator Suite, firebase-admin, SQLite. Backend:
Python 3.11, pandas, NumPy, SciPy, Pydantic, PyYAML, python-dotenv, APScheduler. ML: scikit-learn,
ruptures, statsmodels, PyTorch (CPU). GenAI: Google Gemini (gemini-3.5-flash-lite), Anthropic Claude
(configured), sentence-transformers (multilingual-e5-small), ChromaDB, pypdf. Outputs: Streamlit, Plotly,
python-telegram-bot, matplotlib, ReportLab, HarfBuzz (uharfbuzz), Noto fonts. Quality: pytest, ruff, black,
gitleaks, GitHub Actions, Git/GitHub. Deployment: laptop; Streamlit Community Cloud (free tier).

## 16. Other sections — content hints

- **Assumptions (table):** the node sits in fresh water with the probes submerged; a 2.4 GHz network
  without a login page is available near the node; residents use Telegram; the laptop or the cloud app
  is reachable for collection; IS 10500:2012 limits as entered and accepted by the team are correct;
  synthetic data is only for demos/tests; laboratory tests remain necessary for unmeasured parameters.
- **Constraints (table):** frozen hardware (no new sensors, no RTC); only four parameters measured; no
  laboratory access or calibration standards during the project; zero budget (free tiers only); free-tier
  API quotas; hotspot reliability; academic timeline (no weeks-long logging).
- **Standards (1.6):** IS 10500:2012; WHO GDWQ; CPCB criteria; APHA Standard Methods (oxygen solubility);
  IEEE citation style; SRS structure in the style of IEEE 830; PEP 8 (enforced by ruff/black); JSON
  Schema for the structured result.
- **Novelty (1.10):** deterministic verdict + validated generative-AI explanation (a validator that
  blocks invented numbers, softened verdicts and false "safe" claims, with template fallback);
  three-language (English/Hindi/Punjabi) reports, alerts and dashboard including correctly shaped Indic
  PDFs; RAG answers from Indian and WHO standards with citations; store-and-forward firmware with
  timestamp back-fill; honest labelling of synthetic/public/real data and baseline-first ML reporting;
  a complete low-cost, zero-software-cost pipeline from sensor to Telegram alert, deployable free.
- **Cost analysis (2.4):** software cost ₹0 (open-source tools; free tiers of Gemini, Firebase
  `[VERIFY: Firebase plan]` and Streamlit Community Cloud); hardware `[TO FILL: itemised component
  costs]`; optional calibration consumables (pH buffer powder set, TDS standard, distilled water,
  syringe) `[TO FILL: prices]`.
- **Risk analysis (2.5):** sensor drift or wrong readings (QC flags, calibration, sensor-health
  checklist); network loss (SD store-and-forward); AI hallucination (validator, template fallback, golden
  rule); alert fatigue or false alarms (two-reading confirmation, cooldown, hysteresis, test mode);
  secret leakage (git-ignore, gitleaks, platform secrets); free-tier limits (fallbacks, pacing);
  privacy (minimal data, consent, deletion on /stop, hashed ids in logs).
- **Challenges faced (7.1, real):** an obsolete Firebase firmware library (P-16); timestamps without a
  clock (P-17); an inconsistent EC/TDS factor in the blueprint (P-11); a WQI formula that rewarded acidic
  water (P-14); pH-TDS probe interference risk (P-6); joining Hindi/Punjabi letters in PDFs (P-24); LLM
  free-tier 503 errors and daily limits; the G1 JSON format slip; translations needing review; a
  scheduler/SQLite threading bug found only on real hardware; no laboratory access for calibration;
  choosing a free cloud host after Hugging Face became paid.
- **Relevant subjects (7.2):** `[TO FILL with the team's actual TIET course names]` — e.g. embedded
  systems/IoT, computer networks, database management, machine learning, deep learning, natural language
  processing, software engineering, cloud computing, data structures and algorithms, statistics.
- **SO mapping (7.6):** give evidence per SO, e.g. 1.1 identifying the problem of slow, English-only
  water-quality information; 1.2 calibration, statistics (Hampel/MAD, CUSUM, PELT), WQI and forecasting
  maths; 2.1 designing and building the IoT + cloud + AI prototype; 2.2 zero-budget design trade-offs
  (free tiers, slim cloud build); 3.1 this report and the engineering records; 4.1 safety-first AI rules,
  privacy and honest labelling; 4.3 environmental and societal context (SDG 6); 5.1/5.2 proposals and
  team approvals, task split; 6.1/6.2 the experiments and their interpretation (including negative
  results); 7.1 learning new tools (PlatformIO, Firebase rules, RAG, PyTorch, Streamlit Cloud).
- **Figures to include (with numbered captions):** system architecture; hardware block/wiring diagram
  `[team photo]`; firmware flowchart (read → SD → upload → sync pointer); data-flow diagram of the
  pipeline; database schema; structured-result structure; alert state machine (normal → confirming →
  CRITICAL/WARNING → cooldown → recovery); G1 generate-validate-retry-fallback flowchart; RAG pipeline;
  assistant tool-calling sequence; deployment diagram (laptop and Streamlit Cloud); dashboard screenshots
  (Overview, Live Monitoring, Compliance, Analytics, Forecasting, Alerts) `[team to capture]`; Telegram
  alert screenshots `[team]`; forecasting results chart (from section 10.5); G1 results chart (section 10.2).
- **Abbreviations:** ADC, AI, API, CI, CPCB, CSED, CUSUM, DO, EC, ESP32, EWMA, G1-G5, GenAI, HT (human
  task), IoT, IS, IST, JSON, LLM, LSTM, MAD, MAE, ML, NTP, NTU, NVS, PDF, PELT, ppm, QC, RAG, RMSE, RTC,
  SD, SDG, SO, SQL, SRS, TDS, TIET, UI, WHO, WQI.

## 17. Before you finish

- Check every number against sections 6-11 and the attached `docs/evaluation.md`.
- Check every figure/table is numbered, captioned (10 pt), referred to in the text and listed in the
  List of Figures/Tables.
- Check every citation number has a reference and every reference is cited; mark unverifiable details
  `[VERIFY]`.
- List all `[TO FILL]`, `[INSERT FIGURE]` and `[VERIFY]` placeholders at the end of your reply so the
  team can complete them.
