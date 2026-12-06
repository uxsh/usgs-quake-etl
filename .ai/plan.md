# USGS Quake ETL Build Plan

- [x] Step 1: Scaffold governance, project configuration, and dependency setup.
- [x] Step 2: Extract USGS GeoJSON, validate records, retry requests, and write immutable raw snapshots.
- [x] Step 3: Normalize and deduplicate events, retaining nullable fields and valid UTC timestamps.
- [x] Step 4: Upsert events and daily metrics into DuckDB; verify schema and repeat-load idempotency.
- [x] Step 5: Build a SQL-view-only Streamlit dashboard, schedule daily GitHub Actions runs, document setup, and verify end-to-end.
