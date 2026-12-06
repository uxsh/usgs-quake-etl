# USGS Quake ETL | Seismic Insights

An analyst-focused exploration of earthquake frequency, magnitude, depth, and
location using live public data from the **USGS Earthquake Hazards Program**.
The pipeline validates and normalizes GeoJSON events, preserves raw snapshots,
and upserts event records into DuckDB. The interactive dashboard supports
time-window and magnitude filters, comparable-period KPI deltas, and
geographic and temporal analysis. The source is free and requires no API key.

## Architecture

```text
USGS GeoJSON feed (refreshed daily)
       |
       v
src/pipeline/extract.py  -- retries, schema validation, immutable raw snapshots
       |
       v
src/pipeline/transform.py -- normalized UTC timestamps, nullable values, deduplication
       |
       v
src/pipeline/load.py     -- DuckDB event upserts, daily metrics, curated SQL views
       |                                          |
       v                                          v
data/raw/*.json                      src/dashboard/ (view-only)
                                                  |
                                                  v
                                         Streamlit dashboard
```

GitHub Actions runs the pipeline daily at 06:00 UTC and also supports manual
dispatch. A branch-scoped Actions cache carries the DuckDB history between
scheduled runs, and each run's database and raw snapshots are archived for 30
days. A separate GitHub Actions workflow runs tests and lint on pushes and pull
requests. Configure no credentials: the USGS feed is public.

## Analysis

- Filter the accumulated event history by 1, 7, 30, or 90 days and magnitude.
- Compare event count, largest and average magnitude, and magnitude-4+ counts
  against the preceding window of the same length.
- Explore daily activity, magnitude bands, frequently reported locations, and
  event coordinates/depth.
- Review a generated analyst note highlighting the busiest day and most
  frequent location in the selected data.

The analysis is designed to answer: **When does activity peak? How does the
magnitude distribution change across time windows? Which reported locations
appear most frequently? Where do the largest events cluster?**

The event detail, KPI, and daily trend queries use curated DuckDB views. Raw
snapshots are retained separately for audit and troubleshooting.

## Data quality

The extractor validates each feature against JSON Schema, logs accepted and
rejected record counts, and fails the run if more than 10% of records are
rejected. The original response is saved before validation so a schema change
can be investigated. Event IDs are deduplicated and upserted, with updates
accepted only when the USGS source timestamp is at least as recent as the
stored version.

## Resume summary

> Built a scheduled Python analytics pipeline ingesting public USGS earthquake
> data; implemented schema validation, raw-data retention, deduplication, and
> DuckDB upserts; and delivered an interactive Streamlit dashboard with
> magnitude/time filters, comparable-period KPIs, and temporal/geographic
> analysis.

The bullet describes the project's implemented workflow and can be adapted to
the role and verified project results.

## Requirements and setup

Python 3.11 or newer is required. From the repository root:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

On systems without the `py` launcher, create the virtual environment with the
appropriate Python executable instead.

## Run the ETL pipeline

```powershell
python -m src.pipeline
```

Each successful run stores the exact response in a timestamped file under
`data/raw/` and upserts current events plus a daily KPI snapshot into
`data/usgs_quake.duckdb`. Existing raw snapshots are never overwritten.

## Run the dashboard locally

Run the ETL once, then start Streamlit:

```powershell
streamlit run src/dashboard/app.py
```

The dashboard reads only the curated `vw_earthquake_event_details` and
`vw_daily_earthquake_trend` views. Set `USGS_QUAKE_DB_PATH` to use a different
DuckDB file.

## Verify and lint

```powershell
pytest
ruff check .
```

Tests cover JSON feature validation, immutable snapshots, retry headers,
normalization, nullable values, schema types, and idempotent upserts.
