# JAL-DRISHTI

Intelligent water-pollution monitoring for Indian freshwater sources. CPG 109, TIET Patiala.

- **What exists right now and how to run it:** [architecture.md](architecture.md)
- **Every step and decision:** [decisions.md](decisions.md)
- **Rules for working in this repo:** [CLAUDE.md](CLAUDE.md)
- **Design source of truth:** `docs/blueprint/JAL-DRISHTI_Software_Blueprint.pdf`

Handover: [docs/final_checklist.md](docs/final_checklist.md) (what is done, what only the team can do),
[docs/demo_script.md](docs/demo_script.md) (the demo), [docs/evaluation.md](docs/evaluation.md) (measured results).

## Quick start (Windows; on Linux or macOS use `source .venv/bin/activate`)

Needs Python 3.11. No keys or hardware are needed for any of this.

```
py -3.11 -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
pytest                                   # the emulator tests skip without Java and the Firebase CLI
ruff check .

python -m scripts.fetch_public_sources   # documents and public data (git-ignored)
python -m backend.genai.rag.index        # search index; first run downloads about 470 MB
python -m scripts.make_demo_data         # SYNTHETIC demo database
streamlit run dashboard/app.py           # in the sidebar, choose "Synthetic demo"
```

Optional measurements: `python -m scripts.evaluate_rag` and `python -m scripts.evaluate_forecast_public`.

## With real services

Copy `.env.example` to `.env` and `firmware/include/config.example.h` to `config.h`, and fill in the values
yourselves (never commit them, or paste them anywhere). Then see `architecture.md` section 10:

- the node and `python -m backend.ingest.worker` for real readings;
- `ANTHROPIC_API_KEY` and `LLM_PROVIDER=claude` for AI-written text;
- `TELEGRAM_TOKEN` and the chat IDs, then `python -m bot.main`, for alerts.
