"""Integration tests for DuckDB schema and idempotent upserts."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import duckdb
import pandas as pd

from src.pipeline.load import load


def _events() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "event_id": "us-test",
                "event_time": datetime(2026, 12, 6, tzinfo=UTC),
                "source_updated_at": datetime(2026, 12, 6, 1, tzinfo=UTC),
                "magnitude": 4.5,
                "place": "near test",
                "longitude": -122.0,
                "latitude": 37.0,
                "depth_km": 8.0,
                "event_url": "https://example.test/event",
                "status": "reviewed",
            }
        ]
    )


def test_load_is_idempotent_and_creates_typed_views(tmp_path: Path) -> None:
    """Repeated loads create no duplicate event or daily-metric rows."""
    database = tmp_path / "test.duckdb"

    first = load(_events(), database)
    second = load(_events(), database)

    assert first["events_inserted"] == 1
    assert second["events_inserted"] == 0
    with duckdb.connect(str(database), read_only=True) as connection:
        assert connection.execute("SELECT COUNT(*) FROM earthquake_events").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM daily_feed_metrics").fetchone()[0] == 1
        latest_count = connection.execute(
            "SELECT COUNT(*) FROM vw_latest_earthquake_kpis"
        ).fetchone()[0]
        assert latest_count == 1
        columns = connection.execute(
            "DESCRIBE SELECT * FROM earthquake_events"
        ).fetchall()
    types = {column[0]: column[1] for column in columns}
    assert types["event_id"] == "VARCHAR"
    assert "TIMESTAMP" in types["event_time"]


def test_load_empty_feed_records_zero_count(tmp_path: Path) -> None:
    """Empty feeds create a valid daily row without inserting events."""
    database = tmp_path / "empty.duckdb"
    empty = _events().iloc[0:0]
    empty["magnitude"] = pd.Series(dtype="float64")

    result = load(empty, database)

    assert result["events_inserted"] == 0
    with duckdb.connect(str(database), read_only=True) as connection:
        metrics = connection.execute(
            "SELECT event_count, largest_magnitude, significant_count FROM daily_feed_metrics"
        ).fetchone()
    assert metrics == (0, None, 0)
