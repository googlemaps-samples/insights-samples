<!--
 Copyright 2026 Google LLC

 Licensed under the Apache License, Version 2.0 (the "License");
 you may not use this file except in compliance with the License.
 You may obtain a copy of the License at

     https://www.apache.org/licenses/LICENSE-2.0

 Unless required by applicable law or agreed to in writing, software
 distributed under the License is distributed on an "AS IS" BASIS,
 WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 See the License for the specific language governing permissions and
 limitations under the License.
-->

# Population Dynamics Insights: County-Level Unemployment Nowcasting

> **⚠️ Important Requirement:** To run the queries in this notebook, your Google Cloud Project must have access to the **US Population Dynamics Insights dataset**. For instructions on how to request and configure access, see [Set up Population Dynamics Insights](https://developers.google.com/maps/documentation/population-dynamics-insights/cloud-setup).

### Overall Goal

This guide demonstrates how to use **Population Dynamics Insights (PDI)** embeddings (`v2_1_s2_z12`, with automatic schema compatibility for `v1_s2_z12` sample datasets) for **nowcasting** US county-level monthly unemployment rates.

**The Scenario:** Official economic statistics such as monthly county unemployment rates are often published with a delay or with partial geographic coverage. Suppose you have historical unemployment data for all US counties and current-month measurements for only a subset of counties. By enriching a LightGBM regression model with PDI's 330-dimensional spatial embeddings, you can accurately estimate ("nowcast") the current month's unemployment rate for the remaining unobserved counties.

The notebook aggregates native S2 Level 12 PDI embeddings to all 3,100+ US counties in seconds using pure BigQuery Census Block Group population weighting (`bigquery-public-data.geo_census_blockgroups.us_blockgroups_national` and `bigquery-public-data.census_bureau_acs.blockgroup_2018_5yr`), fetches simplified county geometries from BigQuery public boundaries (with no Earth Engine API, external UDFs, Google Drive mounts, or manual GeoJSON downloads), visualizes an embedding dimension across the contiguous US and New York State, and compares three feature sets (`Past Unemployment`, `Embeddings Only`, and `Embeddings + Past Unemployment`) under both a **6-month historical window** and a **1-month minimized historical window**.

> **Tip:** If you need to aggregate PDI embeddings over custom polygons (such as retail trade areas or custom catchment boundaries) rather than US counties, see the [WorldPop-Weighted Custom Boundary Aggregation notebook](https://github.com/googlemaps-samples/insights-samples/blob/main/population_dynamics_insights/notebooks/worldpop_weighted_custom_boundary_aggregation/pdi_worldpop_weighted_custom_boundary_aggregation.ipynb).

### Key Technologies Used

*   **[Population Dynamics Insights](https://developers.google.com/maps/documentation/population-dynamics-insights/overview):** Provides 330-dimensional S2 Level 12 embeddings capturing aggregated Search Trends, Maps, Busyness, Weather, and Air Quality signals.
*   **[BigQuery GIS](https://cloud.google.com/bigquery):** Maps Census Block Groups to S2 Level 12 hex tokens natively using `S2_CELLIDFROMPOINT`, computes population-weighted county aggregations via 5-digit FIPS codes, and exports simplified county geometries (`ST_SIMPLIFY` / `ST_ASTEXT`) natively in the data warehouse.
*   **[BigQuery Public Datasets (US Census Bureau ACS & TIGER/Line)](https://cloud.google.com/bigquery/public-data):** Supplies Census Block Group internal points (`geo_census_blockgroups.us_blockgroups_national`), ACS 5-year block group population counts (`census_bureau_acs.blockgroup_2018_5yr`), and US county and state boundary geometries (`geo_us_boundaries.counties` and `states`).
*   **[Data Commons Python API V2](https://docs.datacommons.org/api/python/v2/):** Uses `datacommons-client[Pandas]` to fetch monthly county-level `UnemploymentRate_Person` time series.
*   **[LightGBM](https://lightgbm.readthedocs.io/) & [GeoPandas](https://geopandas.org/):** Trains gradient-boosted regression models and renders county choropleth maps.

### How to Use This Notebook

1.  **Launch the Notebook:**
    *   Open in **[Google Colab](https://colab.research.google.com/github/googlemaps-samples/insights-samples/blob/main/population_dynamics_insights/notebooks/nowcasting/pdi_nowcasting_example.ipynb)**
    *   Open in **[Colab Enterprise](https://console.cloud.google.com/vertex-ai/colab/import/https:%2F%2Fraw.githubusercontent.com%2Fgooglemaps-samples%2Finsights-samples%2Fmain%2Fpopulation_dynamics_insights%2Fnotebooks%2Fnowcasting%2Fpdi_nowcasting_example.ipynb?utm_source=pdi_notebooks)**
    *   Open in **[BigQuery Studio](https://console.cloud.google.com/bigquery/import?url=https://github.com/googlemaps-samples/insights-samples/blob/main/population_dynamics_insights/notebooks/nowcasting/pdi_nowcasting_example.ipynb&utm_source=pdi_notebooks)**
2.  **Prerequisites:** Enable the **BigQuery API** in your Google Cloud Project, and ensure your project has access to the US Population Dynamics Insights dataset (`population_dynamics___us.v2_1_s2_z12` or a `v1_s2_z12` sample table).
3.  **Authentication in Google Colab:** Open the **Secrets** tab (the key icon in the left sidebar) and add two secrets with notebook access enabled:
    *   `GCP_PROJECT_ID`: Your Google Cloud Project ID.
    *   `DC_API_KEY`: Your Data Commons API key. For instructions on obtaining a key (including trial keys), see the [Authentication Section](https://docs.datacommons.org/api/python/v2/#authentication) of the Data Commons Python API V2 documentation.
    *   *(Optional)* In Colab Enterprise, BigQuery Studio, or local Jupyter environments where Colab Secrets are unavailable, the notebook automatically falls back to `google.auth.default()` and prompts interactively for `DC_API_KEY`.
4.  **Run the Cells:** Execute the cells in order from top to bottom. You can optionally customize `PDI_TABLE`, `SNAPSHOT_DATE`, or `TEST_MONTH` using the notebook form fields.

### Data Attribution & Licensing

*   **US Census Bureau ACS & TIGER/Line Boundaries:** Population weighting and county geometries use BigQuery public datasets (`bigquery-public-data.census_bureau_acs.blockgroup_2018_5yr`, `bigquery-public-data.geo_census_blockgroups.us_blockgroups_national`, and `bigquery-public-data.geo_us_boundaries.counties` / `states`), sourced from the US Census Bureau (public domain).
*   **Data Commons:** County-level monthly unemployment observations (`UnemploymentRate_Person`) are retrieved via the public [Data Commons API](https://datacommons.org/) (sourced from the US Bureau of Labor Statistics).
