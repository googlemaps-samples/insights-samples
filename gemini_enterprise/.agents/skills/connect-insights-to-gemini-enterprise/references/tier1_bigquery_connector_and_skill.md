# Pattern 1: Federated BigQuery Connector + Companion SQL Skill

Expose **Places Insights** (GA), **Roads Management Insights** (GA), **Street View Insights metadata** (GA; **Street View Insights LiDAR add-on (where enabled; Preview / Experimental)**), **Weather Insights** (Experimental), and **Earth AI** (Experimental) tables directly in the main **Gemini Enterprise web app** via the `v1alpha` connector (**Preview**; project allowlist required) without deploying a custom backend service.

## 1. Prerequisites, Analytics Hub Subscriptions & User IAM

1. **Authenticate & resolve `{PROJECT_NUMBER}`:**
   ```bash
   gcloud auth application-default login
   PROJECT_ID="your-gcp-project"
   PROJECT_NUMBER="$(gcloud projects describe "${PROJECT_ID}" --format="value(projectNumber)")"
   ```
2. **Select Discovery Engine regional endpoint (`LOCATION` must match your Gemini Enterprise app):**
   ```bash
   # Global (default):
   GE_LOCATION="global"
   BASE_URL="https://discoveryengine.googleapis.com"
   # For US or EU multi-region apps, switch BOTH vars together:
   # GE_LOCATION="us" && BASE_URL="https://us-discoveryengine.googleapis.com"
   # GE_LOCATION="eu" && BASE_URL="https://eu-discoveryengine.googleapis.com"
   ```
3. **Subscribe to Analytics Hub datasets & enable APIs:**
   - Ensure your project has subscribed to your target Analytics Hub datasets (`places_insights___us` / `___gb` / `___sample`, your `{RMI_DATASET}`, and `imagery_insights___us`), then list them with `bq ls --project_id="${PROJECT_ID}"` to verify exact dataset IDs.
   - Enable APIs and grant end-user BigQuery roles (grant `roles/bigquery.jobUser` on the billing project and `roles/bigquery.dataViewer` on the dataset project if separated; queries run under user OAuth):
   ```bash
   gcloud services enable discoveryengine.googleapis.com bigquery.googleapis.com --project="${PROJECT_ID}"

   gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
     --member="user:{USER_EMAIL}" --role="roles/bigquery.jobUser"
   gcloud projects add-iam-policy-binding "${PROJECT_ID}" \
     --member="user:{USER_EMAIL}" --role="roles/bigquery.dataViewer"
   ```

## 2. Generate & Create the Read-Only `bigquery_mcp` (v2) Connector

Generate `bigquery_connector.json` (restricting `enabledActions` strictly to the 7 read-only tools), `geospatial-insights-bigquery/SKILL.md`, and `README_PATTERN1.txt`:

```bash
COLLECTION_ID="my_geospatial_bq_connector"
ENGINE_ID="your-ge-engine-id"
SKILL_DIR="gemini_enterprise/plugins/geospatial-insights/skills/connect-insights-to-gemini-enterprise"

python3 "${SKILL_DIR}/scripts/generate_ge_scaffold.py" \
  --pattern 1 --project "${PROJECT_ID}" --project-number "${PROJECT_NUMBER}" \
  --engine-id "${ENGINE_ID}" --collection-id "${COLLECTION_ID}" --ge-location "${GE_LOCATION}" --out-dir /tmp/ge_pattern1
```

Create the connector from the generated JSON payload (`FEDERATED` + `ACTIONS` modes) and poll until `state == "ACTIVE"` and `actionState == "ACTIVE"`:

```bash
TOKEN="$(gcloud auth application-default print-access-token)"

curl -sS -X POST \
  -H "Authorization: Bearer ${TOKEN}" \
  -H "Content-Type: application/json" \
  -H "X-Goog-User-Project: ${PROJECT_ID}" \
  "${BASE_URL}/v1alpha/projects/${PROJECT_ID}/locations/${GE_LOCATION}:setUpDataConnector" \
  -d @/tmp/ge_pattern1/bigquery_connector.json

curl -sS -H "Authorization: Bearer ${TOKEN}" \
  -H "X-Goog-User-Project: ${PROJECT_ID}" \
  "${BASE_URL}/v1alpha/projects/${PROJECT_ID}/locations/${GE_LOCATION}/collections/${COLLECTION_ID}/dataConnector"
```

> **Troubleshooting `403 PERMISSION_DENIED` / `FAILED_PRECONDITION`:** `v1alpha:setUpDataConnector` for `bigquery_mcp` (v2) requires your `${PROJECT_ID}` to be allowlisted for Gemini Enterprise Preview connectors. Confirm API enablement and request allowlisting through your Google Cloud account team if `setUpDataConnector` rejects the connector payload.

## 3. Safely Merge & Attach the Data Store to Gemini Enterprise

Once active, the new data store ID is `${COLLECTION_ID}_table`.

> **WARNING (`updateMask=dataStoreIds` overwrites existing stores):** Always `GET` the engine first to inspect existing `dataStoreIds` and pass the **merged** array to `PATCH`, or existing data stores will be detached. Connector and engine `locations/${GE_LOCATION}` must match.

```bash
# 1) Read existing dataStoreIds on your engine:
curl -sS -H "Authorization: Bearer ${TOKEN}" \
  -H "X-Goog-User-Project: ${PROJECT_ID}" \
  "${BASE_URL}/v1alpha/projects/${PROJECT_ID}/locations/${GE_LOCATION}/collections/default_collection/engines/${ENGINE_ID}"

# 2) Merge existing IDs with "${COLLECTION_ID}_table" and PATCH:
curl -sS -X PATCH \
  -H "Authorization: Bearer ${TOKEN}" \
  -H "Content-Type: application/json" \
  -H "X-Goog-User-Project: ${PROJECT_ID}" \
  "${BASE_URL}/v1alpha/projects/${PROJECT_ID}/locations/${GE_LOCATION}/collections/default_collection/engines/${ENGINE_ID}?updateMask=dataStoreIds" \
  -d '{"dataStoreIds": ["<EXISTING_STORE_ID_IF_ANY>", "'"${COLLECTION_ID}"'_table"]}'
```

*Note:* If an app was created in Cloud Console with zero data stores, link the first data store in **Cloud Console -> Gemini Enterprise -> Connected data stores** before calling `PATCH` for additional stores.

## 4. Upload the Companion Geospatial SQL `SKILL.md`

Upload `/tmp/ge_pattern1/geospatial-insights-bigquery/SKILL.md` into Gemini Enterprise so NL-to-SQL queries obey Geospatial Analytics schema and privacy rules:

1. Open the Gemini Enterprise web app -> navigation menu -> **Skills** -> **Add** -> **Upload** your Markdown file or ZIP archive containing `/tmp/ge_pattern1/geospatial-insights-bigquery/SKILL.md` (folder name must match `name: geospatial-insights-bigquery`; if Skills UI is unavailable, paste the rules into your Custom Agent instructions).
2. Enforced SQL invariants in the generated `SKILL.md`:
   * **Global SQL safety:** Always run read-only `SELECT` queries via `execute_sql_readonly` (alongside the read-only actions declared in `bapConfig.enabledActions`) with fully qualified `` `{PROJECT_ID}.{DATASET}.{TABLE}` `` names and spatial/date predicates (`ST_DWITHIN`, `ST_INTERSECTS`). Never emit DML or DDL, and never run unpartitioned `SELECT *`.
   * **Places Insights (`places_insights___{region}`):** Include `SELECT WITH AGGREGATION_THRESHOLD` on `places` and `places_historical`, and omit it when calling `PLACES_COUNT*` TVFs (`PLACES_COUNT_V2`, `PLACES_COUNT_CHANGE`, `PLACES_COUNT_PER_GEO`, `PLACES_COUNT_PER_H3`, `PLACES_COUNT_PER_TYPE_V2`).
   * **Roads Management Insights (`{RMI_DATASET}`):** Discover your subscribed dataset name via `bq ls`, always filter `recent_roads_data` and `historical_travel_time` on `record_time` with `duration_in_seconds IS NOT NULL`, and compute delay via `duration_in_seconds - static_duration_in_seconds`.
   * **Street View Insights (`imagery_insights*`):** Query `*_latest` views (`cropped_observations_latest`, `full_frame_observations_latest`, `pano_observations_latest`); note `pano_id` (nullable `STRING`) is present on all three `*_latest` views (`COALESCE(pano_id, REGEXP_EXTRACT(observation_id, r'^o1:(.+)_[0-9]+:'), observation_id)` when NULL); join any enabled **Street View Insights LiDAR add-on** metadata via `capture_id` / `observation_id`; and never output raw `gs://` URIs.

## 5. Starter SQL Queries & Prompts to Test Pattern 1

1. **Places Insights (privacy-safe threshold aggregation):**
   * Prompt: *"Count operational EV charging stations and restaurants within 2 km of downtown Austin, grouped by primary type."*
   ```sql
   SELECT WITH AGGREGATION_THRESHOLD
     primary_type,
     COUNT(*) AS place_count
   FROM `{PROJECT_ID}.places_insights___us.places`
   WHERE business_status = 'OPERATIONAL'
     AND primary_type IN ('electric_vehicle_charging_station', 'restaurant')
     AND ST_DWITHIN(point, ST_GEOGPOINT(-97.7431, 30.2672), 2000)
   GROUP BY primary_type;
   ```
2. **Roads Management Insights (partition-pruned delay):**
   * Prompt: *"List the top 10 road segments by average traffic delay over the past 24 hours."*
   ```sql
   SELECT
     selected_route_id,
     AVG(duration_in_seconds - static_duration_in_seconds) AS avg_delay_sec
   FROM `{PROJECT_ID}.{RMI_DATASET}.historical_travel_time`
   WHERE record_time >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 24 HOUR)
     AND duration_in_seconds IS NOT NULL
   GROUP BY selected_route_id
   ORDER BY avg_delay_sec DESC
   LIMIT 10;
   ```
3. **Street View Insights (wide-frame `pano_id` deduplication with spatial filter, zero `gs://` URIs):**
   * Prompt: *"Summarize detected utility poles and traffic signs within 2 km of downtown Austin by capture panorama without returning any raw storage URIs."*
   ```sql
   SELECT
     asset_type,
     COUNT(DISTINCT COALESCE(pano_id, REGEXP_EXTRACT(observation_id, r'^o1:(.+)_[0-9]+:'), observation_id)) AS pano_count
   FROM `{PROJECT_ID}.imagery_insights___us.full_frame_observations_latest`
   WHERE ST_DWITHIN(
     ST_GEOGPOINT(location.longitude, location.latitude),
     ST_GEOGPOINT(-97.7431, 30.2672),
     2000
   )
   GROUP BY asset_type
   ORDER BY pano_count DESC;
   ```

## 6. End-User Activation

1. Open the main **Gemini Enterprise web app** home screen (click **New chat** if currently inside a dedicated agent page).
2. Click **Manage your data** in the prompt box, authorize BigQuery OAuth once, and toggle the **BigQuery Geospatial Insights** connector **ON**.
