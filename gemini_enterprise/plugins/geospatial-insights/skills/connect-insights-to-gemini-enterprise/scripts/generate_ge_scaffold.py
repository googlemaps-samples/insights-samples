#!/usr/bin/env python3
"""Generate starter configs, skills, and READMEs for Gemini Enterprise Patterns 1-4."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Dict

A2UI_V09_CATALOG = (
    "https://www.gstatic.com/vertexaisearch/a2ui/v0_9/"
    "gemini_enterprise_composite_catalog.json"
)


def build_tier1_files(
    project: str,
    collection_id: str = "my_geospatial_bq_connector",
    project_number: str = "123456789012",
    engine_id: str = "my-ge-engine",
    region_location: str = "global",
) -> Dict[str, str]:
    """Generate Pattern 1 read-only BigQuery connector (v2), companion SQL skill, and README."""
    connector = {
        "collectionId": collection_id,
        "collectionDisplayName": "Google Maps Geospatial Insights (BigQuery)",
        "dataConnector": {
            "dataSource": "bigquery_mcp",
            "dataSourceVersion": 2,
            "refreshInterval": "86400s",
            "autoRunDisabled": True,
            "entities": [{"entityName": "table"}],
            "connectorModes": ["FEDERATED", "ACTIONS"],
            "params": {
                "auth_type": "AUTHORIZATION_TYPE_UNDEFINED",
                "unused_auth_param": "unused",
            },
            "actionConfig": {
                "isActionConfigured": True,
                "createBapConnection": True,
                "actionParams": {
                    "auth_type": "OAUTH",
                    "billing_project_id": project,
                },
            },
            "bapConfig": {
                "supportedConnectorModes": ["ACTIONS"],
                "enabledActions": [
                    "execute_sql_readonly",
                    "get_dataset_info",
                    "get_job",
                    "get_query_results",
                    "get_table_info",
                    "list_dataset_ids",
                    "list_table_ids",
                ],
            },
        },
    }

    sql_skill = f"""---
name: geospatial-insights-bigquery
description: >-
  Generate safe, cost-pruned read-only GoogleSQL queries for Google Maps Platform
  Geospatial Analytics datasets in BigQuery (Places Insights, Roads Management
  Insights, Street View Insights, Weather Insights, Earth AI).
---

# Geospatial Analytics BigQuery Rules

When querying Geospatial Analytics tables in project `{project}`:

1. **Read-Only Queries Only:** Always run read-only SQL via `execute_sql_readonly` (alongside read-only metadata actions `list_dataset_ids`, `get_dataset_info`, `list_table_ids`, `get_table_info`, `get_query_results`, `get_job`). Never emit DDL (`CREATE`, `DROP`, `ALTER`) or DML (`INSERT`, `UPDATE`, `DELETE`, `MERGE`).
2. **Always Qualify Tables & Prune:** Always use `` `{project}.<dataset>.<table>` `` and filter with `ST_DWITHIN`, `ST_INTERSECTS`, or date/timestamp partitions. Never run unpartitioned `SELECT *`.
3. **Places Insights (`places_insights___us`, `places_insights___gb`, `places_insights___us___sample` / table `places_sample`):**
   - Use `SELECT WITH AGGREGATION_THRESHOLD` on `places` and `places_historical`.
   - Omit `SELECT WITH AGGREGATION_THRESHOLD` when calling `PLACES_COUNT*` TVFs (`PLACES_COUNT_V2`, `PLACES_COUNT_CHANGE`, `PLACES_COUNT_PER_GEO`, `PLACES_COUNT_PER_H3`, `PLACES_COUNT_PER_TYPE_V2`).
   - Spatial column on `places` is `point` (`GEOGRAPHY`).
4. **Roads Management Insights (`{project}.<RMI_DATASET>`):**
   - Discover the subscribed dataset via `list_dataset_ids`.
   - Filter `recent_roads_data` and `historical_travel_time` on `record_time` and `duration_in_seconds IS NOT NULL`.
   - Compute segment delay via `duration_in_seconds - static_duration_in_seconds`.
5. **Street View Insights (`imagery_insights___us`):**
   - Query `*_latest` views (`cropped_observations_latest`, `full_frame_observations_latest`, `pano_observations_latest`).
   - `pano_id` (nullable `STRING`) is present on `cropped_observations_latest`, `full_frame_observations_latest`, and `pano_observations_latest`; `COALESCE` with `REGEXP_EXTRACT(observation_id, r'^o1:(.+)_[0-9]+:')` or `observation_id` when NULL.
   - Spatial point is `ST_GEOGPOINT(location.longitude, location.latitude)` on `cropped_` / `full_frame_observations_latest`, and `ST_GEOGPOINT(capture_location.longitude, capture_location.latitude)` on `pano_observations_latest` (filter with `ST_DWITHIN`).
6. **Zero-URI Compliance (Maps ToS):**
   - Never select, construct, or output raw Cloud Storage (`gs://`) URIs or persistent signed imagery URLs.
"""

    base_url = (
        f"https://{region_location}-discoveryengine.googleapis.com"
        if region_location in ("us", "eu")
        else "https://discoveryengine.googleapis.com"
    )
    readme = f"""Pattern 1 — BigQuery Connector + Companion SQL Skill
=====================================================
Project:        {project} ({project_number})
Location:       {region_location} ({base_url})
Collection ID:  {collection_id}
Data Store ID:  {collection_id}_table
Engine ID:      {engine_id}

Run commands from this output directory (where bigquery_connector.json lives):

1) Create connector (Preview v1alpha; allowlist required):
TOKEN="$(gcloud auth application-default print-access-token)"
curl -sS -X POST \\
  -H "Authorization: Bearer ${{TOKEN}}" \\
  -H "Content-Type: application/json" \\
  -H "X-Goog-User-Project: {project}" \\
  "{base_url}/v1alpha/projects/{project}/locations/{region_location}:setUpDataConnector" \\
  -d @bigquery_connector.json

2) Poll connector status until state == "ACTIVE" and actionState == "ACTIVE":
curl -sS -H "Authorization: Bearer ${{TOKEN}}" \\
  -H "X-Goog-User-Project: {project}" \\
  "{base_url}/v1alpha/projects/{project}/locations/{region_location}/collections/{collection_id}/dataConnector"

3) Read existing engine dataStoreIds before merging (never overwrite):
curl -sS -H "Authorization: Bearer ${{TOKEN}}" \\
  -H "X-Goog-User-Project: {project}" \\
  "{base_url}/v1alpha/projects/{project}/locations/{region_location}/collections/default_collection/engines/{engine_id}"

4) Merge existing dataStoreIds + "{collection_id}_table" and PATCH:
curl -sS -X PATCH \\
  -H "Authorization: Bearer ${{TOKEN}}" \\
  -H "Content-Type: application/json" \\
  -H "X-Goog-User-Project: {project}" \\
  "{base_url}/v1alpha/projects/{project}/locations/{region_location}/collections/default_collection/engines/{engine_id}?updateMask=dataStoreIds" \\
  -d '{{"dataStoreIds": ["<EXISTING_STORE_ID_IF_ANY>", "{collection_id}_table"]}}'

5) Upload geospatial-insights-bigquery/SKILL.md in Gemini Enterprise web app -> navigation menu -> Skills -> Add -> Upload.
"""

    return {
        "bigquery_connector.json": json.dumps(connector, indent=2) + "\n",
        "geospatial-insights-bigquery/SKILL.md": sql_skill,
        "README_PATTERN1.txt": readme,
    }


def build_tier2_files(
    project: str,
    project_number: str,
    engine_id: str,
    region: str = "us-central1",
    ge_location: str = "global",
) -> Dict[str, str]:
    """Generate Pattern 2 ADK Agent Engine registration JSON and deployment README."""
    reg = {
        "displayName": "Geospatial Insights Multimodal Agent",
        "description": "Queries BigQuery Insights datasets and inspects Street View imagery via ADK.",
        "adkAgentDefinition": {
            "provisionedReasoningEngine": {
                "reasoningEngine": (
                    f"projects/{project_number}/locations/{region}/"
                    "reasoningEngines/{REASONING_ENGINE_ID}"
                )
            }
        },
        "sharingConfig": {"scope": "ALL_USERS"},
        "agentInvocationSpec": {
            "invocationMode": "AUTOMATIC",
            "description": "Delegate Geospatial Analytics queries and Street View visual audits here.",
        },
    }

    base_url = (
        f"https://{ge_location}-discoveryengine.googleapis.com"
        if ge_location in ("us", "eu")
        else "https://discoveryengine.googleapis.com"
    )
    readme = f"""Pattern 2 — Multimodal ADK Agent on Agent Engine
================================================
Project:     {project} ({project_number})
Vertex Reg:  {region}
GE Location: {ge_location} ({base_url})
Engine ID:   {engine_id}

1) Deploy your AdkApp subclass to Agent Engine using gemini-4-hydrogen (fallback: gemini-3.5-flash)
   with GOOGLE_CLOUD_LOCATION="global", then copy {{REASONING_ENGINE_ID}} into adk_agent_registration.json.

2) Register on Gemini Enterprise:
TOKEN="$(gcloud auth application-default print-access-token)"
curl -sS -X POST \\
  -H "Authorization: Bearer ${{TOKEN}}" \\
  -H "Content-Type: application/json" \\
  -H "X-Goog-User-Project: {project}" \\
  "{base_url}/v1alpha/projects/{project}/locations/{ge_location}/collections/default_collection/engines/{engine_id}/assistants/default_assistant/agents" \\
  -d @adk_agent_registration.json

3) Launch directly via /r/agent/{{AGENT_ID}}/session/- from the returned "name" field.
"""

    return {
        "adk_agent_registration.json": json.dumps(reg, indent=2) + "\n",
        "README_PATTERN2.txt": readme,
    }


def build_tier3_files(cloud_run_url: str) -> Dict[str, str]:
    """Generate Pattern 3 A2A agent card and valid A2UI v0.9 split-screen Canvas payload."""
    normalized = cloud_run_url.rstrip("/") + "/"
    agent_card = {
        "name": "Geospatial Insights Canvas Studio",
        "description": (
            "Interactive Places, Roads, and Street View Studio using Google Maps "
            "and A2UI v0.9 Canvas."
        ),
        "url": normalized,
        "version": "1.0.0",
        "protocolVersion": "0.3.0",
        "preferredTransport": "JSONRPC",
        "defaultInputModes": ["text/plain"],
        "defaultOutputModes": ["text/plain", "application/json+a2ui"],
        "capabilities": {
            "streaming": True,
            "extensions": [
                {
                    "uri": "https://a2ui.org/a2a-extension/a2ui/v0.9",
                    "description": "A2UI v0.9 split-screen geospatial Canvas",
                    "required": False,
                }
            ],
        },
        "skills": [
            {
                "id": "corridor-analysis",
                "name": "Corridor Geospatial Analysis",
                "description": (
                    "Analyzes Places, Roads, and Street View data and renders interactive "
                    "A2UI v0.9 Canvas visuals."
                ),
                "tags": ["geospatial", "google-maps"],
            }
        ],
        "supportsAuthenticatedExtendedCard": False,
    }

    surface_parts = {
        "parts": [
            {
                "kind": "data",
                "metadata": {"mimeType": "application/json+a2ui"},
                "data": {
                    "version": "v0.9",
                    "createSurface": {
                        "surfaceId": "geospatial_studio",
                        "catalogId": A2UI_V09_CATALOG,
                    },
                },
            },
            {
                "kind": "data",
                "metadata": {"mimeType": "application/json+a2ui"},
                "data": {
                    "version": "v0.9",
                    "updateComponents": {
                        "surfaceId": "geospatial_studio",
                        "components": [
                            {
                                "id": "root",
                                "component": "Canvas",
                                "autoOpen": True,
                                "cardTitle": "Corridor Studio",
                                "cardDescription": "Interactive Google Maps & corridor metrics",
                                "cardIcon": "map",
                                "children": ["layout_col"],
                            },
                            {
                                "id": "layout_col",
                                "component": "MaterialColumn",
                                "justify": "start",
                                "children": ["map_view", "chart_view"],
                            },
                            {
                                "id": "map_view",
                                "component": "GoogleMap",
                                "center": {"lat": 37.7749, "lng": -122.4194},
                                "zoom": 13,
                                "mode": "roadmap",
                            },
                            {
                                "id": "chart_view",
                                "component": "VegaChart",
                                "spec": {"path": "/charts/corridorSpec"},
                            },
                        ],
                    },
                },
            },
            {
                "kind": "data",
                "metadata": {"mimeType": "application/json+a2ui"},
                "data": {
                    "version": "v0.9",
                    "updateDataModel": {
                        "surfaceId": "geospatial_studio",
                        "path": "/charts/corridorSpec",
                        "value": {
                            "$schema": "https://vega.github.io/schema/vega-lite/v5.json",
                            "mark": "bar",
                            "data": {
                                "values": [
                                    {"category": "EV Chargers", "count": 42},
                                    {"category": "Transit Hubs", "count": 19},
                                ]
                            },
                            "encoding": {
                                "x": {"field": "category", "type": "nominal"},
                                "y": {"field": "count", "type": "quantitative"},
                            },
                        },
                    },
                },
            },
        ]
    }

    return {
        "agent_card.json": json.dumps(agent_card, indent=2) + "\n",
        "sample_a2ui_surface.json": json.dumps(surface_parts, indent=2) + "\n",
    }


def build_tier4_files(
    cloud_run_url: str,
    collection_id: str = "geospatial_mcp_app",
) -> Dict[str, str]:
    """Generate Pattern 4 Streamable HTTP custom_mcp connector and SEP-1865 manifest."""
    mcp_endpoint = cloud_run_url.rstrip("/") + "/mcp"
    connector = {
        "collectionId": collection_id,
        "collectionDisplayName": "Geospatial Insights Embedded MCP Studio",
        "dataConnector": {
            "dataSource": "custom_mcp",
            "dataSourceVersion": 1,
            "autoRunDisabled": True,
            "entities": [{"entityName": "mcp_data"}],
            "connectorModes": ["ACTIONS"],
            "actionConfig": {
                "isActionConfigured": True,
                "createBapConnection": False,
                "actionParams": {
                    "auth_type": "NO_AUTH",
                    "instance_uri": mcp_endpoint,
                    "mcp_server_description": "Interactive Geospatial Analytics MCP App.",
                    "mcp_server_source": "BYO_MCP",
                    "tool_list": "open_geospatial_studio get_job_status",
                },
            },
        },
    }

    manifest = {
        "tools": [
            {
                "name": "open_geospatial_studio",
                "description": "Opens the interactive Geospatial Analytics workspace.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"location": {"type": "string"}},
                },
                "annotations": {"readOnlyHint": True, "destructiveHint": False},
                "_meta": {
                    "ui": {
                        "resourceUri": "ui://geospatial-studio/workspace.html",
                        "visibility": ["model", "app"],
                    },
                    "com.google.gemini/isGeminiEnterpriseApp": True,
                },
            },
            {
                "name": "get_job_status",
                "description": "Polls an async Geospatial Studio job started by open_geospatial_studio.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"job_id": {"type": "string"}},
                    "required": ["job_id"],
                },
                "annotations": {"readOnlyHint": True, "destructiveHint": False},
                "_meta": {"ui": {"visibility": ["app"]}},
            },
        ],
        "resources": [
            {
                "uri": "ui://geospatial-studio/workspace.html",
                "mimeType": "text/html;profile=mcp-app",
                "_meta": {
                    "ui": {
                        "csp": {
                            "resourceDomains": [
                                "blob:",
                                "https://*.googleapis.com",
                                "https://*.gstatic.com",
                            ],
                            "connectDomains": ["https://*.googleapis.com"],
                            "frameDomains": ["https://www.google.com"],
                        }
                    }
                },
            }
        ],
    }

    return {
        "custom_mcp_connector.json": json.dumps(connector, indent=2) + "\n",
        "mcp_manifest.json": json.dumps(manifest, indent=2) + "\n",
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Scaffold Gemini Enterprise Geospatial Insights integrations."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--pattern", type=int, choices=[1, 2, 3, 4], help="Integration pattern (1-4).")
    group.add_argument("--tier", type=int, choices=[1, 2, 3, 4], help="Deprecated alias for --pattern.")
    parser.add_argument("--project", default="your-gcp-project")
    parser.add_argument("--project-number", default="123456789012")
    parser.add_argument("--engine-id", default="my-ge-engine")
    parser.add_argument("--collection-id", default=None)
    parser.add_argument("--region", default="us-central1")
    parser.add_argument("--ge-location", default="global", choices=["global", "us", "eu"])
    parser.add_argument(
        "--cloud-run-url",
        default="https://geospatial-studio-123456789012.us-central1.run.app",
    )
    parser.add_argument("--out-dir", required=True)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    pattern = args.pattern or args.tier
    out_dir = Path(args.out_dir)

    if pattern == 1:
        cid = args.collection_id or "my_geospatial_bq_connector"
        files = build_tier1_files(
            project=args.project,
            collection_id=cid,
            project_number=args.project_number,
            engine_id=args.engine_id,
            region_location=args.ge_location,
        )
    elif pattern == 2:
        files = build_tier2_files(
            project=args.project,
            project_number=args.project_number,
            engine_id=args.engine_id,
            region=args.region,
            ge_location=args.ge_location,
        )
    elif pattern == 3:
        files = build_tier3_files(cloud_run_url=args.cloud_run_url)
    else:
        cid = args.collection_id or "geospatial_mcp_app"
        files = build_tier4_files(
            cloud_run_url=args.cloud_run_url,
            collection_id=cid,
        )

    for rel_path, content in files.items():
        target = out_dir / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        print(f"Wrote {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
