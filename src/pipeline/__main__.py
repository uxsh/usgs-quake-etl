"""Pipeline entry point: extract -> transform -> load."""

from __future__ import annotations

from .extract import fetch_earthquakes
from .load import load
from .transform import transform


def main() -> None:
    """Run the full ETL pipeline."""
    print("[extract] Fetching USGS earthquake data...")
    raw_df = fetch_earthquakes()
    print(f"[extract] Fetched {len(raw_df)} records")

    print("[transform] Cleaning and normalizing...")
    clean_df = transform(raw_df)
    print(f"[transform] {len(clean_df)} records after transform")

    print("[load] Upserting into database...")
    result = load(clean_df)
    print(
        f"[load] Processed {result['events_processed']} events; "
        f"inserted {result['events_inserted']} new events "
        f"({result['events_total']} total)"
    )

    print("[pipeline] Complete.")


if __name__ == "__main__":
    main()