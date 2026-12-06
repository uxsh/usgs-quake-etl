---
applyTo: "src/pipeline/**"
---

# ETL Instructions

- Keep extraction, transformation, and loading in separate modules.
- Extract USGS GeoJSON with `httpx`; use 10-second connect and 30-second read
  timeouts, three retries with exponential backoff, and honor `Retry-After`.
- Validate every incoming feature against JSON Schema. Reject malformed
  records with structured logs while preserving the original raw payload.
- Write immutable raw snapshots to `data/raw/` with a
  `YYYYMMDD_HHMMSS` filename prefix; never overwrite existing snapshots.
- Upsert event rows on `event_id`; only apply event updates at least as recent
  as the stored USGS `source_updated_at`. Upsert daily metrics on `feed_date`.
- Keep transformations deterministic, preserve nullable source fields, and
  ensure repeated loads create no duplicate rows.
