---
applyTo: "src/dashboard/**"
---

# BI Instructions

- Query curated analytical SQL views only; never read raw files or base tables.
- Expensive read-only queries use `st.cache_data(ttl=300)` with all relevant
  query/filter parameters included in the cache key.
- Use `st.metric` for KPI cards, including value, previous-period delta, and a
  trend sparkline when history is available.
- Keep each KPI card free of tables and limit charts to three series.
- Use Altair or Plotly interactive charts with titles, axis labels, and a
  consistent palette.
- Prominently show the latest data timestamp and warn when it is over one hour
  old.
