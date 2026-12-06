"""Interactive analyst dashboard over curated DuckDB views."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd
import streamlit as st

from src.dashboard.charts import render_charts

DB_PATH = Path(
    os.getenv(
        "USGS_QUAKE_DB_PATH",
        str(Path(__file__).resolve().parents[2] / "data" / "usgs_quake.duckdb"),
    )
)


@st.cache_data(ttl=300)
def _read_view(query: str, params: tuple[Any, ...] = ()) -> pd.DataFrame:
    """Run a cached, read-only query against curated analytical views."""
    with duckdb.connect(str(DB_PATH), read_only=True) as connection:
        return connection.execute(query, params).to_arrow_table().to_pandas()


def _delta(current: Any, previous: Any, decimals: int) -> str | None:
    """Format the change against the previous matching time window."""
    if current is None or previous is None or pd.isna(current) or pd.isna(previous):
        return None
    return f"{float(current) - float(previous):+,.{decimals}f}"


def _sparkline(activity: pd.DataFrame, column: str) -> list[float] | None:
    values = pd.to_numeric(activity[column], errors="coerce").dropna().tolist()
    return [float(value) for value in values] if len(values) >= 2 else None


def _where_clause() -> str:
    return "WHERE event_time >= ? AND magnitude BETWEEN ? AND ?"


def _filters(cutoff: pd.Timestamp, magnitude: tuple[float, float]) -> tuple[Any, ...]:
    return cutoff.to_pydatetime(), magnitude[0], magnitude[1]


def main() -> None:
    st.set_page_config(page_title="USGS Quake ETL | Seismic Insights", layout="wide")
    st.title("USGS Quake ETL | Seismic Insights")
    st.caption(
        "Explore earthquake frequency, magnitude, depth, and location from "
        "public USGS event data."
    )

    if not DB_PATH.exists():
        st.error("No analytics database found. Run `python -m src.pipeline` first.")
        return

    bounds = _read_view(
        "SELECT MIN(event_time) AS first_event, MAX(event_time) AS last_event, "
        "MIN(magnitude) AS min_magnitude, MAX(magnitude) AS max_magnitude "
        "FROM vw_earthquake_event_details"
    )
    if bounds.empty or pd.isna(bounds.iloc[0]["last_event"]):
        st.info("No earthquake events are available yet. Run the ETL pipeline.")
        return

    latest = pd.Timestamp(bounds.iloc[0]["last_event"])
    if latest.tzinfo is None:
        latest = latest.tz_localize("UTC")
    min_magnitude = float(bounds.iloc[0]["min_magnitude"] or 0)
    max_magnitude = float(bounds.iloc[0]["max_magnitude"] or 10)
    max_magnitude = max(max_magnitude, min_magnitude + 0.1)

    controls = st.columns(2)
    days = controls[0].selectbox("Analysis window", [1, 7, 30, 90], index=2)
    magnitude_range = controls[1].slider(
        "Magnitude range",
        min_value=min(0.0, min_magnitude),
        max_value=max(10.0, max_magnitude),
        value=(min(0.0, min_magnitude), max(10.0, max_magnitude)),
        step=0.1,
    )
    cutoff = latest - pd.Timedelta(days=days)
    params = _filters(cutoff, magnitude_range)
    where = _where_clause()
    st.caption(
        f"Analyzing {cutoff.strftime('%Y-%m-%d')} through {latest.strftime('%Y-%m-%d')}; "
        "events without a reported magnitude are excluded by the magnitude filter."
    )

    freshness = _read_view(
        "SELECT MAX(fetched_at) AS fetched_at FROM vw_daily_earthquake_trend"
    )
    fetched_at = freshness.iloc[0]["fetched_at"] if not freshness.empty else None
    if fetched_at is not None and pd.notna(fetched_at):
        fetched_at = pd.Timestamp(fetched_at)
        if fetched_at.tzinfo is None:
            fetched_at = fetched_at.tz_localize("UTC")
        st.markdown(f"**Data last refreshed:** {fetched_at:%Y-%m-%d %H:%M UTC}")
        age_hours = (pd.Timestamp.now(tz="UTC") - fetched_at).total_seconds() / 3600
        if age_hours > 24:
            st.warning(f"Data is {age_hours:.1f} hours old.")

    current = _read_view(
        f"""
        SELECT COUNT(*) AS event_count, MAX(magnitude) AS largest_magnitude,
            AVG(magnitude) AS average_magnitude,
            COUNT(*) FILTER (WHERE magnitude >= 4.0) AS significant_count
        FROM vw_earthquake_event_details {where}
        """,
        params,
    ).iloc[0]
    previous_start = cutoff - pd.Timedelta(days=days)
    previous_params = (
        previous_start.to_pydatetime(),
        cutoff.to_pydatetime(),
        magnitude_range[0],
        magnitude_range[1],
    )
    previous = _read_view(
        """
        SELECT COUNT(*) AS event_count, MAX(magnitude) AS largest_magnitude,
            AVG(magnitude) AS average_magnitude,
            COUNT(*) FILTER (WHERE magnitude >= 4.0) AS significant_count
        FROM vw_earthquake_event_details
        WHERE event_time >= ? AND event_time < ? AND magnitude BETWEEN ? AND ?
        """,
        previous_params,
    ).iloc[0]

    activity = _read_view(
        f"""
        SELECT CAST(event_time AS DATE) AS event_date, COUNT(*) AS event_count,
            MAX(magnitude) AS largest_magnitude, AVG(magnitude) AS average_magnitude,
            COUNT(*) FILTER (WHERE magnitude >= 4.0) AS significant_count
        FROM vw_earthquake_event_details {where}
        GROUP BY CAST(event_time AS DATE) ORDER BY event_date
        """,
        params,
    )
    cards = [
        ("Earthquakes", "event_count", "event_count", ",.0f", 0),
        ("Largest magnitude", "largest_magnitude", "largest_magnitude", ".1f", 1),
        ("Average magnitude", "average_magnitude", "average_magnitude", ".2f", 2),
        ("Significant (M4+)", "significant_count", "significant_count", ",.0f", 0),
    ]
    for column, (label, key, spark_key, number_format, delta_decimals) in zip(
        st.columns(4), cards, strict=True
    ):
        value = current[key]
        display = "N/A" if value is None or pd.isna(value) else format(value, number_format)
        column.metric(
            label,
            display,
            delta=_delta(value, previous[key], delta_decimals),
            help=f"Change versus the previous matching {days}-day window.",
            chart_data=_sparkline(activity, spark_key),
            chart_type="line",
        )

    if activity.empty:
        st.info("No events match these filters.")
        return

    top_locations = _read_view(
        f"""
        SELECT COALESCE(place, 'Unknown location') AS place, COUNT(*) AS event_count,
            AVG(magnitude) AS average_magnitude
        FROM vw_earthquake_event_details {where}
        GROUP BY COALESCE(place, 'Unknown location')
        ORDER BY event_count DESC LIMIT 10
        """,
        params,
    )
    magnitude_buckets = _read_view(
        f"""
        SELECT CASE
            WHEN magnitude < 1 THEN 'Below 1'
            WHEN magnitude < 2 THEN '1 to <2'
            WHEN magnitude < 3 THEN '2 to <3'
            WHEN magnitude < 4 THEN '3 to <4'
            WHEN magnitude < 5 THEN '4 to <5'
            ELSE '5 or higher'
        END AS magnitude_band, COUNT(*) AS event_count
        FROM vw_earthquake_event_details {where}
        GROUP BY magnitude_band ORDER BY magnitude_band
        """,
        params,
    )

    peak_day = activity.loc[activity["event_count"].idxmax()]
    top_place = top_locations.iloc[0]["place"] if not top_locations.empty else "N/A"
    st.info(
        f"Analyst note: the busiest observed day was {peak_day['event_date']:%Y-%m-%d} "
        f"with {int(peak_day['event_count'])} events. The most frequent reported "
        f"location was {top_place}."
    )

    map_data = _read_view(
        f"""
        SELECT event_id, place, magnitude, longitude, latitude, depth_km
        FROM vw_earthquake_event_details {where}
            AND longitude IS NOT NULL AND latitude IS NOT NULL
        ORDER BY magnitude DESC LIMIT 1500
        """,
        params,
    )
    render_charts(activity, top_locations, magnitude_buckets, map_data)


if __name__ == "__main__":
    main()
