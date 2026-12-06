# Structured result schema (F03)

The structured result is the single source of truth for every output (blueprint §2).
The code is in `backend/structured_result.py`. These files are for readers who do not use Python:

| File | What it is |
|---|---|
| `structured_result.schema.json` | JSON Schema generated from the code (`python -m scripts.export_schema`). A test fails if it is stale. |
| `structured_result.example.json` | A **synthetic** example (`"source": "synthetic"`) built from the blueprint §6.1 worked example. It is not a real measurement. |

About the example:

- pH 6.40 is EXCEEDED and TDS 920 is PERMISSIBLE_ONLY, so the overall verdict is EXCEEDED.
- Turbidity 6.5 is still on the relative scale, so its status is CANNOT_ASSESS.
- `wqi` is `null` because the WQI formula is decided in F08 (project rules §9 item 4).
- EC uses the single factor k = 0.5 decided in F06 (P-11): 920 / 0.5 = 1840 uS/cm.
- The compliance rows, verdict and not-assessed list are produced by the F07 engine itself (a test
  keeps them identical); the list is the IS 10500:2012 list of P-12.
- The window stats, the event and the forecast are invented, to show the shape of those fields.

Schema version: **1.1.0** (1.1.0 added the backend quality_flag bits from 64 up, F05 / P-8).
