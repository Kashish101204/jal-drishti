# Configuration

Versioned, non-secret configuration (blueprint §12.1, project rules §6). Files are added by the
feature that first needs them:

| File | Added in | Contents |
|---|---|---|
| `limits_is10500.json` | F07 | IS 10500:2012 acceptable / permissible limits (verify against the standard) |
| `thresholds.yaml` | F05 / F10 | QC and alert thresholds |
| `areas.json` | F10 | Areas offered on /subscribe |
| `chemistry.yaml` | F06 | The single EC<->TDS factor (P-11) |
| `llm.yaml` | F16 | LLM model, effort, max tokens, timeout, G1 settings (§8.1) |

Secrets never go here; they live in `.env` (names listed in `.env.example`).
