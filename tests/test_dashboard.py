"""Streamlit dashboard smoke test against an isolated DuckDB database."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

from src.pipeline.load import load


def test_dashboard_renders_latest_kpis(monkeypatch, tmp_path: Path) -> None:
    """Dashboard KPIs and selected date windows use curated event data."""
    database = tmp_path / "dashboard.duckdb"
    monkeypatch.setenv("USGS_QUAKE_DB_PATH", str(database))
    now = datetime.now(UTC)
    load(
        pd.DataFrame(
            [
                {
                    "event_id": "dashboard-current",
                    "event_time": now,
                    "source_updated_at": now,
                    "magnitude": 4.2,
                    "place": "test region",
                    "longitude": -122.0,
                    "latitude": 37.0,
                    "depth_km": 8.0,
                    "event_url": "https://example.test/event",
                    "status": "reviewed",
                },
                {
                    "event_id": "dashboard-older",
                    "event_time": now - pd.Timedelta(days=20),
                    "source_updated_at": now - pd.Timedelta(days=20),
                    "magnitude": 2.0,
                    "place": "older test region",
                    "longitude": -121.0,
                    "latitude": 36.0,
                    "depth_km": 10.0,
                    "event_url": "https://example.test/older",
                    "status": "reviewed",
                },
            ]
        ),
        database,
    )

    dashboard = Path(__file__).resolve().parents[1] / "src" / "dashboard" / "app.py"
    app = AppTest.from_file(str(dashboard)).run()

    assert not app.exception
    labels = [metric.label for metric in app.metric]
    assert labels == [
        "Earthquakes",
        "Largest magnitude",
        "Average magnitude",
        "Significant (M4+)",
    ]
    assert app.metric[0].value == "2"

    app.selectbox[0].set_value(7).run()
    assert app.metric[0].value == "1"
