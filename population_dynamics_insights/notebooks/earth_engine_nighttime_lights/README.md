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

# Population Dynamics Insights: Predicting Nighttime Lights with Google Earth Engine

> **Important Requirement:** To run the queries in this notebook, your Google Cloud Project must have access to the **US Population Dynamics Insights dataset**. For instructions on how to request and configure access, see [Set up Population Dynamics Insights](https://developers.google.com/maps/documentation/population-dynamics-insights/cloud-setup).

### Overall Goal

This guide demonstrates how to combine **Population Dynamics Insights (PDI)** embeddings from BigQuery with **VIIRS Nighttime Lights** satellite imagery from **Google Earth Engine (GEE)** using BigQuery's native [`ST_REGIONSTATS`](https://cloud.google.com/bigquery/docs/reference/standard-sql/geography_functions#st_regionstats) function to train and evaluate spatial regression models directly on native **S2 Level 12 cells** (`v2_1_s2_z12`).

**The Scenario:** You want to evaluate how well PDI's 330-dimensional behavioral and environmental embeddings capture real-world human activity intensity, proxied by satellite-observed nighttime light radiance. Unlike legacy workflows that aggregate data to postal codes (ZCTAs), require registering a project for the Earth Engine Python client, or rely on slow asynchronous Google Drive GeoJSON exports, this notebook operates directly on PDI's native S2 Level 12 grid (~4 to 5 km^2 cells), converts S2 tokens to BigQuery `GEOGRAPHY` polygons inline via the CARTO Analytics Toolbox (`carto-os.carto.S2_BOUNDARY` and `carto-os.carto.S2_FROMTOKEN`), and computes zonal mean VIIRS radiance in a single BigQuery SQL query via `ST_REGIONSTATS`.

### Key Technologies Used

*   **[Population Dynamics Insights](https://developers.google.com/maps/documentation/population-dynamics-insights/overview):** Provides 330-dimensional L2-normalized embeddings capturing Search trends, Maps points of interest, Busyness, Weather, and Air Quality at S2 Level 12 resolution.
*   **[BigQuery & `ST_REGIONSTATS`](https://cloud.google.com/bigquery/docs/raster-data):** Stores and filters PDI S2 embeddings (with an automatic `INFORMATION_SCHEMA.COLUMNS` adapter supporting both `v2_1_s2_z12` / `v1_1_s2_z12` and `v1_s2_z12` schemas) and computes zonal statistics directly in SQL using CARTO Analytics Toolbox S2 boundary conversion.
*   **[Google Earth Engine Public Catalog](https://developers.google.com/earth-engine/datasets/catalog/NOAA_VIIRS_DNB_ANNUAL_V22):** Supplies the VIIRS Nighttime Day/Night Annual Band Composites V2.2 (`NOAA/VIIRS/DNB/ANNUAL_V22`, ~464m native resolution), queried directly in BigQuery via single-image `ee://` URIs (for example, `ee://NOAA/VIIRS/DNB/ANNUAL_V22/20240101`, `'median'` band).
*   **Python Libraries:** **[s2sphere](https://pypi.org/project/s2sphere/)** and **[Shapely](https://shapely.readthedocs.io/)** (local S2 cell geometry decoding for plotting), **[GeoPandas](https://geopandas.org/)** (spatial mapping), **[Scikit-Learn](https://scikit-learn.org/)** (`LinearRegression`, `Ridge`, and `KNeighborsRegressor`), **[Matplotlib](https://matplotlib.org/)**, and **[Seaborn](https://seaborn.pydata.org/)**.

*Note: This notebook executes BigQuery queries including `ST_REGIONSTATS` that may incur BigQuery costs. See [BigQuery Pricing](https://cloud.google.com/bigquery/pricing) for details.*

### The Step-by-Step Workflow

1.  **Setup & Authentication:** Authenticate to Google Cloud and initialize the BigQuery client.
2.  **Query PDI Embeddings & VIIRS Radiance in BigQuery:** Query S2 Level 12 embeddings for a target state (default: `New York`, expandable to multiple comma-separated states) with automatic `INFORMATION_SCHEMA.COLUMNS` schema detection, converting S2 tokens to polygons via `carto-os.carto.S2_BOUNDARY(carto-os.carto.S2_FROMTOKEN(...))` and computing zonal mean VIIRS radiance inline via `ST_REGIONSTATS` with zero Earth Engine Python client setup or Google Drive exports.
3.  **Decode S2 Polygons for Mapping:** Decode S2 hex tokens to Shapely polygons locally using `s2sphere` and build a GeoPandas `GeoDataFrame`.
4.  **Exploratory Mapping:** Visualize actual VIIRS nighttime light radiance across S2 Level 12 cells using GeoPandas.
5.  **Model Training & Evaluation:** Train `LinearRegression`, `Ridge(alpha=1.0)`, and `KNeighborsRegressor(n_neighbors=5)` on an 80/20 train/test split and report R^2, RMSE, MAE, and Pearson r.
6.  **Visual Diagnostics:** Compare actual vs. predicted scatter plots for all models and side-by-side S2 choropleth maps of actual radiance, predicted radiance, and spatial residuals on the held-out test set.

### How to Use This Notebook

1.  **Launch the Notebook:**
    *   Open in **[Google Colab](https://colab.research.google.com/github/googlemaps-samples/insights-samples/blob/main/population_dynamics_insights/notebooks/earth_engine_nighttime_lights/pdi_earth_engine_nighttime_lights.ipynb)**
    *   Open in **[Colab Enterprise](https://console.cloud.google.com/vertex-ai/colab/import/https:%2F%2Fraw.githubusercontent.com%2Fgooglemaps-samples%2Finsights-samples%2Fmain%2Fpopulation_dynamics_insights%2Fnotebooks%2Fearth_engine_nighttime_lights%2Fpdi_earth_engine_nighttime_lights.ipynb?utm_source=pdi_notebooks)**
    *   Open in **[BigQuery Studio](https://console.cloud.google.com/bigquery/import?url=https://github.com/googlemaps-samples/insights-samples/blob/main/population_dynamics_insights/notebooks/earth_engine_nighttime_lights/pdi_earth_engine_nighttime_lights.ipynb&utm_source=pdi_notebooks)**
2.  **Prerequisites:** Before running this notebook, you must:
    *   Enable the **BigQuery API** and the **Google Earth Engine API** in your Google Cloud Project. No Earth Engine Python client or Earth Engine project registration is required when using BigQuery `ST_REGIONSTATS`.
    *   **Project Authentication:**
        *   **Standard Colab Users:** Configure a secret in the Colab **Secrets** tab (the key icon on the left sidebar) named `GCP_PROJECT_ID` containing your Google Cloud Project ID, and toggle notebook access on.
        *   **Colab Enterprise / Local Jupyter Users:** No Colab secret is needed. The notebook automatically falls back to `google.auth.default()`.
    *   Ensure your Google Cloud Project has an active subscription/authorization to access the **US Population Dynamics Insights** dataset.
3.  **Permissions:** Ensure your Google Cloud account has BigQuery Data Viewer / Job User permissions and Earth Engine Resource Viewer (`roles/earthengine.viewer`) permissions on your project.
4.  **Run the Cells:** Execute the cells in order from top to bottom. With the default `TARGET_STATE = 'New York'`, the notebook runs interactively in under a minute.

### Data Attribution & Licensing

**[VIIRS Nighttime Day/Night Annual Band Composites V2.2 (`NOAA/VIIRS/DNB/ANNUAL_V22`)](https://developers.google.com/earth-engine/datasets/catalog/NOAA_VIIRS_DNB_ANNUAL_V22):**
This notebook uses annual cloud-free VIIRS Day/Night Band (DNB) nighttime radiance composites from the Google Earth Engine public catalog, queried natively in BigQuery via `ST_REGIONSTATS`.

*   **Provider:** Earth Observation Group (EOG), Payne Institute for Public Policy, Colorado School of Mines ([EOG Annual VNL V2](https://eogdata.mines.edu/products/vnl/#annual_v2)).
*   **Terms of Use:** Colorado School of Mines data, information, and products, regardless of the method of delivery, are not subject to copyright and carry no restrictions on their subsequent use by the public. Once obtained, they may be put to any lawful use. The data is in the public domain and is provided without restriction on use and distribution.
*   **Recommended Citation:** Elvidge, C.D., Zhizhin, M., Ghosh, T., Hsu, F.C., Taneja, J. (2021). Annual time series of global VIIRS nighttime lights derived from monthly averages: 2012 to 2019. *Remote Sensing*, 13(5), 922. [https://doi.org/10.3390/rs13050922](https://doi.org/10.3390/rs13050922)
