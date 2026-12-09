# Pattern 1: Federated BigQuery Connector + Companion SQL Skill

Expose **Places Insights** (GA), **Roads Management Insights** (GA), **Street View Insights metadata** (GA; **Street View Insights LiDAR add-on (where enabled; Preview / Experimental)**), **Weather Insights** (Experimental), and **Earth AI** (Experimental) tables directly in **Gemini Enterprise Chat** via the `v1alpha` connector (**Preview**; allowlist required) with zero custom backend code.

## 1. Enable APIs & User IAM

```bash
gcloud services enable discoveryengine.googleapis.com bigquery.googleapis.com \
  --project="{PROJECT_ID}"

# Grant query/read roles on the billing/dataset project (queries run under user OAuth):
gcloud projects add-iam-policy-binding "{PROJECT_ID}" \
  --member="user:{USER_EMAIL}" --role="roles/bigquery.jobUser"
gcloud projects add-iam-policy-binding "{PROJECT_ID}" \
  --member="user:{USER_EMAIL}" --role="roles/bigquery.dataViewer"
```

## 2. Create a Read-Only `bigquery_mcp` (v2) Connector

Pin `locations/global` on `https://discoveryengine.googleapis.com` (for `us` or `eu` multi-region engines, update all three URLs below to `https://us-discoveryengine.googleapis.com` or `https://eu-discoveryengine.googleapis.com` and change `locations/global` to `locations/us` or `locations/eu`). Use `FEDERATED` + `ACTIONS` mode and restrict `enabledActions` strictly to the **7 read-only tools**:

```bash
TOKEN="$(gcloud auth application-default print-access-token)"
curl -sS -X POST \
  -H "Authorization: Bearer ${TOKEN}" \
  -H "Content-Type: application/json" \
  -H "X-Goog-User-Project: {PROJECT_ID}" \
  "https://discoveryengine.googleapis.com/v1alpha/projects/{PROJECT_ID}/locations/global:setUpDataConnector" \
  -d '{
    "collectionId": "{COLLECTION_ID}",
    "collectionDisplayName": "BigQuery Geospatial Insights",
    "dataConnector": {
      "dataSource": "bigquery_mcp",
      "dataSourceVersion": 2,
      "refreshInterval": "86400s",
      "autoRunDisabled": true,
      "entities": [{"entityName": "table"}],
      "connectorModes": ["FEDERATED", "ACTIONS"],
      "params": {
        "auth_type": "AUTHORIZATION_TYPE_UNDEFINED",
        "unused_auth_param": "unused"
      },
      "actionConfig": {
        "isActionConfigured": true,
        "createBapConnection": true,
        "actionParams": {"auth_type": "OAUTH", "billing_project_id": "{PROJECT_ID}"}
      },
      "bapConfig": {
        "supportedConnectorModes": ["ACTIONS"],
        "enabledActions": [
          "execute_sql_readonly", "get_dataset_info", "get_job",
          "get_query_results", "get_table_info", "list_dataset_ids", "list_table_ids"
        ]
      }
    }
  }'
```

> **Troubleshooting `403 PERMISSION_DENIED` / `FAILED_PRECONDITION`:** `v1alpha:setUpDataConnector` for `bigquery_mcp` (v2) requires your `{PROJECT_ID}` to be allowlisted for Gemini Enterprise Preview connectors. Check API enablement and request allowlisting through your Google Cloud account team if `setUpDataConnector` rejects the connector payload.

Poll until `state == "ACTIVE"` and `actionState == "ACTIVE"` (use `COLLECTION_ID` such as `my_geospatial_bq_connector`):

```bash
curl -sS -H "Authorization: Bearer ${TOKEN}" \
  -H "X-Goog-User-Project: {PROJECT_ID}" \
  "https://discoveryengine.googleapis.com/v1alpha/projects/{PROJECT_ID}/locations/global/collections/{COLLECTION_ID}/dataConnector"
```

## 3. Attach the Data Store to Gemini Enterprise

Once active, the data store ID is `{COLLECTION_ID}_table`. Attach it to your engine:

```bash
curl -sS -X PATCH \
  -H "Authorization: Bearer ${TOKEN}" \
  -H "Content-Type: application/json" \
  -H "X-Goog-User-Project: {PROJECT_ID}" \
  "https://discoveryengine.googleapis.com/v1alpha/projects/{PROJECT_ID}/locations/global/collections/default_collection/engines/{ENGINE_ID}?updateMask=dataStoreIds" \
  -d '{"dataStoreIds": ["{COLLECTION_ID}_table"]}'
```

*Note:* If an app was created in Cloud Console with zero data stores, link the first data store in **Cloud Console -> Gemini Enterprise -> Connected data stores** before calling `PATCH` for additional stores.

## 4. Upload the Companion Geospatial SQL `SKILL.md`

`scripts/generate_ge_scaffold.py --pattern 1` writes `geospatial-insights-bigquery/SKILL.md`. Upload it as a Skill in Gemini Enterprise so generated queries obey Geospatial Analytics schema and privacy rules:

* **Global SQL safety:** Run only `execute_sql_readonly` with fully qualified `` `{PROJECT_ID}.{DATASET}.{TABLE}` `` names and spatial/date predicates (`ST_DWITHIN`, `ST_INTERSECTS`). Never run DML/DDL or unpartitioned `SELECT *`.
* **Places Insights (`places_insights___{region}`):** Include `SELECT WITH AGGREGATION_THRESHOLD` on `places` and `places_historical`, and omit it when calling `PLACES_COUNT*` TVFs (`PLACES_COUNT_V2`, `PLACES_COUNT_CHANGE`, `PLACES_COUNT_PER_GEO`, `PLACES_COUNT_PER_H3`, `PLACES_COUNT_PER_TYPE_V2`).
* **Roads Management Insights (`rmi_*`):** Always filter `recent_roads_data` and `historical_travel_time` on `record_time`. Compute delay via `duration_in_seconds - static_duration_in_seconds`.
* **Street View Insights (`imagery_insights*`):** Query `*_latest` views (`cropped_observations_latest`, `full_frame_observations_latest`, `pano_observations_latest`), group 7-lens panoramas via `COALESCE(pano_id, REGEXP_EXTRACT(observation_id, r'^o1:(.+)_[0-9]+:'), observation_id)`, join any enabled **Street View Insights LiDAR add-on** metadata via `capture_id` / `observation_id`, and never output raw `gs://` URIs.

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
   GROUP BY selected_route_id
   ORDER BY avg_delay_sec DESC
   LIMIT 10;
   ```
3. **Street View Insights (panorama-deduplicated assets, zero `gs://` URIs):**
   * Prompt: *"Summarize utility pole and traffic sign counts per capture panorama without returning any raw storage URIs."*
   ```sql
   SELECT
     asset_type,
     COUNT(DISTINCT COALESCE(pano_id, REGEXP_EXTRACT(observation_id, r'^o1:(.+)_[0-9]+:'), observation_id)) AS pano_count
   FROM `{PROJECT_ID}.imagery_insights___us.cropped_observations_latest`
   GROUP BY asset_type
   ORDER BY pano_count DESC;
   ```

## 6. End-User Activation

1. Open **Gemini Enterprise Chat** (click **New chat** if currently inside a Custom Agent).
2. Click **Manage your data** in the prompt box, authorize BigQuery OAuth once, and toggle the connector **ON**.
