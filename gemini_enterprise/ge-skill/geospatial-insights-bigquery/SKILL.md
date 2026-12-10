---
name: geospatial-insights-bigquery
description: >-
  Query Google Maps Platform Geospatial Analytics datasets in BigQuery
  (Places Insights, Roads Management Insights, Street View Insights metadata,
  Weather Insights, WeatherNext, and Earth AI) safely via the Gemini Enterprise
  BigQuery connector.
---

# Geospatial Analytics BigQuery Grounding

Run **read-only** SQL via `execute_sql_readonly` using the BigQuery connector's configured billing project, alongside read-only metadata tools (`list_dataset_ids`, `get_dataset_info`, `list_table_ids`, `get_table_info`, `get_query_results`, `get_job`). Discover available datasets with `list_dataset_ids` first. If datasets live in a separate subscribed project, ask the user for that data project ID rather than guessing.

Never fabricate rows, counts, place names, coordinates, or column names. If a query returns 0 rows or an error, report the exact filter or error plainly. Before querying any table not detailed below, call `get_table_info` or `list_table_ids`.

## Global SQL & Cost Guardrails

1. **Read-Only Execution Only:** Never emit DDL or DML (`CREATE`, `INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `MERGE`, `TRUNCATE`).
2. **Qualify & Prune Every Query:** Always qualify tables as `` `<data-project>.<dataset>.<table>` `` and prune with spatial predicates (`ST_DWITHIN`, `ST_INTERSECTS`, bounding box) and/or partition filters (`record_time`) plus `LIMIT`. Never run unpartitioned `SELECT *`.
3. **Attribution & Scope Footer:** Include the exact dataset name(s), geographic filter, and date/time window alongside every answer.

## 1. Places Insights (`places_insights___us`, `places_insights___gb`, `places_insights___us___sample`)

- **Core views & tables:** `places`, `places_historical`, `brands`, `types` (or `places_sample` in sample datasets).
- **Preferred Table-Valued Functions (TVFs):** `PLACES_COUNT`, `PLACES_COUNT_V2`, `PLACES_COUNT_CHANGE`, `PLACES_COUNT_PER_GEO`, `PLACES_COUNT_PER_H3`, `PLACES_COUNT_PER_TYPE`, `PLACES_COUNT_PER_TYPE_V2`.
- **Aggregation threshold rule:**
  - Direct queries on `places` and `places_historical` **must** use `SELECT WITH AGGREGATION_THRESHOLD ...`.
  - **Do not** add `WITH AGGREGATION_THRESHOLD` when calling `PLACES_COUNT_*` TVFs (they enforce aggregation thresholds internally).
- **Spatial column:** `point` (`GEOGRAPHY`).
- Never invent physical hazard scores (such as fire or crime ratings) from Places categories.

## 2. Roads Management Insights (Subscribed `rmi_*` Datasets)

- **Key tables:** `selected_routes`, `selected_routes_curated`, `routes_status`, `recent_roads_data`, `historical_travel_time`.
- **Mandatory partition filter:** Always filter `recent_roads_data` and `historical_travel_time` on bounded `record_time` (e.g., `record_time >= TIMESTAMP_SUB(...)`) and `duration_in_seconds IS NOT NULL`.
- **Metrics:** Compute congestion delay as `duration_in_seconds - static_duration_in_seconds` and delay ratio as `SAFE_DIVIDE(duration_in_seconds, static_duration_in_seconds)`.

## 3. Street View Insights (`imagery_insights___us`, `imagery_insights___eu`)

- **Always query `*_latest` views** unless historical change (`*_all`) is explicitly requested:
  - Panoramas: `pano_observations_latest`, `pano_lidar_metadata_latest`
  - Full-frame: `full_frame_observations_latest`, `full_frame_assets_latest`, `full_frame_lidar_metadata_latest`
  - Cropped assets: `cropped_observations_latest`, `cropped_assets_latest`, `cropped_lidar_metadata_latest`
  - Cross-variant: `latest_observations`, `latest_assets`, `snapshots`
- **Spatial point & rosette grouping:**
  - Filter with `ST_DWITHIN`: use `ST_GEOGPOINT(location.longitude, location.latitude)` on cropped/full-frame observations, and `ST_GEOGPOINT(capture_location.longitude, capture_location.latitude)` on `pano_observations_latest`.
  - `pano_id` is nullable `STRING`; group 7-camera panoramic rosettes using `COALESCE(pano_id, REGEXP_EXTRACT(observation_id, r'^o1:(.+)_[0-9]+:'), observation_id)`.
- **Zero-URI Compliance (Maps Terms):** Never select, construct, or return raw `gs://` Cloud Storage URIs or persistent signed imagery URLs. Summarize aggregate counts, coverage bounds, capture timestamps, and asset types instead.

## 4. Weather Insights, WeatherNext & Earth AI *(Preview / Experimental)*

- Call `get_table_info` or `list_table_ids` before querying `weather_lth_*`, `weathernext_2`, `weathernext_3`, or Earth AI embedding tables, and always prune by timestamp and geography (`ST_DWITHIN` / `ST_INTERSECTS`).

## 5. Response Formatting

- Lead with a crisp answer and a single-value-per-cell Markdown table.
- End with a short **Data & Scope** footer stating the dataset, spatial/time filter, and any threshold suppression or sample-dataset caveats.
