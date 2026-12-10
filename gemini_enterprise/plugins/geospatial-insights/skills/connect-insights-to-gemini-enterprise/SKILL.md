---
name: connect-insights-to-gemini-enterprise
description: >-
  Connects Google Maps Platform Geospatial Analytics datasets (Places Insights,
  Roads Management Insights, Street View Insights, Weather Insights, WeatherNext,
  Earth AI) to Gemini Enterprise via two setup paths (Cloud Console BigQuery
  Connector + GE Skill, or a 1-command Cloud Run A2A + A2UI v0.9 starter), plus
  full scaffolds for Agent Engine (ADK) and Embedded MCP Apps (SEP-1865). Use
  when designing, scaffolding, or validating Gemini Enterprise Geospatial
  Analytics integrations in a coding assistant. Don't use for standalone web apps
  outside Gemini Enterprise.
---

# Connect Geospatial Analytics to Gemini Enterprise

This skill runs inside **a coding assistant** (Antigravity, Claude Code, Codex) to help engineers scaffold, customize, and validate GCP resources. Importing this skill directly into Gemini Enterprise will not connect BigQuery or deploy agents.

## 0. Start with the Ready-to-Use Kit (Fastest Path)

Before generating custom multi-service scaffolds, check if the ready-to-use files satisfy the customer use case:

- **Tier 1 · Cloud Console Setup (`../../ge-skill/geospatial-insights-bigquery/SKILL.md`):** Upload this `SKILL.md` directly inside **Gemini Enterprise -> Skills -> Upload** alongside the **BigQuery (Federated Query)** connector in Cloud Console (no custom backend service to deploy; ideal for tables & SQL).
- **Tier 2 · 1 Deploy (`../../starter-agent/`):** Run `./deploy.sh --project {PROJECT_ID}` once to deploy a private Cloud Run A2A + **A2UI v0.9** agent (`GoogleMap` + `VegaChart` Canvas + Zero-URI Street View previews, zero OAuth server) and register its agent card URL in Cloud Console.

See [`gemini_enterprise/README.md`](https://github.com/googlemaps-samples/insights-samples/tree/main/gemini_enterprise) for install commands (`agy`, `claude`, workspace `.agents/skills/`) and IAM prerequisites.

## 1. Choose the Right Integration Pattern (Custom Scaffolds)

| Pattern | Best Datasets | Where Users Access It | Visual Experience | Stage | Guide |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1. BigQuery Connector + Skill** | Places Insights, Roads Management Insights, Street View Insights metadata, Weather Insights*, Earth AI* | Main GE app (`Manage your data`) | Tables & citations | **Preview** (`v1alpha`; allowlist required) | [Pattern 1](references/tier1_bigquery_connector_and_skill.md) |
| **2. Agent Engine (ADK)** | All BigQuery + Cloud Storage imagery | Dedicated Agent page (sidebar / direct link) | Inline PNG/JPEG, chips & structured exports | ADK **GA** · GE registration **Preview** (`v1alpha`) | [Pattern 2](references/tier2_adk_agent_engine.md) |
| **3. Split-Screen Canvas (A2A + A2UI v0.9)** | All BigQuery, imagery & Maps APIs | Dedicated Agent page (sidebar / direct link) | Split-screen `GoogleMap`*, `VegaChart` & photos | Maps A2UI widgets: **Experimental** | [Pattern 3](references/tier3_a2a_a2ui_canvas.md) |
| **4. Embedded MCP App (SEP-1865)** | All datasets + Street View Insights LiDAR add-on* / WebGL | Main GE app (`custom_mcp`) | Sandboxed PiP, inline or Gallery HTML app | **Preview / Experimental** (`v1alpha` API) | [Pattern 4](references/tier4_native_mcp_app.md) |

*\*Stage note:* Places Insights, Roads Management Insights, and Street View Insights (Cropped & Full-Frame) are **GA**; 360° Pano is **Preview**; the Street View Insights LiDAR add-on (where enabled), Weather Insights, WeatherNext, Earth AI, and the Maps Agentic UI Toolkit (`GoogleMap` / `PlaceDetailsCompact` in A2UI) are **Preview / Experimental** (no SLA). Discovery Engine `v1alpha` connector and agent registration endpoints use Preview APIs (project allowlist required).

**Where each pattern runs:** Data Connectors (`bigquery_mcp`, `custom_mcp`) and Embedded MCP Apps run on the main Gemini Enterprise home screen via **Manage your data**. Dedicated Agents (`adkAgentDefinition`, `a2aAgentDefinition`) open on their own agent page and query BigQuery or Cloud Storage from their backend instead of using Data Store connectors.

## 2. Shared Prerequisites

1. **Enable APIs & IAM:** Enable `discoveryengine.googleapis.com` and `bigquery.googleapis.com` (plus `aiplatform.googleapis.com` for Pattern 2 and `run.googleapis.com` for Patterns 3–4). Grant end users `roles/bigquery.jobUser` and `roles/bigquery.dataViewer` for OAuth SQL execution.
2. **Private Cloud Run (Patterns 3–4):** Deploy with `--no-allow-unauthenticated` and grant `roles/run.invoker` only to `service-{PROJECT_NUMBER}@gcp-sa-discoveryengine.iam.gserviceaccount.com`.
3. **Zero-URI Compliance (Maps ToS):** Never expose raw `gs://` storage URIs or persist Place Photos / Street View imagery URLs in browser storage (`localStorage`, `sessionStorage`, `indexedDB`) or model text. Render required `© Google` / Maps attributions.
4. **Official Basemaps Only:** Use official Google Maps components (`GoogleMap`, `PlaceDetailsCompact`, Maps JS API, Street View Static API) rather than third-party map tiles.
5. **Gemini Config:** Target `gemini-4-hydrogen` (or `gemini-4-argon`) at `location="global"` with `ThinkingConfig(thinking_level="LOW" | "MEDIUM" | "HIGH")` rather than `thinking_budget` (or fall back to `gemini-3.5-flash` if Gemini 4 is not yet enabled on the target project).

## 3. Scaffold & Validate

Run commands from the skill directory (or set `SKILL_DIR` from repository root). `--pattern 1` generates `bigquery_connector.json`, `geospatial-insights-bigquery/SKILL.md`, and `README_PATTERN1.txt`:

```bash
SKILL_DIR="gemini_enterprise/plugins/geospatial-insights/skills/connect-insights-to-gemini-enterprise"

python3 "${SKILL_DIR}/scripts/generate_ge_scaffold.py" \
  --pattern 1 --project "{PROJECT_ID}" --project-number "{PROJECT_NUMBER}" \
  --engine-id "{ENGINE_ID}" --collection-id "{COLLECTION_ID}" --out-dir /tmp/ge_pattern1

python3 "${SKILL_DIR}/scripts/validate_ge_integration.py" --check-connector /tmp/ge_pattern1/bigquery_connector.json
python3 "${SKILL_DIR}/scripts/validate_ge_integration.py" --check-sql-skill /tmp/ge_pattern1/geospatial-insights-bigquery/SKILL.md
```

Also validate Pattern 2 registrations (`--check-adk-registration`), Pattern 3 A2A cards & A2UI payloads (`--check-agent-card`, `--check-a2ui`), and Pattern 4 MCP App manifests (`--check-mcp-manifest`) before deploying.

## 4. Workflow Checklist

1. **Check the 2-Tier Minimal Kit** (`ge-skill/` or `starter-agent/`) before building a custom scaffold.
2. **Pick a pattern** from Section 1 if customizing and confirm dataset/widget launch stages for the customer environment.
3. **Read the pattern guide** in `references/` and generate starter configs via `scripts/generate_ge_scaffold.py` (`--pattern 1..4`).
4. **Run `scripts/validate_ge_integration.py`** to catch write actions, invalid A2A/ADK cards, `256 KiB` A2UI breaks, `GoogleMap` route pitfalls, and missing WebGL CSP `blob:` entries.
5. **Verify live:** For Patterns 1 and 4, open the main Gemini Enterprise web app (`https://business.gemini.google/home/cid/{CID}` or `vertexaisearch.cloud.google.com/home/cid/{CID}`), click **Manage your data** in the prompt box, authorize OAuth if prompted, and toggle the connector **ON**. For Patterns 2 and 3, copy `{AGENT_ID}` from the `POST .../agents` response `.name` and `{CID}` from Cloud Console or your Web App URL, then open `https://business.gemini.google/home/cid/{CID}/r/agent/{AGENT_ID}/session/-` (which deep-links directly to the dedicated agent page).
