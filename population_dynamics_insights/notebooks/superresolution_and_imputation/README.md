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

# PDI Spatial Super-Resolution and Imputation

> **⚠️ Important Requirement:** To run the queries in this notebook, your Google Cloud Project must have access to the **US Population Dynamics Insights dataset**. For instructions on how to request and configure access, see [Set up Population Dynamics Insights](https://developers.google.com/maps/documentation/population-dynamics-insights/cloud-setup).

### Overall Goal

This guide demonstrates how to use **Population Dynamics Insights (PDI)** S2 Level 12 embeddings (`v2_1_s2_z12`) for two core geospatial machine learning tasks:

1. **Spatial Super-Resolution (County -> ZCTA and Native S2 Level 12):** Train a regularized linear model (`Ridge`) on coarse county-level ground truth and predict fine-grained outcomes at the ZIP Code Tabulation Area (ZCTA) level and down to native S2 Level 12 grid cells (~3-6 km²).
2. **Spatial Imputation (ZCTA -> ZCTA across Held-Out Counties):** Train `Ridge` and `LightGBM` models on ZCTAs in a configurable fraction of counties (default 20%) to impute socioeconomic and health indicators across the remaining held-out counties (80%), and inspect feature importance across the **PDI v2.1 5-slice vector layout** (Search Trends, Maps, Busyness, Weather, and Air Quality).

All county and ZCTA aggregations and simplified boundary geometries are computed natively in pure BigQuery using US Census Bureau ACS Block Group population weighting and public US Census boundaries. No Earth Engine API setup, external UDFs, Google Drive mounts, or manual GeoJSON downloads are required.

> **Tip (Custom Trade Areas & Sub-Cell Weighting):** Pure BigQuery Block Group weighting scales across multiple states or the entire US in seconds without external API quotas. If you need sub-cell 100m WorldPop raster weighting on a smaller set of custom trade-area polygons (such as retail catchments or custom districts), see the companion [WorldPop-Weighted Custom Boundary Aggregation notebook](https://github.com/googlemaps-samples/insights-samples/blob/main/population_dynamics_insights/notebooks/worldpop_weighted_custom_boundary_aggregation/pdi_worldpop_weighted_custom_boundary_aggregation.ipynb).

### Key Technologies Used

*   **[Population Dynamics Insights](https://developers.google.com/maps/documentation/population-dynamics-insights/overview):** Provides 330-dimensional S2 Level 12 embeddings (`v2_1_s2_z12`, with automatic schema fallback for `v1_s2_z12` sample tables).
*   **[BigQuery GIS](https://cloud.google.com/bigquery) & US Census Public Datasets:** Performs pure BigQuery Census Block Group population-weighted spatial aggregation (`S2_CELLIDFROMPOINT`, `S2_COVERINGCELLIDS`) and returns simplified boundary geometries directly from `bigquery-public-data.geo_us_boundaries`, `bigquery-public-data.geo_census_blockgroups`, and `bigquery-public-data.census_bureau_acs`.
*   **[Data Commons Python API V2 (`datacommons-client`)](https://docs.datacommons.org/api/python/v2/):** Programmatically fetches county and ZCTA socioeconomic and health indicators (`Count_Person`, higher education attainment, median age, median household income, asthma, and high blood pressure).
*   **[s2sphere](https://pypi.org/project/s2sphere/), [Shapely](https://shapely.readthedocs.io/), & [GeoPandas](https://geopandas.org/):** Decodes native S2 Level 12 hex tokens into polygons for hyper-local spatial visualization.
*   **[scikit-learn](https://scikit-learn.org/) & [LightGBM](https://lightgbm.readthedocs.io/):** Trains `Ridge` and gradient-boosted decision tree models for super-resolution and imputation.

### How to Use This Notebook

1.  **Launch the Notebook:**
    *   Open in **[Google Colab](https://colab.research.google.com/github/googlemaps-samples/insights-samples/blob/main/population_dynamics_insights/notebooks/superresolution_and_imputation/pdi_superresolution_and_imputation_example.ipynb)**
    *   Open in **[Colab Enterprise](https://console.cloud.google.com/vertex-ai/colab/import/https:%2F%2Fraw.githubusercontent.com%2Fgooglemaps-samples%2Finsights-samples%2Fmain%2Fpopulation_dynamics_insights%2Fnotebooks%2Fsuperresolution_and_imputation%2Fpdi_superresolution_and_imputation_example.ipynb?utm_source=pdi_notebooks)**
    *   Open in **[BigQuery Studio](https://console.cloud.google.com/bigquery/import?url=https://github.com/googlemaps-samples/insights-samples/blob/main/population_dynamics_insights/notebooks/superresolution_and_imputation/pdi_superresolution_and_imputation_example.ipynb&utm_source=pdi_notebooks)**
2.  **Prerequisites:** Enable the **BigQuery API** in your Google Cloud Project and ensure your project has access to the US Population Dynamics Insights BigQuery listing.
3.  **Authentication (Colab Secrets):** In the Colab left sidebar, open the **Secrets** tab (key icon) and add two secrets:
    *   `GCP_PROJECT_ID`: Your Google Cloud Project ID with PDI BigQuery access.
    *   `DC_API_KEY`: Your Data Commons V2 API key. For instructions on obtaining a key (including a trial key), see the [Authentication section](https://docs.datacommons.org/api/python/v2/#authentication) of the Data Commons Python API V2 documentation.
    *   *(If running outside consumer Colab, such as Colab Enterprise or local Jupyter, the notebook automatically falls back to Application Default Credentials and prompts securely for `DC_API_KEY`.)*
4.  **Configure & Run:** Adjust `PDI_TABLE`, `SNAPSHOT_DATE`, `TARGET_STATES`, or `TRAINING_FRACTION` as needed, then run the cells in order from top to bottom.

### Data Attribution & Licensing

*   **US Census Bureau ACS & TIGER/Line Public Datasets:** Population-weighted spatial aggregations and simplified boundary geometries use BigQuery Public Datasets: `bigquery-public-data.geo_census_blockgroups.us_blockgroups_national`, `bigquery-public-data.census_bureau_acs` (`blockgroup_2018_5yr`, `county_2020_5yr`, and `zcta_2020_5yr`), and `bigquery-public-data.geo_us_boundaries` (`counties`, `states`, and `zip_codes`).
*   **Data Commons:** Socioeconomic and public health ground-truth indicators are retrieved via the [Data Commons V2 API](https://docs.datacommons.org/api/python/v2/).
