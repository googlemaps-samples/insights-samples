#!/usr/bin/env python3
# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
"""Generates starter configurations and code scaffolds for Gemini Enterprise Patterns 1-4."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict


def build_tier1_files(project: str, collection_id: str = "my_geospatial_bq_connector") -> Dict[str, str]:
    connector = {
        "collectionId": collection_id,
        "collectionDisplayName": "BigQuery Geospatial Insights",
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
    sql_skill = (
        "---\n"
        "name: geospatial-insights-bigquery\n"
        f"description: Queries Google Maps Platform Geospatial Analytics datasets in BigQuery (project {project}) via the BigQuery connector.\n"
        "---\n\n"
        f"# Geospatial Analytics BigQuery Grounding (`{project}`)\n\n"
        f"Always run read-only SQL via `execute_sql_readonly` against `{project}`.\n"
        "1. Places Insights: Use `SELECT WITH AGGREGATION_THRESHOLD` on `places`/`places_historical`; omit it on `PLACES_COUNT*` TVFs.\n"
        "2. Roads Management Insights: Filter `recent_roads_data` and `historical_travel_time` on `record_time`.\n"
        "3. Street View Insights: Query `*_latest` views and never emit raw Cloud Storage bucket URIs.\n"
    )
    return {
        "bigquery_connector.json": json.dumps(connector, indent=2) + "\n",
        "geospatial-insights-bigquery/SKILL.md": sql_skill,
    }


def build_tier2_files(project: str, project_number: str, engine_id: str) -> Dict[str, str]:
    reg = {
        "displayName": "Geospatial Insights Multimodal Agent",
        "description": "Queries BigQuery Insights datasets and inspects Street View imagery via ADK.",
        "adkAgentDefinition": {
            "toolSettings": {
                "toolDescription": "Delegate Geospatial Analytics queries and Street View visual audits here."
            },
            "provisionedReasoningEngine": {
                "reasoningEngine": f"projects/{project_number}/locations/us-central1/reasoningEngines/{{REASONING_ENGINE_ID}}"
            },
        },
        "sharingConfig": {"scope": "ALL_USERS"},
        "agentInvocationSpec": {"invocationMode": "AUTOMATIC"},
        "authorizationConfig": {},
    }
    deploy_note = (
        "# Pattern 2 Agent Engine (ADK) Notes\n"
        f"# Target project: {project} ({project_number})\n"
        f"# Gemini Enterprise engine: {engine_id}\n"
        "# Model: gemini-4-hydrogen (global, ThinkingConfig(thinking_level='LOW')); fallback: gemini-3.5-flash\n"
        "# Visual wire order: [thought, Part(inline_data=...), finalText]\n"
        "# Correlate per-turn blobs with tool_context.invocation_id; strip prior inline_data on Turn 2+.\n"
    )
    return {
        "adk_agent_registration.json": json.dumps(reg, indent=2) + "\n",
        "README_PATTERN2.txt": deploy_note,
    }


def build_tier3_files(cloud_run_url: str) -> Dict[str, str]:
    agent_card = {
        "name": "Geospatial Insights Two-Pane Studio",
        "description": "Split-screen A2A + A2UI v0.9 Geospatial Studio with native GoogleMap and VegaChart.",
        "url": cloud_run_url.rstrip("/") + "/",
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
                    "description": "A2UI v0.9 Composite Catalog surface renderer",
                }
            ],
        },
    }
    sample_a2ui = {
        "surfaceId": "geospatial_studio",
        "catalogId": "https://www.gstatic.com/vertexaisearch/a2ui/v0_9/gemini_enterprise_composite_catalog.json",
        "parts": [
            {
                "updateComponents": {
                    "surfaceId": "geospatial_studio",
                    "components": [
                        {
                            "id": "root",
                            "component": "Canvas",
                            "autoOpen": True,
                            "cardTitle": "Corridor Studio",
                            "cardDescription": "Interactive Google Maps and Geospatial Analytics workspace",
                            "cardIcon": "map",
                            "children": ["shell"],
                        },
                        {
                            "id": "shell",
                            "component": "MaterialColumn",
                            "justify": "start",
                            "style": {"gap": "12px", "color": "var(--mat-sys-on-surface)"},
                            "children": ["corridor_map", "corridor_chart"],
                        },
                        {
                            "id": "corridor_map",
                            "component": "GoogleMap",
                            "center": {"lat": 40.7685, "lng": -111.8911},
                            "zoom": 15,
                            "tilt": 0,
                            "mode": "roadmap",
                        },
                        {
                            "id": "corridor_chart",
                            "component": "VegaChart",
                            "spec": {"path": "/charts/corridorSpec"},
                            "height": 200,
                        },
                    ],
                }
            }
        ],
    }
    return {
        "agent_card.json": json.dumps(agent_card, indent=2) + "\n",
        "sample_a2ui_surface.json": json.dumps(sample_a2ui, indent=2) + "\n",
    }


def build_tier4_files(cloud_run_url: str) -> Dict[str, str]:
    connector = {
        "collectionId": "geospatial_mcp_app",
        "collectionDisplayName": "Geospatial Insights Studio MCP",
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
                    "instance_uri": cloud_run_url.rstrip("/") + "/mcp",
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
                "inputSchema": {"type": "object", "properties": {"location": {"type": "string"}}},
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
                "inputSchema": {"type": "object", "properties": {"job_id": {"type": "string"}}, "required": ["job_id"]},
                "annotations": {"readOnlyHint": True, "destructiveHint": False},
                "_meta": {
                    "ui": {
                        "visibility": ["app"],
                    }
                },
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate Gemini Enterprise Geospatial integration scaffolds.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--pattern", type=int, choices=[1, 2, 3, 4], help="Integration pattern (1-4).")
    group.add_argument("--tier", type=int, choices=[1, 2, 3, 4], help="Deprecated alias for --pattern.")
    parser.add_argument("--project", default="my-gcp-project")
    parser.add_argument("--project-number", default="123456789012")
    parser.add_argument("--engine-id", default="my-ge-engine")
    parser.add_argument("--cloud-run-url", default="https://geospatial-studio-123456789012.us-central1.run.app")
    parser.add_argument("--collection-id", default="my_geospatial_bq_connector")
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    pattern = args.pattern or args.tier

    if pattern == 1:
        files = build_tier1_files(args.project, args.collection_id)
    elif pattern == 2:
        files = build_tier2_files(args.project, args.project_number, args.engine_id)
    elif pattern == 3:
        files = build_tier3_files(args.cloud_run_url)
    else:
        files = build_tier4_files(args.cloud_run_url)

    for rel_path, content in files.items():
        target = args.out_dir / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        print(f"Wrote {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
