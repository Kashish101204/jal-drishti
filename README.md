# JAL-DRISHTI

Intelligent water-pollution monitoring for Indian freshwater sources. CPG 109, TIET Patiala.

- **What exists right now and how to run it:** [architecture.md](architecture.md)
- **Every step and decision:** [decisions.md](decisions.md)
- **Rules for working in this repo:** [CLAUDE.md](CLAUDE.md)
- **Design source of truth:** `docs/blueprint/JAL-DRISHTI_Software_Blueprint.pdf`

Quick start:

```
py -3.11 -m venv .venv
.venv\Scripts\activate            # Windows   (source .venv/bin/activate on Linux/macOS)
pip install -r requirements-dev.txt
python scripts/check_setup.py
pytest
ruff check .
```
