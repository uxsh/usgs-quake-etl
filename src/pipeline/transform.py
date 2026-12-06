"""Normalize validated USGS GeoJSON features into event records."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

import pandas as pd

LOGGER = logging.getLogger(__name__)
EVENT_COLUMNS = [
    "event_id", "event_time", "source_updated_at", "magnitude", "place",
    "longitude", "latitude", "depth_km", "event_url", "status",
]


def _timestamp(value: int) -> datetime:
    """Convert USGS epoch milliseconds to an aware UTC datetime."""
    return datetime.fromtimestamp(value / 1000, tz=UTC)


def _event(feature: dict[str, Any]) -> dict[str, Any] | None:
    """Flatten one validated feature; reject invalid coordinates or dates."""
    try:
        properties = feature["properties"]
        event_time = _timestamp(properties["time"])
        updated_at = _timestamp(properties["updated"])
        geometry = feature.get("geometry") or {}
        coordinates = geometry.get("coordinates", [])
        longitude = coordinates[0] if len(coordinates) > 0 else None
        latitude = coordinates[1] if len(coordinates) > 1 else None
        depth = coordinates[2] if len(coordinates) > 2 else None
        if longitude is not None and not -180 <= longitude <= 180:
            raise ValueError("longitude outside [-180, 180]")
        if latitude is not None and not -90 <= latitude <= 90:
            raise ValueError("latitude outside [-90, 90]")
        return {
            "event_id": feature["id"],
            "event_time": event_time,
            "source_updated_at": updated_at,
            "magnitude": properties.get("mag"),
            "place": properties.get("place"),
            "longitude": longitude,
            "latitude": latitude,
            "depth_km": depth,
            "event_url": properties["url"],
            "status": properties.get("status"),
        }
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        LOGGER.warning(
            "Rejecting malformed earthquake feature id=%s reason=%s",
            feature.get("id", "unknown"),
            exc,
            extra={"event": "invalid_earthquake", "reason": str(exc)},
        )
        return None


def transform(features: pd.DataFrame) -> pd.DataFrame:
    """Flatten, normalize and deduplicate USGS features by event ID."""
    if features.empty:
        return pd.DataFrame(columns=EVENT_COLUMNS)
    rows = [row for feature in features.to_dict("records") if (row := _event(feature))]
    result = pd.DataFrame(rows, columns=EVENT_COLUMNS)
    if result.empty:
        return pd.DataFrame(columns=EVENT_COLUMNS)
    result["magnitude"] = pd.to_numeric(result["magnitude"], errors="coerce")
    for column in ("longitude", "latitude", "depth_km"):
        result[column] = pd.to_numeric(result[column], errors="coerce")
    result = result.sort_values(["source_updated_at", "event_time"])
    return result.drop_duplicates(subset=["event_id"], keep="last").reset_index(drop=True)
