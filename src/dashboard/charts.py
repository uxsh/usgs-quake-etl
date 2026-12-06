"""Reusable Altair chart rendering for the analyst dashboard."""

from __future__ import annotations

import altair as alt
import pandas as pd
import streamlit as st


def render_charts(
    activity: pd.DataFrame,
    top_locations: pd.DataFrame,
    magnitude_buckets: pd.DataFrame,
    map_data: pd.DataFrame,
) -> None:
    """Render daily activity, magnitude, location, and coordinate analyses."""
    left, right = st.columns(2)
    left.subheader("Daily event activity")
    left.line_chart(activity.set_index("event_date")[["event_count", "significant_count"]])
    right.subheader("Magnitude distribution")
    right.bar_chart(magnitude_buckets.set_index("magnitude_band")["event_count"])

    st.subheader("Most active reported locations")
    st.bar_chart(top_locations.set_index("place")["event_count"])
    if map_data.empty:
        return

    st.subheader("Geographic event footprint")
    map_chart = (
        alt.Chart(map_data)
        .mark_circle(opacity=0.55)
        .encode(
            x=alt.X("longitude:Q", title="Longitude"),
            y=alt.Y("latitude:Q", title="Latitude"),
            size=alt.Size("magnitude:Q", title="Magnitude"),
            color=alt.Color(
                "depth_km:Q",
                title="Depth (km)",
                scale=alt.Scale(scheme="viridis"),
            ),
            tooltip=["place:N", "magnitude:Q", "depth_km:Q"],
        )
        .properties(title="Event locations (largest 1,500 shown)")
    )
    st.altair_chart(map_chart)
