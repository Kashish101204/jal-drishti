# JAL-DRISHTI — Evaluation results

Real results only (CLAUDE.md §8, F23). Synthetic data may test a pipeline, never support a claimed
accuracy; nothing measured on synthetic data is recorded here. Each section names the data used.
Blueprint §11 lists the test levels; §8.9 the GenAI metrics.

| Test level (§11) | Status |
|---|---|
| Unit (deterministic modules) | Automated in `tests/`; counts in `decisions.md` step records |
| Integration / offline | Emulator and offline tests in CI; physical offline test is HT-21 |
| Sensor validation (MAE, RMSE, R², repeatability, drift) | Pending calibration measurements (HT-11 to HT-13) |
| Detector tests (detection rate, false alarms, delay) | Pending real logs (HT-27); harness ready |
| ML (vs baselines) | Not started (F13 ML part, F14) |
| GenAI (number consistency, verdict fidelity, translation) | Pending the API key (HT-24) and approval for the 100+ run |
| Alerts (test Telegram group) | Pending HT-25 / HT-26 |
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
