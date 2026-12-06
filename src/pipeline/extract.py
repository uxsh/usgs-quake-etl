"""Extract and validate the public USGS earthquake GeoJSON feed."""

from __future__ import annotations

import logging
import time
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

import httpx
import pandas as pd
from jsonschema import ValidationError, validate

API_URL = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson"
RAW_DIR = Path(__file__).resolve().parents[2] / "data" / "raw"
LOGGER = logging.getLogger(__name__)
FEATURE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["id", "properties", "geometry"],
    "properties": {
        "id": {"type": "string", "minLength": 1},
        "properties": {
            "type": "object",
            "required": ["time", "updated", "url"],
            "properties": {
                "mag": {"type": ["number", "null"]},
                "place": {"type": ["string", "null"]},
                "time": {"type": "integer"},
                "updated": {"type": "integer"},
                "url": {"type": "string", "minLength": 1},
                "status": {"type": ["string", "null"]},
            },
        },
        "geometry": {
            "type": ["object", "null"],
            "properties": {
                "coordinates": {
                    "type": "array",
                    "minItems": 3,
                    "items": {"type": ["number", "null"]},
                }
            },
        },
    },
}
MAX_REJECTION_RATE = 0.1


def _retry_delay(response: httpx.Response | None, attempt: int) -> float:
    """Return exponential backoff, respecting a valid Retry-After header."""
    if response is not None:
        retry_after = response.headers.get("Retry-After")
        if retry_after:
            try:
                return max(0.0, float(retry_after))
            except ValueError:
                try:
                    retry_at = parsedate_to_datetime(retry_after)
                    return max(0.0, (retry_at - datetime.now(UTC)).total_seconds())
                except (TypeError, ValueError, OverflowError):
                    LOGGER.warning("Ignoring invalid Retry-After header: %s", retry_after)
    return float(2**attempt)


def _request_feed() -> tuple[dict[str, Any], str]:
    """Request the feed, retrying transient failures up to three times."""
    timeout = httpx.Timeout(connect=10.0, read=30.0, write=10.0, pool=10.0)
    with httpx.Client(timeout=timeout) as client:
        for attempt in range(4):
            response: httpx.Response | None = None
            try:
                response = client.get(API_URL)
                if response.status_code == 429 or response.status_code >= 500:
                    response.raise_for_status()
                response.raise_for_status()
                body = response.text
                payload = response.json()
                if not isinstance(payload, dict) or not isinstance(payload.get("features"), list):
                    raise ValueError("USGS response must contain a features array")
                return payload, body
            except (httpx.HTTPError, ValueError) as exc:
                retryable = isinstance(exc, httpx.TransportError) or (
                    response is not None
                    and (response.status_code == 429 or response.status_code >= 500)
                )
                if not retryable or attempt == 3:
                    raise RuntimeError(f"USGS feed request failed: {exc}") from exc
                LOGGER.warning(
                    "Retrying USGS feed request",
                    extra={"event": "usgs_request_retry", "attempt": attempt + 1},
                )
                time.sleep(_retry_delay(response, attempt))
    raise RuntimeError("USGS feed request exhausted retries")


def _write_snapshot(body: str, fetched_at: datetime) -> Path:
    """Append the exact response to a unique timestamped snapshot file."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    prefix = fetched_at.strftime("%Y%m%d_%H%M%S")
    suffix = 1
    while True:
        extra = f"_{suffix}" if suffix > 1 else ""
        path = RAW_DIR / f"{prefix}{extra}_usgs_earthquakes.json"
        try:
            with path.open("x", encoding="utf-8") as snapshot:
                snapshot.write(body)
            return path
        except FileExistsError:
            suffix += 1


def _valid_feature(feature: Any, index: int) -> bool:
    """Validate one event and log a structured rejection if it is malformed."""
    try:
        validate(instance=feature, schema=FEATURE_SCHEMA)
        return True
    except ValidationError as exc:
        LOGGER.warning(
            "Rejecting invalid USGS feature index=%d reason=%s",
            index,
            exc.message,
            extra={"event": "invalid_usgs_feature", "index": index, "reason": exc.message},
        )
        return False


def fetch_earthquakes() -> pd.DataFrame:
    """Fetch USGS features, preserve the raw payload, and validate each feature."""
    payload, body = _request_feed()
    fetched_at = datetime.now(UTC)
    _write_snapshot(body, fetched_at)
    valid_features = [
        feature for index, feature in enumerate(payload["features"])
        if _valid_feature(feature, index)
    ]
    rejected = len(payload["features"]) - len(valid_features)
    rejection_rate = rejected / len(payload["features"]) if payload["features"] else 0.0
    LOGGER.info(
        "USGS feed validation complete total=%d valid=%d rejected=%d rejection_rate=%.1f%%",
        len(payload["features"]),
        len(valid_features),
        rejected,
        rejection_rate * 100,
        extra={
            "event": "usgs_feed_validation",
            "records_total": len(payload["features"]),
            "records_valid": len(valid_features),
            "records_rejected": rejected,
            "rejection_rate": rejection_rate,
        },
    )
    if rejection_rate > MAX_REJECTION_RATE:
        raise RuntimeError(
            f"USGS schema validation rejected {rejection_rate:.1%} of feed records; "
            f"raw snapshot saved under {RAW_DIR}"
        )
    return pd.DataFrame(valid_features)
