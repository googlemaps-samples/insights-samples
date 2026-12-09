# Gemini Enterprise Integrations for Geospatial Analytics

Connect **Google Maps Platform Geospatial Analytics** datasets (**Places Insights**, **Roads Management Insights**, **Street View Insights**, **Weather Insights\***, **WeatherNext\***, and **Earth AI\***) to **Gemini Enterprise** across four progressive integration patterns.

| Pattern | Best Datasets | Gemini Enterprise Host | Visual Experience | Stage | Guide |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1. BigQuery Connector + Skill** | Places, Roads, Street View metadata, Weather* | Gemini Enterprise Chat | Tables & citations | **Preview** (`v1alpha`) | [Pattern 1 Guide](plugins/geospatial-insights/skills/connect-insights-to-gemini-enterprise/references/tier1_bigquery_connector_and_skill.md) |
| **2. Agent Engine (ADK)** | All BigQuery + Cloud Storage imagery | Custom Agent Chat | Inline PNG/JPEG, chips & CSVs | ADK **GA** · Reg. **Preview** (`v1alpha`) | [Pattern 2 Guide](plugins/geospatial-insights/skills/connect-insights-to-gemini-enterprise/references/tier2_adk_agent_engine.md) |
| **3. Split-Screen Canvas (A2A + A2UI)** | All BigQuery, imagery & Maps APIs | Custom Agent Chat | Split-screen `GoogleMap`*, `VegaChart` & photos | Maps A2UI widgets: **Experimental** | [Pattern 3 Guide](plugins/geospatial-insights/skills/connect-insights-to-gemini-enterprise/references/tier3_a2a_a2ui_canvas.md) |
| **4. Embedded MCP App (SEP-1865)** | All datasets + LiDAR add-on* / WebGL | Gemini Enterprise Chat (`custom_mcp`) | Sandboxed PiP, inline or Gallery HTML app | **Preview / Experimental** (`v1alpha`) | [Pattern 4 Guide](plugins/geospatial-insights/skills/connect-insights-to-gemini-enterprise/references/tier4_native_mcp_app.md) |

*\*Places Insights, Roads Management Insights, and Street View Insights (Cropped & Full-Frame) are **GA**; 360° Pano is **Preview**; Street View LiDAR add-on (where enabled), Weather Insights, WeatherNext, Earth AI, and Maps Agentic UI widgets are **Preview / Experimental** (no SLA). Discovery Engine `v1alpha` connector and agent APIs require project allowlisting.*

---

## Install the Plugin or Skill

* **Antigravity**:
  ```bash
  agy plugin install ./gemini_enterprise/plugins/geospatial-insights
  ```
* **Claude Code**:
  ```bash
  claude --plugin-dir ./gemini_enterprise/plugins/geospatial-insights
  ```
* **Workspace Auto-Discovery / OpenAI Codex CLI:**
  Clone this repo or copy `./gemini_enterprise/.agents/skills/connect-insights-to-gemini-enterprise/` into your workspace `.agents/skills/` folder (or copy `./gemini_enterprise/plugins/geospatial-insights` into your Codex plugins directory).

---

## Cloud Prerequisites

Enable required Google Cloud APIs for your target pattern:

```bash
# Pattern 1 (Connector + Skill):
gcloud services enable discoveryengine.googleapis.com bigquery.googleapis.com --project="{PROJECT_ID}"

# Pattern 2 (+ Agent Engine / Gemini):
gcloud services enable aiplatform.googleapis.com --project="{PROJECT_ID}"

# Patterns 3 & 4 (+ Private Cloud Run):
gcloud services enable run.googleapis.com --project="{PROJECT_ID}"
```

Grant BigQuery read access to end users (`roles/bigquery.jobUser` and `roles/bigquery.dataViewer` for OAuth queries), and grant `roles/run.invoker` on private Cloud Run services (`--no-allow-unauthenticated`) solely to the Discovery Engine service agent:

```bash
gcloud projects add-iam-policy-binding "{PROJECT_ID}" \
  --member="serviceAccount:service-{PROJECT_NUMBER}@gcp-sa-discoveryengine.iam.gserviceaccount.com" \
  --role="roles/run.invoker"
```

> **Preview `v1alpha` Allowlist Note:** Calling `v1alpha:setUpDataConnector` (`bigquery_mcp` / `custom_mcp`) may return `403 PERMISSION_DENIED` or `FAILED_PRECONDITION` until your Google Cloud project is allowlisted for Gemini Enterprise Preview connectors. Contact your Google Cloud account team for allowlist activation before automating connector creation.

---

## Quickstart: Generate, Validate & Test

```bash
SKILL_DIR="gemini_enterprise/plugins/geospatial-insights/skills/connect-insights-to-gemini-enterprise"

# Generate Pattern 1 connector JSON + companion BigQuery SQL SKILL.md:
python3 "${SKILL_DIR}/scripts/generate_ge_scaffold.py" \
  --pattern 1 --project "{PROJECT_ID}" --project-number "{PROJECT_NUMBER}" \
  --engine-id "{ENGINE_ID}" --out-dir /tmp/ge_pattern1

# Validate payloads:
python3 "${SKILL_DIR}/scripts/validate_ge_integration.py" --check-connector /tmp/ge_pattern1/bigquery_connector.json
python3 "${SKILL_DIR}/scripts/validate_ge_integration.py" --check-sql-skill /tmp/ge_pattern1/geospatial-insights-bigquery/SKILL.md

# Run the unit & hygiene test suite:
python3 -B -m unittest discover -s "${SKILL_DIR}/tests" -v
```
