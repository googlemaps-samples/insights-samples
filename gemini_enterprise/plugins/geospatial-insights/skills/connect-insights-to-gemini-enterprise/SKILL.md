---
name: connect-insights-to-gemini-enterprise
description: >-
  Connects Google Maps Platform Geospatial Analytics datasets (Places Insights,
  Roads Management Insights, Street View Insights, Weather Insights, WeatherNext,
  Earth AI) to Gemini Enterprise across four patterns: (1) BigQuery Connector +
  SQL Skill, (2) Agent Engine (ADK), (3) Split-Screen A2UI v0.9 Canvas with
  GoogleMap and PlaceDetailsCompact, and (4) Streamable HTTP Embedded MCP Apps
  (SEP-1865). Use when designing, scaffolding, or validating Gemini Enterprise
  Geospatial Analytics integrations. Don't use for standalone web apps outside
  Gemini Enterprise.
---

# Connect Geospatial Analytics to Gemini Enterprise

Pick the lightest pattern that satisfies the data access, launch-stage, and visual UX your customer needs. See [`gemini_enterprise/README.md`](https://github.com/googlemaps-samples/insights-samples/tree/main/gemini_enterprise) for multi-tool install commands (`agy`, `claude`, `codex`, workspace `.agents/skills/`) and `gcloud` setup.

## 1. Choose the Right Integration Pattern

| Pattern | Best Datasets | GE Host | Visual Experience | Stage | Guide |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1. BigQuery Connector + Skill** | Places Insights, Roads Management Insights, Street View Insights metadata, Weather Insights*, Earth AI* | Gemini Enterprise Chat | Tables & citations | **Preview** (`v1alpha`; allowlist required) | [Pattern 1](references/tier1_bigquery_connector_and_skill.md) |
| **2. Agent Engine (ADK)** | All BigQuery + Cloud Storage imagery | Custom Agent Chat | Inline PNG/JPEG, chips & CSVs | ADK **GA** · GE registration **Preview** (`v1alpha`) | [Pattern 2](references/tier2_adk_agent_engine.md) |
| **3. Split-Screen Canvas (A2A + A2UI v0.9)** | All BigQuery, imagery & Maps APIs | Custom Agent Chat | Split-screen `GoogleMap`*, `VegaChart` & photos | Maps A2UI widgets: **Experimental** | [Pattern 3](references/tier3_a2a_a2ui_canvas.md) |
| **4. Embedded MCP App (SEP-1865)** | All datasets + Street View Insights LiDAR add-on* / WebGL | Gemini Enterprise Chat (`custom_mcp`) | Sandboxed PiP, inline or Gallery HTML app | **Preview / Experimental** (`v1alpha` API) | [Pattern 4](references/tier4_native_mcp_app.md) |

*\*Stage note:* Places Insights, Roads Management Insights, and Street View Insights (Cropped & Full-Frame) are **GA**; 360° Pano is **Preview**; the Street View Insights LiDAR add-on (where enabled), Weather Insights, WeatherNext, Earth AI, and the Maps Agentic UI Toolkit (`GoogleMap` / `PlaceDetailsCompact` in A2UI) are **Preview / Experimental** (no SLA). Discovery Engine `v1alpha` connector and agent registration endpoints use Preview APIs (project allowlist required).

**Host boundary:** Connectors (`bigquery_mcp`, `custom_mcp`) and Embedded MCP Apps run inside **Gemini Enterprise Chat**. Dedicated Custom Agents (`adkAgentDefinition`, `a2aAgentDefinition`) use backend tool loops and A2UI instead of Data Store connectors.

## 2. Shared Prerequisites

1. **Enable APIs & User IAM:** Enable `discoveryengine.googleapis.com` and `bigquery.googleapis.com` (plus `aiplatform.googleapis.com` for Pattern 2 and `run.googleapis.com` for Patterns 3–4). Grant end users `roles/bigquery.jobUser` and `roles/bigquery.dataViewer` for OAuth SQL execution.
2. **Private Cloud Run (Patterns 3–4):** Deploy with `--no-allow-unauthenticated` and grant `roles/run.invoker` only to `service-{PROJECT_NUMBER}@gcp-sa-discoveryengine.iam.gserviceaccount.com`.
3. **Zero-URI Compliance (Maps ToS):** Never expose raw `gs://` storage URIs or persist Place Photos / Street View imagery URLs in browser storage (`localStorage`, `sessionStorage`, `indexedDB`) or model text. Render required `© Google` / Maps attributions.
4. **Official Basemaps Only:** Use official Google Maps components (`GoogleMap`, `PlaceDetailsCompact`, Maps JS API, Street View Static API) rather than third-party map tiles.
5. **Gemini Config:** Target `gemini-4-hydrogen` (or `gemini-4-argon`) at `location="global"` with `ThinkingConfig(thinking_level="LOW" | "MEDIUM" | "HIGH")` rather than `thinking_budget` (or fall back to `gemini-3.5-flash` if Gemini 4 is not yet enabled on the target project).

## 3. Scaffold & Validate

Running `--pattern 1` generates both `bigquery_connector.json` and the companion `geospatial-insights-bigquery/SKILL.md` SQL grounding file:

```bash
python3 scripts/generate_ge_scaffold.py \
  --pattern 1 --project "{PROJECT_ID}" --project-number "{PROJECT_NUMBER}" \
  --engine-id "{ENGINE_ID}" --out-dir /tmp/ge_pattern1

python3 scripts/validate_ge_integration.py --check-connector /tmp/ge_pattern1/bigquery_connector.json
python3 scripts/validate_ge_integration.py --check-sql-skill /tmp/ge_pattern1/geospatial-insights-bigquery/SKILL.md
```

Also validate A2UI payloads (`--check-a2ui`) and MCP App manifests (`--check-mcp-manifest`) before deploying.

## 4. Workflow Checklist

1. **Pick a pattern** from Section 1 and confirm dataset/widget launch stages for the customer environment.
2. **Read the pattern guide** in `references/` and generate starter configs via `scripts/generate_ge_scaffold.py` (`--pattern 1..4`).
3. **Run `scripts/validate_ge_integration.py`** to catch write actions, `256 KiB` A2UI breaks, `GoogleMap` route pitfalls, and missing WebGL CSP `blob:` entries.
4. **Verify live:** For Patterns 1 and 4, open Gemini Enterprise Chat, click **Manage your data** in the prompt box, authorize OAuth if prompted, and toggle the connector **ON**. For Patterns 2 and 3, copy `{CID}` and `{AGENT_ID}` from Cloud Console or the Gemini Enterprise Web App URL and open `https://business.gemini.google/home/cid/{CID}/r/agent/{AGENT_ID}/session/-`.
