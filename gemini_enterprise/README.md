# Gemini Enterprise Integrations for Geospatial Analytics

Connect **Google Maps Platform Geospatial Analytics** datasets (**Places Insights**, **Roads Management Insights**, **Street View Insights**, **Weather Insights\***, **WeatherNext\***, and **Earth AI\***) to **Gemini Enterprise** using the lightest path for your use case.

## Two Ways to Connect

| Setup Option | What You Get | Minimum Steps | Folder |
| :--- | :--- | :--- | :--- |
| **Tier 1 · Cloud Console Setup** *(Tables & SQL)* | Places, Roads, SVI metadata, Weather\*, Earth AI\* in the main Gemini Enterprise web app | Connect **BigQuery (Federated Query)** in Cloud Console + upload `SKILL.md` under **Skills** (no custom backend service to deploy) | [`ge-skill/`](ge-skill/) |
| **Tier 2 · 1 Cloud Run Service** *(Imagery & Interactive Maps)* | BigQuery SQL + Zero-URI Street View previews + split-screen `GoogleMap` & `VegaChart` Canvas (no separate OAuth server) | Run `./deploy.sh` (`gcloud run deploy --source .`) and register A2A card in Cloud Console | [`starter-agent/`](starter-agent/) |
| **Optional Customize** *(Coding Assistant)* | Custom multi-agent Agent Engine (`adkAgentDefinition`) or Embedded MCP App (`SEP-1865`) scaffolds & validators | Load `connect-insights-to-gemini-enterprise` in Antigravity, Claude Code, or Codex (does not run inside GE) | [`plugins/geospatial-insights/`](plugins/geospatial-insights/) |

*\*Places Insights, Roads Management Insights, and Street View Insights (Cropped & Full-Frame) are **GA**; 360° Pano is **Preview**; Street View LiDAR add-on (where enabled), Weather Insights, WeatherNext, Earth AI, and Maps Agentic UI widgets are **Preview / Experimental** (no SLA). Discovery Engine `v1alpha` APIs and Preview connectors require project allowlisting.*

---

## Tier 1 vs. Tier 2 at a Glance

- **Tier 1 (`ge-skill/`, Cloud Console Setup):** In-app Gemini Enterprise `SKILL.md` grounding BigQuery's `execute_sql_readonly` tool with `PLACES_COUNT_*` TVFs, `SELECT WITH AGGREGATION_THRESHOLD`, `record_time` pruning, `*_latest` Street View views, and Zero-URI rules. Note: Built-in Gemini Enterprise HTML previews sandbox external requests (`connect-src 'none'`), so Tier 1 stays tables-and-citations only.
- **Tier 2 (`starter-agent/`, 1 Cloud Run service):** Single A2A + GA **A2UI v0.9** service using Cloud Run IAM (only `service-{PROJECT_NUMBER}@gcp-sa-discoveryengine.iam.gserviceaccount.com` receives `roles/run.invoker`) with no OAuth server setup, adding Zero-URI Street View previews and a split-screen interactive `GoogleMap` + `VegaChart` Canvas.
- **Need Agent Engine (`GEAP`) or Embedded MCP Apps (`SEP-1865`)?** Use the optional coding-assistant skill guides:
  - [Pattern 1: BigQuery Connector + Skill](plugins/geospatial-insights/skills/connect-insights-to-gemini-enterprise/references/tier1_bigquery_connector_and_skill.md)
  - [Pattern 2: Agent Engine (ADK)](plugins/geospatial-insights/skills/connect-insights-to-gemini-enterprise/references/tier2_adk_agent_engine.md)
  - [Pattern 3: Split-Screen Canvas (A2A + A2UI v0.9)](plugins/geospatial-insights/skills/connect-insights-to-gemini-enterprise/references/tier3_a2a_a2ui_canvas.md)
  - [Pattern 4: Embedded MCP App (SEP-1865)](plugins/geospatial-insights/skills/connect-insights-to-gemini-enterprise/references/tier4_native_mcp_app.md)

---

## Optional: Install the Coding-Assistant Plugin or Skill

> **Note:** This developer plugin runs inside **Antigravity**, **Claude Code**, or **Codex** to scaffold and validate GCP integrations. Uploading this folder into Gemini Enterprise itself will not connect BigQuery or deploy agents. For in-app GE SQL grounding, upload [`ge-skill/geospatial-insights-bigquery/SKILL.md`](ge-skill/geospatial-insights-bigquery/SKILL.md) instead.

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
  Your cloned repository exposes `./gemini_enterprise/.agents/skills/connect-insights-to-gemini-enterprise/` automatically.

---

## Cloud Prerequisites, IAM & Maps Terms

1. **Enable APIs:** Enable `discoveryengine.googleapis.com` and `bigquery.googleapis.com` (plus `run.googleapis.com` and `aiplatform.googleapis.com` for Tier 2).
2. **Subscribe & Grant BigQuery IAM:** Subscribe to Analytics Hub listings (`places_insights___us`, `imagery_insights___us`, or sample datasets) and grant `roles/bigquery.jobUser` + `roles/bigquery.dataViewer`.
3. **Private Cloud Run IAM:** Always deploy with `--no-allow-unauthenticated` and grant `roles/run.invoker` exclusively to `service-${PROJECT_NUMBER}@gcp-sa-discoveryengine.iam.gserviceaccount.com`.
4. **Maps Terms & Zero-URI Compliance:** Never expose raw `gs://` Cloud Storage URIs or persist imagery URLs in browser storage (`localStorage`, `sessionStorage`, `indexedDB`) or model text. Use official Google Maps basemaps and render required `© Google` attributions.

---

## Run Tests & Scaffold Validators

```bash
SKILL_DIR="gemini_enterprise/plugins/geospatial-insights/skills/connect-insights-to-gemini-enterprise"

# Run starter-agent unit tests:
python3 -B -m unittest discover -s gemini_enterprise/starter-agent/tests -v

# Run skill, hygiene, parity & validator unit tests:
python3 -B -m unittest discover -s "${SKILL_DIR}/tests" -v
```
