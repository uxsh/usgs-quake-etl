# USGS Quake ETL Project

## Tech Stack
- **Python**: 3.11+ with type hints
- **Database**: DuckDB for ETL and dashboard analytical views
- **Data processing**: `pandas` with JSON Schema validation
- **HTTP**: `httpx` with retry/timeout config
- **Testing**: `pytest` with data-quality assertions
- **Linting**: `ruff check .`
- **Dashboard**: Streamlit with Altair charts
- **Scheduling**: GitHub Actions

## Commands
- **Verify**: `pytest`
- **Lint**: `ruff check .`
- **Run Pipeline**: `python -m src.pipeline`
- **Run Dashboard**: `streamlit run src/dashboard/app.py`

## Modular Boundaries
- `src/pipeline/` — Extract, Transform, Load as separate modules; keep transform logic deterministic and isolate I/O in extract/load
- `src/dashboard/` — Queries curated analytical SQL views only, never raw files
- `tests/` — Unit and data-quality tests

## Two-Strike Rule
If a fix fails twice, stop editing the broken loop and rethink the root cause before trying again.

## File Size Limit
Individual files must stay under 200 lines.