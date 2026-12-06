# Public documents and datasets

Everything downloaded here is listed in `SOURCES.json`: where it came from, when, its checksum, its
licence note, and whether it is the publisher's own copy. The files are **git-ignored** because
some are not ours to redistribute. To get them on a fresh clone:

    python -m scripts.fetch_public_sources           # download what is missing
    python -m scripts.fetch_public_sources --check   # only check what is on disk

- `guidelines/`: documents for the document search (F19, blueprint §8.5). Not measurements.
- `datasets/`: public data, **prototyping only** (project rules §8, blueprint §7.6). They say nothing
  about this project's water or sensors and are never used for claimed accuracy.

`datasets/kaggle_india_hourly/` is what the forecasting evaluation uses
(`python -m scripts.evaluate_forecast_public`). The other two datasets are not used by any code.
