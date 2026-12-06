"""Data-quality tests for event normalization."""

from __future__ import annotations

import pandas as pd

from src.pipeline.transform import EVENT_COLUMNS, transform


def _feature(event_id: str, updated: int, mag: float | None = 1.2) -> dict:
    return {
        "id": event_id,
        "properties": {
            "mag": mag,
            "place": "near test",
            "time": 1_700_000_000_000,
            "updated": updated,
            "url": "https://example.test/event",
            "status": "reviewed",
        },
        "geometry": {"coordinates": [-122.0, 37.0, 8.0]},
    }


def test_transform_deduplicates_by_latest_source_update() -> None:
    """Only the event version with the newest source update remains."""
    versions = [
        _feature("same", 1_700_000_100_000),
        _feature("same", 1_700_000_200_000, 3.0),
    ]
    frame = transform(pd.DataFrame(versions))

    assert len(frame) == 1
    assert frame.iloc[0]["magnitude"] == 3.0
    assert isinstance(frame.iloc[0]["event_time"], pd.Timestamp)


def test_transform_keeps_null_magnitude_and_rejects_bad_coordinates() -> None:
    """Missing magnitudes remain nullable, while invalid coordinates are dropped."""
    valid = _feature("nullable", 1_700_000_100_000, None)
    invalid = _feature("bad-location", 1_700_000_100_000)
    invalid["geometry"]["coordinates"][1] = 100.0

    frame = transform(pd.DataFrame([valid, invalid]))

    assert frame["event_id"].tolist() == ["nullable"]
    assert pd.isna(frame.iloc[0]["magnitude"])
    assert list(frame.columns) == EVENT_COLUMNS


def test_transform_empty_frame_has_expected_schema() -> None:
    """An empty response still returns the complete downstream schema."""
    assert list(transform(pd.DataFrame()).columns) == EVENT_COLUMNS
