# Gemini Enterprise Integrations for Geospatial Analytics

Connect **Google Maps Platform Geospatial Analytics** datasets (**Places Insights**, **Roads Management Insights**, **Street View Insights**, **Weather Insights\***, **WeatherNext\***, and **Earth AI\***) to **Gemini Enterprise** across four progressive integration patterns.

| Pattern | Best Datasets | Gemini Enterprise Host | Visual Experience | Stage | Guide |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1. BigQuery Connector + Skill** | Places Insights, Roads Management Insights, Street View Insights metadata, Weather Insights*, Earth AI* | Gemini Enterprise Chat | Tables & citations | **Preview** (`v1alpha`) | [Pattern 1 Guide](plugins/geospatial-insights/skills/connect-insights-to-gemini-enterprise/references/tier1_bigquery_connector_and_skill.md) |
| **2. Agent Engine (ADK)** | All BigQuery + Cloud Storage Street View imagery | Custom Agent Chat | Inline PNG/JPEG, chips & structured exports | ADK **GA** · Reg. **Preview** (`v1alpha`) | [Pattern 2 Guide](plugins/geospatial-insights/skills/connect-insights-to-gemini-enterprise/references/tier2_adk_agent_engine.md) |
| **3. Split-Screen Canvas (A2A + A2UI v0.9)** | All BigQuery, imagery & Google Maps APIs | Custom Agent Chat | Split-screen `GoogleMap`*, `VegaChart` & photos | Maps A2UI widgets: **Experimental** | [Pattern 3 Guide](plugins/geospatial-insights/skills/connect-insights-to-gemini-enterprise/references/tier3_a2a_a2ui_canvas.md) |
| **4. Embedded MCP App (SEP-1865)** | All datasets + Street View Insights LiDAR add-on* / WebGL | Gemini Enterprise Chat (`custom_mcp`) | Sandboxed PiP, inline or Gallery HTML app | **Preview / Experimental** (`v1alpha`) | [Pattern 4 Guide](plugins/geospatial-insights/skills/connect-insights-to-gemini-enterprise/references/tier4_native_mcp_app.md) |

*\*Places Insights, Roads Management Insights, and Street View Insights (Cropped & Full-Frame) are **GA**; 360° Pano is **Preview**; Street View LiDAR add-on (where enabled), Weather Insights, WeatherNext, Earth AI, and Maps Agentic UI widgets are **Preview / Experimental** (no SLA). Discovery Engine `v1alpha` connector and agent APIs require project allowlisting.*

---

## Install the Plugin or Skill

First clone this repository (if installing from local disk):

```bash
git clone https://github.com/googlemaps-samples/insights-samples.git
cd insights-samples
```

* **Antigravity**:
  ```bash
  agy plugin install ./gemini_enterprise/plugins/geospatial-insights
  ```
* **Claude Code**:
  ```bash
  claude --plugin-dir ./gemini_enterprise/plugins/geospatial-insights
  ```
* **Workspace Auto-Discovery / OpenAI Codex CLI**:
  Your cloned repository exposes `./gemini_enterprise/.agents/skills/connect-insights-to-gemini-enterprise/` automatically, or copy `./gemini_enterprise/plugins/geospatial-insights` into your Codex plugins directory.

---

## Cloud Prerequisites, IAM & Maps Terms

1. **Identify your target project & Discovery Engine region:**
   ```bash
   PROJECT_NUMBER="$(gcloud projects describe "{PROJECT_ID}" --format="value(projectNumber)")"
   # Set BASE_URL & LOCATION to match your Gemini Enterprise app:
   # Global (default): https://discoveryengine.googleapis.com   | locations/global
   # US multi-region:  https://us-discoveryengine.googleapis.com | locations/us
   # EU multi-region:  https://eu-discoveryengine.googleapis.com | locations/eu
   ```
2. **Enable required APIs:**
   ```bash
   # Pattern 1 (Connector + Skill):
   gcloud services enable discoveryengine.googleapis.com bigquery.googleapis.com --project="{PROJECT_ID}"

   # Pattern 2 (+ Agent Engine / Gemini):
   gcloud services enable aiplatform.googleapis.com --project="{PROJECT_ID}"

   # Patterns 3 & 4 (+ Private Cloud Run):
   gcloud services enable run.googleapis.com --project="{PROJECT_ID}"
   ```
3. **Grant BigQuery & Cloud Run IAM:**
   - For **Pattern 1**, subscribe to your Insights Analytics Hub listings (for example `places_insights___us`, `imagery_insights___us`, or sample datasets) and grant end users `roles/bigquery.jobUser` (billing project) and `roles/bigquery.dataViewer` (dataset project) for OAuth queries.
   - For **Patterns 3 & 4**, deploy Cloud Run with `--no-allow-unauthenticated` and grant `roles/run.invoker` exclusively to the Discovery Engine service agent (`gcloud beta services identity create --service=discoveryengine.googleapis.com --project="{PROJECT_ID}"` first if missing):
   ```bash
   gcloud run services add-iam-policy-binding "{SERVICE_NAME}" \
     --region="us-central1" --project="{PROJECT_ID}" \
     --member="serviceAccount:service-${PROJECT_NUMBER}@gcp-sa-discoveryengine.iam.gserviceaccount.com" \
     --role="roles/run.invoker"
   ```
4. **Maps Terms & Zero-URI Compliance:** Never expose raw `gs://` Cloud Storage URIs or persist Place Photos / Street View imagery URLs in browser storage (`localStorage`, `sessionStorage`, `indexedDB`) or model text. Use official Google Maps basemaps and render required `© Google` attributions.

> **Preview `v1alpha` Allowlist Note:** Calling `v1alpha:setUpDataConnector` (`bigquery_mcp` / `custom_mcp`) returns `403 PERMISSION_DENIED` or `FAILED_PRECONDITION` until `{PROJECT_ID}` is allowlisted for Gemini Enterprise Preview connectors. Contact your Google Cloud account team for allowlist activation before automating connector creation.

---

## Quickstart: Generate, Validate & Test

```bash
SKILL_DIR="gemini_enterprise/plugins/geospatial-insights/skills/connect-insights-to-gemini-enterprise"

# Generate Pattern 1 connector JSON + companion BigQuery SQL SKILL.md + setup commands:
python3 "${SKILL_DIR}/scripts/generate_ge_scaffold.py" \
  --pattern 1 --project "{PROJECT_ID}" --project-number "{PROJECT_NUMBER}" \
  --engine-id "{ENGINE_ID}" --out-dir /tmp/ge_pattern1

# Validate generated artifacts across Patterns 1-4:
python3 "${SKILL_DIR}/scripts/validate_ge_integration.py" --check-connector /tmp/ge_pattern1/bigquery_connector.json
python3 "${SKILL_DIR}/scripts/validate_ge_integration.py" --check-sql-skill /tmp/ge_pattern1/geospatial-insights-bigquery/SKILL.md

# Run the unit, schema, mirror-parity & public hygiene test suite:
python3 -B -m unittest discover -s "${SKILL_DIR}/tests" -v
```
