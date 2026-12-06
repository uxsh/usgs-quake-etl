"""Idempotently load USGS events and daily metrics into DuckDB."""

from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

DB_PATH = Path(
    os.getenv(
        "USGS_QUAKE_DB_PATH",
        str(Path(__file__).resolve().parents[2] / "data" / "usgs_quake.duckdb"),
    )
)
SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS earthquake_events (
    event_id VARCHAR PRIMARY KEY,
    event_time TIMESTAMPTZ NOT NULL,
    source_updated_at TIMESTAMPTZ NOT NULL,
    magnitude DOUBLE,
    place VARCHAR,
    longitude DOUBLE,
    latitude DOUBLE,
    depth_km DOUBLE,
    event_url VARCHAR NOT NULL,
    status VARCHAR,
    feed_fetched_at TIMESTAMPTZ NOT NULL
);
CREATE TABLE IF NOT EXISTS daily_feed_metrics (
    feed_date DATE PRIMARY KEY,
    event_count INTEGER NOT NULL,
    largest_magnitude DOUBLE,
    average_magnitude DOUBLE,
    significant_count INTEGER NOT NULL,
    fetched_at TIMESTAMPTZ NOT NULL
);
CREATE OR REPLACE VIEW vw_latest_earthquake_kpis AS
WITH ordered AS (
    SELECT *,
        LAG(event_count) OVER (ORDER BY feed_date) AS previous_event_count,
        LAG(largest_magnitude) OVER (ORDER BY feed_date) AS previous_largest_magnitude,
        LAG(average_magnitude) OVER (ORDER BY feed_date) AS previous_average_magnitude,
        LAG(significant_count) OVER (ORDER BY feed_date) AS previous_significant_count
    FROM daily_feed_metrics
)
SELECT *, event_count - previous_event_count AS event_count_delta,
    largest_magnitude - previous_largest_magnitude AS largest_magnitude_delta,
    average_magnitude - previous_average_magnitude AS average_magnitude_delta,
    significant_count - previous_significant_count AS significant_count_delta
FROM ordered
ORDER BY feed_date DESC LIMIT 1;
CREATE OR REPLACE VIEW vw_daily_earthquake_trend AS
SELECT feed_date, event_count, largest_magnitude, average_magnitude,
    significant_count, fetched_at
FROM daily_feed_metrics
ORDER BY feed_date;
CREATE OR REPLACE VIEW vw_earthquake_event_details AS
SELECT event_id, event_time, source_updated_at, magnitude, place, longitude,
    latitude, depth_km, event_url, status, feed_fetched_at
FROM earthquake_events;
CREATE OR REPLACE VIEW vw_earthquakes_by_region AS
SELECT COALESCE(place, 'Unknown location') AS region,
    COUNT(*) AS event_count, AVG(magnitude) AS average_magnitude
FROM vw_earthquake_event_details
GROUP BY COALESCE(place, 'Unknown location')
ORDER BY event_count DESC;
"""


def _value(value: Any) -> Any:
    """Convert pandas nulls and timestamps into DuckDB-friendly values."""
    if pd.isna(value):
        return None
    if isinstance(value, pd.Timestamp):
        return value.to_pydatetime()
    return value


def _metrics(events: pd.DataFrame, fetched_at: datetime) -> tuple[Any, ...]:
    """Build the daily all-feed KPI row."""
    magnitudes = pd.to_numeric(events["magnitude"], errors="coerce").dropna()
    largest = float(magnitudes.max()) if not magnitudes.empty else None
    average = float(magnitudes.mean()) if not magnitudes.empty else None
    significant = int((magnitudes >= 4.0).sum())
    return fetched_at.date(), len(events), largest, average, significant, fetched_at


def load(events: pd.DataFrame, db_path: Path | str | None = None) -> dict[str, int]:
    """Upsert event IDs and the current UTC day's feed metrics."""
    path = Path(db_path) if db_path else DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    fetched_at = datetime.now(UTC)
    connection = duckdb.connect(str(path))
    try:
        connection.execute(SCHEMA_SQL)
        before = connection.execute("SELECT COUNT(*) FROM earthquake_events").fetchone()[0]
        connection.begin()
        for event in events.to_dict("records"):
            values = tuple(_value(event[column]) for column in (
                "event_id", "event_time", "source_updated_at", "magnitude", "place",
                "longitude", "latitude", "depth_km", "event_url", "status",
            ))
            connection.execute(
                """
                INSERT INTO earthquake_events
                (event_id, event_time, source_updated_at, magnitude, place, longitude,
                 latitude, depth_km, event_url, status, feed_fetched_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (event_id) DO UPDATE SET
                    event_time = excluded.event_time,
                    source_updated_at = excluded.source_updated_at,
                    magnitude = excluded.magnitude,
                    place = excluded.place,
                    longitude = excluded.longitude,
                    latitude = excluded.latitude,
                    depth_km = excluded.depth_km,
                    event_url = excluded.event_url,
                    status = excluded.status,
                    feed_fetched_at = excluded.feed_fetched_at
                WHERE excluded.source_updated_at >= earthquake_events.source_updated_at
                """,
                (*values, fetched_at),
            )
        connection.execute(
            """
            INSERT INTO daily_feed_metrics
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT (feed_date) DO UPDATE SET
                event_count = excluded.event_count,
                largest_magnitude = excluded.largest_magnitude,
                average_magnitude = excluded.average_magnitude,
                significant_count = excluded.significant_count,
                fetched_at = excluded.fetched_at
            """,
            _metrics(events, fetched_at),
        )
        connection.commit()
        after = connection.execute("SELECT COUNT(*) FROM earthquake_events").fetchone()[0]
        return {
            "events_processed": len(events),
            "events_inserted": after - before,
            "events_total": after,
        }
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
