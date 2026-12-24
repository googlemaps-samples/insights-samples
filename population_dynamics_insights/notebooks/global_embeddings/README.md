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

# 🌍 PDI Global Embeddings: Cross-Country Economic Prediction

> **⚠️ Important Requirement:** To run the queries in this notebook, your Google Cloud Project must be subscribed to the **Population Dynamics Insights (PDI)** datasets for the selected European countries (`BE`, `CH`, `DE`, `ES`, `FR`, `IT`, `NL`, `PT`). All 8 countries are available as PDI country listings. Ensure all countries use the same PDI model version (default `v2_1_s2_z12`), as embedding spaces are not comparable across versions. For setup instructions, see [Set up Population Dynamics Insights](https://developers.google.com/maps/documentation/population-dynamics-insights/cloud-setup) and [Model versions](https://developers.google.com/maps/documentation/population-dynamics-insights/model-versions).

### Overall Goal

This guide demonstrates how to use **Population Dynamics Insights (PDI)** global embeddings for zero-shot cross-country prediction.

**The Scenario:** You want to estimate regional per-capita GDP across Eurostat NUTS 3 regions in a held-out European country (France by default) where local training labels are unavailable. Because PDI embeds locations worldwide into a shared 330-dimensional behavioral and environmental representation, a model trained on seven European countries (`BE`, `CH`, `DE`, `ES`, `IT`, `NL`, `PT`) can generalize directly to an unseen country (`FR`).

The notebook aggregates native S2 Level 12 cell embeddings (`v2_1_s2_z12`) to Eurostat NUTS 3 polygons in Python using `s2sphere` and `geopandas`, fetches official regional per-capita GDP ground truth via the Data Commons Python API V2, compares regularized linear and gradient-boosted regressors (`Ridge`, `RidgeCV`, and `HistGradientBoostingRegressor`), evaluates individual PDI v2.1 embedding slices, and visualizes actual versus predicted regional GDP as side-by-side choropleth maps and a scatter plot.

### Key Technologies Used

*   **[Population Dynamics Insights](https://developers.google.com/maps/documentation/population-dynamics-insights/overview):** Provides 330-dimensional S2 Level 12 embeddings (`v2_1_s2_z12`) across 5 data-source slices: Search Trends (`0-127`), Maps (`128-207`), Busyness (`208-273`), Weather (`274-317`), and Air Quality (`318-329`). Also supports legacy `v1_s2_z12` tables via automatic `INFORMATION_SCHEMA.COLUMNS` schema detection.
*   **[BigQuery](https://cloud.google.com/bigquery):** Stores and serves the subscribed multi-country PDI S2 tables (`population_dynamics___<country_code>.v2_1_s2_z12`).
*   **[S2 Geometry (`s2sphere`)](https://pypi.org/project/s2sphere/) & [GeoPandas](https://geopandas.org/):** Decodes S2 Level 12 hex tokens into WGS 84 centroids and polygons and performs region-agnostic, zero-write spatial aggregation against Eurostat NUTS 3 boundaries.
*   **[Eurostat GISCO](https://ec.europa.eu/eurostat/web/gisco/geodata/statistical-units/territorial-units-statistics):** Provides official European NUTS 3 administrative boundary GeoJSON polygons (`NUTS_RG_10M_2021_4326_LEVL_3.geojson`, with automatic `2024` fallback).
*   **[Data Commons Python API V2 (`datacommons-client`)](https://docs.datacommons.org/api/python/v2/):** Programmatically fetches Eurostat NUTS 3 nominal per-capita GDP (`Amount_EconomicActivity_GrossDomesticProduction_Nominal_AsAFractionOf_Count_Person`).
*   **[Scikit-Learn](https://scikit-learn.org/), [Matplotlib](https://matplotlib.org/), & [Seaborn](https://seaborn.pydata.org/):** Trains and evaluates cross-country regression models and renders side-by-side choropleth maps and diagnostic plots.

### How to Use This Notebook

1.  **Launch the Notebook:**
    *   Open in **[Google Colab](https://colab.research.google.com/github/googlemaps-samples/insights-samples/blob/main/population_dynamics_insights/notebooks/global_embeddings/pdi_global_embeddings_example.ipynb)**
    *   Open in **[Colab Enterprise](https://console.cloud.google.com/vertex-ai/colab/import/https:%2F%2Fraw.githubusercontent.com%2Fgooglemaps-samples%2Finsights-samples%2Fmain%2Fpopulation_dynamics_insights%2Fnotebooks%2Fglobal_embeddings%2Fpdi_global_embeddings_example.ipynb?utm_source=pdi_notebooks)**
    *   Open in **[BigQuery Studio](https://console.cloud.google.com/bigquery/import?url=https://github.com/googlemaps-samples/insights-samples/blob/main/population_dynamics_insights/notebooks/global_embeddings/pdi_global_embeddings_example.ipynb&utm_source=pdi_notebooks)**
2.  **Prerequisites:**
    *   Enable the **BigQuery API** in your Google Cloud Project.
    *   Subscribe your Google Cloud Project to the PDI listings for the European countries you want to include (default: `BE`, `CH`, `DE`, `ES`, `FR`, `IT`, `NL`, `PT`).
    *   Obtain a **Data Commons API Key** (including trial key options) by following the [Authentication Section](https://docs.datacommons.org/api/python/v2/#authentication) of the [Data Commons Python API V2 documentation](https://docs.datacommons.org/api/python/v2/).
3.  **Configure Colab Secrets:** In the Colab **Secrets** tab (the key icon in the left sidebar), add two secrets and grant notebook access:
    *   `GCP_PROJECT_ID`: Your Google Cloud Project ID.
    *   `DC_API_KEY`: Your Data Commons API Key.
    *   *(If you run in BigQuery Studio, Colab Enterprise, or a local Jupyter environment without Colab Secrets, the notebook automatically falls back to `google.auth.default()` and prompts securely for `DC_API_KEY`.)*
4.  **Run the Cells:** Execute the cells in order from top to bottom. You can customize `COUNTRIES`, `TEST_COUNTRY`, `DATASET_PREFIX`, `TABLE_NAME`, `SNAPSHOT_DATE`, `NUTS_YEAR`, and `L2_NORMALIZE_AGGREGATED` in Step 2.

### Data Attribution & Licensing

*   **Eurostat / GISCO Administrative Boundaries:** © EuroGeographics for the administrative boundaries. Sourced from [Eurostat GISCO NUTS statistical unit boundaries](https://ec.europa.eu/eurostat/web/gisco/geodata/statistical-units/territorial-units-statistics).
*   **Eurostat Regional GDP via Data Commons:** Regional nominal per-capita GDP data sourced from Eurostat and accessed via [Google Data Commons](https://datacommons.org/).
