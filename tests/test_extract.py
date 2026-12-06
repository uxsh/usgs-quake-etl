"""Unit tests for USGS feed extraction and validation."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from src.pipeline import extract


def _feature(event_id: str = "us-test") -> dict:
    return {
        "id": event_id,
        "properties": {
            "mag": 2.5,
            "place": "10 km test",
            "time": 1_700_000_000_000,
            "updated": 1_700_000_100_000,
            "url": "https://example.test/event",
            "status": "reviewed",
        },
        "geometry": {"coordinates": [-122.0, 37.0, 8.0]},
    }


def test_extract_validates_records_and_preserves_response(monkeypatch, tmp_path: Path) -> None:
    """Valid events survive, invalid siblings are rejected, raw body is preserved."""
    raw_body = '{"features":[{"original":"payload"}]}'
    monkeypatch.setattr(
        extract,
        "_request_feed",
        lambda: (
            {"features": [_feature(str(index)) for index in range(10)] + [{"id": "invalid"}]},
            raw_body,
        ),
    )
    monkeypatch.setattr(extract, "RAW_DIR", tmp_path)

    frame = extract.fetch_earthquakes()

    assert len(frame) == 10
    snapshots = list(tmp_path.glob("*_usgs_earthquakes.json"))
    assert len(snapshots) == 1
    assert snapshots[0].read_text(encoding="utf-8") == raw_body


def test_extract_fails_when_schema_rejection_rate_is_high(monkeypatch, tmp_path: Path) -> None:
    """A breaking feed schema change fails the run after preserving the raw feed."""
    monkeypatch.setattr(extract, "_request_feed", lambda: ({"features": [{"id": "invalid"}]}, "{}"))
    monkeypatch.setattr(extract, "RAW_DIR", tmp_path)

    with pytest.raises(RuntimeError, match="schema validation rejected"):
        extract.fetch_earthquakes()

    assert len(list(tmp_path.glob("*_usgs_earthquakes.json"))) == 1


def test_snapshot_names_do_not_overwrite_same_second(monkeypatch, tmp_path: Path) -> None:
    """Two fetches within one second create separate immutable snapshots."""
    monkeypatch.setattr(extract, "RAW_DIR", tmp_path)
    fetched_at = datetime(2026, 12, 6, tzinfo=UTC)

    first = extract._write_snapshot("first", fetched_at)
    second = extract._write_snapshot("second", fetched_at)

    assert first != second
    assert first.read_text(encoding="utf-8") == "first"
    assert second.read_text(encoding="utf-8") == "second"


def test_retry_delay_honors_retry_after() -> None:
    """Numeric Retry-After is used instead of the exponential fallback."""
    response = httpx.Response(429, headers={"Retry-After": "7"})
    assert extract._retry_delay(response, attempt=0) == 7.0
