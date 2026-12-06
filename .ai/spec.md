# USGS Quake ETL Analytics Specification

## Public data source

The project ingests the USGS Earthquake Hazards Program's public GeoJSON
`all_day` feed: <https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson>.
It requires no API key and contains earthquake events from the preceding 24
hours. Each run stores the exact response as an immutable raw snapshot.

## Business KPIs

The dashboard offers 1-, 7-, 30-, and 90-day analysis windows and a magnitude
range filter, anchored to the latest event timestamp in the curated data.
Unreported magnitudes are excluded from filtered KPI calculations.

1. **Earthquakes** — count of events in the selected window and magnitude range.
2. **Largest magnitude** — maximum reported magnitude in that selection.
3. **Average magnitude** — mean reported magnitude in that selection.
4. **Significant events** — count of selected events with magnitude 4.0 or higher.

Each KPI delta compares against the preceding window of the same length.
Daily event activity, magnitude bands, frequently reported locations, and
geographic coordinates provide supporting analyses. The `daily_feed_metrics`
table separately records one ingestion snapshot per UTC date.

## Database schema (DuckDB)

### `earthquake_events`

| Column | Type | Constraints |
|---|---|---|
| `event_id` | VARCHAR | Primary key, USGS feature ID |
| `event_time` | TIMESTAMPTZ | Not null, event origin time in UTC |
| `source_updated_at` | TIMESTAMPTZ | Not null, latest USGS update time |
| `magnitude` | DOUBLE | Nullable when unreported |
| `place` | VARCHAR | Nullable |
| `longitude` | DOUBLE | Nullable |
| `latitude` | DOUBLE | Nullable |
| `depth_km` | DOUBLE | Nullable |
| `event_url` | VARCHAR | Not null |
| `status` | VARCHAR | Nullable |
| `feed_fetched_at` | TIMESTAMPTZ | Not null |

Deduplicate and upsert on `event_id`; update an existing event only when its
incoming USGS `source_updated_at` is newer or equal. Repeated feeds add no rows.

### `daily_feed_metrics`

| Column | Type | Constraints |
|---|---|---|
| `feed_date` | DATE | Primary key, UTC fetch date |
| `event_count` | INTEGER | Not null |
| `largest_magnitude` | DOUBLE | Nullable |
| `average_magnitude` | DOUBLE | Nullable |
| `significant_count` | INTEGER | Not null |
| `fetched_at` | TIMESTAMPTZ | Not null |

Upsert on `feed_date`, so a rerun refreshes that day's snapshot without
creating duplicates.

## Curated views

- `vw_latest_earthquake_kpis`: latest snapshot plus previous-snapshot KPI values for
  ingestion diagnostics.
- `vw_daily_earthquake_trend`: daily ingestion metrics and refresh timestamps.
- `vw_earthquake_event_details`: curated, dashboard-safe event records for
  parameterized time and magnitude analysis.
- `vw_earthquakes_by_region`: event counts and average magnitude by place.

Dashboard queries use only these views.

## Edge cases

- Empty feed: store an empty daily snapshot with zero counts and null magnitude
  statistics; do not delete previously stored events.
- Missing/null magnitude: retain the event, exclude its magnitude from average
  and maximum, and do not count it as significant.
- Invalid feature schema, coordinates, or timestamps: log a structured warning
  and reject that feature without rejecting valid siblings.
- If more than 10% of source features fail schema validation, fail the ETL run
  after preserving the raw response so incomplete analytics are not published.
- HTTP 429 or 5xx: retry up to three times with exponential backoff and honor
  `Retry-After`; surface failure after exhaustion.
- Duplicate event IDs: transform to one row, favoring the latest source update.
- Same-day rerun: update that day's metrics and event values idempotently.
- API schema drift: preserve the raw response and reject malformed features
  with a structured log.
