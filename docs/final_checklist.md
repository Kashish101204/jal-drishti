# Final checklist (blueprint §13.2)

Status on 2026-11-14. "Done" means it was checked and the evidence is named. "Team" means it needs hardware, an
account, people, or physical work that the coding assistant cannot do, and it has not been reported as done.

| §13.2 item | Status | Evidence, or what is left |
|---|---|---|
| Firmware passes the offline test; credentials out of the repository | Part | Builds and host tests run in CI; secrets scan runs in CI; `config.h` and `.env` are git-ignored. **Team:** the §3.4 acceptance tests (HT-21). |
| Calibration coefficients and reference data stored and documented | Part | Calculations, storage and tools are built and tested. **Team:** buffer and reference-solution measurements, no lab needed (HT-15, HT-11, HT-12, HT-14); turbidity stays relative (no turbidimeter, HT-13). |
| Every number in every output traces to the structured result | Done | Tests for G1, the PDF, alerts and the assistant (`test_reports_pdf.py`, `test_genai_report.py`, `test_assistant.py`). |
| Verdicts come only from the IS 10500 engine; laboratory list always shown | Done | `test_compliance.py`, `test_dashboard.py`; ML and AI code never writes a verdict. |
| ML results reported against baselines, including negative results | Part | Forecasting on public Indian river data, against 3 baselines, with the LSTM's losses reported (`docs/evaluation.md`). **Team:** one logging session for the detectors (HT-27). Forecasting on this node is not possible within the project (no multi-day logging; HT-30). |
| GenAI validator pass rate, translation ratings and RAG groundedness measured | Part | Retrieval hit rate measured; assistant tool-call correctness measured on Gemini (21/21); G1 validator pass on the first try 93/102 (91 %, aim 95 %) and verdict fidelity 100 % (S-46, all 102 answered); groundedness answers written. Hindi and Punjabi native-speaker reviewed (HT-23, 2026-11-25). **Team:** grade the groundedness sheet (HT-33); ratings of 20 Hindi + 20 Punjabi outputs (HT-35) and the readability survey (HT-36), sheets ready (S-46). |
| Telegram alerts demonstrated live, with cooldown, recovery and delivery log | Part | Bot and test group set up (HT-25); every command checked live on the SYNTHETIC demo (HT-26 step 0, 2026-11-25). **Team:** real-sample alert, cooldown and recovery on the hardware day (HT-26 steps 2-3). |
| Report updated: each feature marked; public and synthetic data labelled | Part | `architecture.md` section 4 is the source for those labels, and the data is labelled throughout. **Team:** the project report itself. |
| Demo video recorded as a fallback | Not yet | `docs/demo_script.md` is ready; most of it runs without hardware or accounts. **Team:** record it. |

## Standards and limits (§13.2)

| Check | Status |
|---|---|
| IS 10500:2012 values | Table 1 limits and the not-assessed names were checked against the text; accepted by the team. Any later BIS amendments are not included. |
| WQI class boundaries | Not checked against a primary source. |
| Benson-Krause coefficients | Not checked against a primary source (HT-17). |
| API free-tier and pricing terms | Hosting checked on 2026-11-30 (S-48): Hugging Face Docker Spaces now need a paid plan (their docs); Streamlit Community Cloud is free (docs: one private app at a time, apps from private repositories can be made public; forum posts: sleep after about 12 h without visitors). LLM API terms not checked. |

## Features

| Status | Features |
|---|---|
| IMPLEMENTED | F00, F02, F03, F05, F08, F09, F12, F13 (rule-based), F16, F17, F22 |
| PROTOTYPE: built and tested, real-world check pending | F01, F04, F06, F07, F10, F11, F14, F18, F19, F20 |
| PARTIAL | F23 (tests done; team ratings and live results pending), F24 (handover and fresh-clone check done; team items above remain) |
| FUTURE WORK: dropped by the team, 2026-11-02 | F13 ML classifier, F15 COD proxy, F21 voice notes, SMS adapter demo, OTA updates |

## Fresh-clone check

Done again on 2026-11-14 with commit 714953c (after the S-31 to S-37 changes), in an empty folder, following
only the README and with no `.env`: install clean, `pip check` clean, 1012 tests passed, ruff clean, all
public documents and datasets downloaded, search index built (84 chunks), the 30-day demo built with three LSTM
models trained, dashboard health "ok". About 25 minutes in total, 20 of them installing.
First check: 2026-11-02, commit c7d5619 (900 tests passed; one download needed a retry).
