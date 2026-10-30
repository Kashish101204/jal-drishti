"""Export the structured-result schema as a JSON Schema file (F03).

Run from the repository root after changing backend/structured_result.py:

    python -m scripts.export_schema

The test suite fails if docs/schema/structured_result.schema.json is out of date, so the
published schema can never drift away from the code.
"""

from __future__ import annotations

import json
from pathlib import Path

from backend.structured_result import StructuredResult

REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = REPO_ROOT / "docs" / "schema" / "structured_result.schema.json"


def render_json_schema() -> str:
    """Return the JSON Schema of StructuredResult as stable, pretty-printed text."""
    return json.dumps(StructuredResult.model_json_schema(), indent=2, ensure_ascii=False) + "\n"


def main() -> None:
    SCHEMA_PATH.parent.mkdir(parents=True, exist_ok=True)
    SCHEMA_PATH.write_text(render_json_schema(), encoding="utf-8", newline="\n")
    print(f"wrote {SCHEMA_PATH.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
