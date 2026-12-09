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
"""Deterministic validator for Gemini Enterprise Geospatial Analytics integrations."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List

A2UI_PERSISTENCE_LIMIT_BYTES = 262_144  # 256 KiB session reopen threshold
A2UI_LIVE_DROP_LIMIT_BYTES = 1_048_576  # 1 MiB live payload drop limit

FORBIDDEN_BQ_ACTIONS = {"execute_sql", "cancel_job"}
REQUIRED_BQ_READONLY_ACTIONS = {
    "execute_sql_readonly",
    "get_dataset_info",
    "get_job",
    "get_query_results",
    "get_table_info",
    "list_dataset_ids",
    "list_table_ids",
}
HARDCODED_LIGHT_COLORS = {"#ffffff", "#f8f9fa", "#1f1f1f", "#e8f0fe", "white"}
GCS_URI_RE = re.compile(r"gs://[A-Za-z0-9._/-]+")


def _walk_strings(obj: Any, path: str = "$") -> List[tuple[str, str]]:
    found: List[tuple[str, str]] = []
    if isinstance(obj, str):
        found.append((path, obj))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            found.extend(_walk_strings(item, f"{path}[{idx}]"))
    elif isinstance(obj, dict):
        for k, v in obj.items():
            found.extend(_walk_strings(v, f"{path}.{k}"))
    return found


def validate_connector(data: Dict[str, Any]) -> List[str]:
    """Validates Tier 1 (bigquery_mcp) or Tier 4 (custom_mcp) connector payloads."""
    errors: List[str] = []
    dc = data.get("dataConnector") if "dataConnector" in data else data
    if not isinstance(dc, dict):
        return ["Connector payload must be a JSON object."]

    source = dc.get("dataSource")
    entities = [e.get("entityName") for e in dc.get("entities", []) if isinstance(e, dict)]

    if source == "bigquery_mcp":
        if "table" not in entities:
            errors.append("bigquery_mcp connector must include entityName='table' in entities.")
        bap = dc.get("bapConfig") or {}
        enabled = set(bap.get("enabledActions") or [])
        mutative = enabled & FORBIDDEN_BQ_ACTIONS
        if mutative:
            errors.append(
                f"bigquery_mcp enabledActions includes mutative actions {sorted(mutative)}; "
                "restrict to read-only BigQuery actions."
            )
        if not enabled:
            errors.append("bigquery_mcp bapConfig.enabledActions must explicitly list read-only actions.")
        elif not enabled.issubset(REQUIRED_BQ_READONLY_ACTIONS):
            unknown = sorted(enabled - REQUIRED_BQ_READONLY_ACTIONS)
            errors.append(f"bigquery_mcp enabledActions contains non-readonly/unknown actions: {unknown}.")
    elif source == "custom_mcp":
        if "mcp_data" not in entities:
            errors.append("custom_mcp connector must include entityName='mcp_data' in entities.")
        action_params = (dc.get("actionConfig") or {}).get("actionParams") or {}
        uri = str(action_params.get("instance_uri") or "")
        if not uri.startswith("https://"):
            errors.append(f"custom_mcp actionParams.instance_uri must be HTTPS (got {uri!r}).")
    else:
        errors.append(f"Unsupported or missing dataSource {source!r}; expected 'bigquery_mcp' or 'custom_mcp'.")

    for path, text in _walk_strings(data):
        if GCS_URI_RE.search(text):
            errors.append(f"Zero-URI violation: raw gs:// URI found at {path}.")
    return errors


def _iter_a2ui_components(obj: Any) -> List[Dict[str, Any]]:
    components: List[Dict[str, Any]] = []
    if isinstance(obj, dict):
        if "component" in obj:
            components.append(obj)
        for v in obj.values():
            components.extend(_iter_a2ui_components(v))
    elif isinstance(obj, list):
        for item in obj:
            components.extend(_iter_a2ui_components(item))
    return components


def validate_a2ui_payload(data: Any) -> List[str]:
    """Validates Tier 3 A2UI v0.9 messages against payload, map, Vega, and theme rules."""
    errors: List[str] = []
    parts: List[Any]
    if isinstance(data, dict) and isinstance(data.get("parts"), list):
        parts = data["parts"]
    elif isinstance(data, list):
        parts = data
    else:
        parts = [data]

    for idx, part in enumerate(parts):
        encoded_bytes = len(json.dumps(part, separators=(",", ":")).encode("utf-8"))
        if encoded_bytes >= A2UI_LIVE_DROP_LIMIT_BYTES:
            errors.append(
                f"Part[{idx}] is {encoded_bytes} bytes (>= 1 MiB live drop limit); "
                "split media blobs into separate updateDataModel parts."
            )
        elif encoded_bytes >= A2UI_PERSISTENCE_LIMIT_BYTES:
            errors.append(
                f"Part[{idx}] is {encoded_bytes} bytes (>= 256 KiB session reopen limit); "
                "split blobs or shrink payload below 256 KiB."
            )

    for comp in _iter_a2ui_components(data):
        ctype = comp.get("component")
        cid = comp.get("id", "<unnamed>")
        if ctype == "Canvas":
            title = str(comp.get("cardTitle") or "")
            if len(title) > 20:
                errors.append(f"Canvas '{cid}' cardTitle length {len(title)} exceeds 20 chars ({title!r}).")
        elif ctype == "GoogleMap":
            if "routes" in comp and comp["routes"] is not None:
                errors.append(f"GoogleMap '{cid}' must omit 'routes' to prevent camera/3D rendering failures.")
        elif ctype == "VegaChart":
            spec = comp.get("spec")
            if not (isinstance(spec, dict) and set(spec.keys()) == {"path"}):
                errors.append(
                    f"VegaChart '{cid}' spec must be a data-model path reference like {{\"path\": \"/charts/...\"}}, "
                    f"not inline spec keys."
                )
        style = comp.get("style")
        if isinstance(style, dict):
            for sk, sv in style.items():
                if isinstance(sv, str) and sv.strip().lower() in HARDCODED_LIGHT_COLORS:
                    errors.append(
                        f"Component '{cid}' style.{sk}={sv!r} uses hardcoded light color; "
                        "use var(--mat-sys-*) or light-dark()."
                    )

    # Check Vega specs in data model for hardcoded background
    for path, text in _walk_strings(data):
        if GCS_URI_RE.search(text):
            errors.append(f"Zero-URI violation: raw gs:// URI found at {path}.")
        if path.endswith(".background") and text.strip().lower() in HARDCODED_LIGHT_COLORS:
            errors.append(f"VegaChart background at {path} hardcodes {text!r}; omit background for dark-mode support.")

    return errors


def validate_mcp_manifest(data: Dict[str, Any]) -> List[str]:
    """Validates Tier 4 SEP-1865 MCP tools/list and resources/read payloads."""
    errors: List[str] = []
    tools = data.get("tools") or []
    resources = data.get("resources") or data.get("contents") or []

    if not isinstance(tools, list) or not isinstance(resources, list):
        return ["MCP manifest JSON must provide 'tools' and 'resources' (or 'contents') arrays."]

    for tool in tools:
        if not isinstance(tool, dict):
            continue
        tname = tool.get("name", "<unnamed>")
        meta_ui = (tool.get("_meta") or {}).get("ui") or {}
        if isinstance(meta_ui, dict) and "csp" in meta_ui:
            errors.append(f"Tool '{tname}' places 'csp' inside tools/list _meta.ui; move csp to resources/read.")
        annotations = tool.get("annotations") or {}
        if annotations.get("destructiveHint") is True:
            errors.append(f"Tool '{tname}' sets destructiveHint=True; Geospatial Analytics MCP tools should stay read-only.")

    has_mcp_app_resource = False
    for res in resources:
        if not isinstance(res, dict):
            continue
        mime = res.get("mimeType")
        if mime == "text/html;profile=mcp-app":
            has_mcp_app_resource = True
        csp = ((res.get("_meta") or {}).get("ui") or {}).get("csp") or {}
        res_domains = csp.get("resourceDomains") or []
        if any("googleapis.com" in str(d) for d in res_domains) and "blob:" not in res_domains:
            errors.append(
                f"Resource '{res.get('uri', '<unnamed>')}' allows googleapis.com without 'blob:' in resourceDomains; "
                "add 'blob:' for Maps WebGL/workers."
            )

    if not has_mcp_app_resource:
        errors.append("No resource declares mimeType='text/html;profile=mcp-app'.")

    for path, text in _walk_strings(data):
        if GCS_URI_RE.search(text):
            errors.append(f"Zero-URI violation: raw gs:// URI found at {path}.")
    return errors


def validate_sql_skill(text: str) -> List[str]:
    """Validates Tier 1 companion SQL SKILL.md frontmatter and Geospatial SQL guardrails."""
    errors: List[str] = []
    match = re.match(r"^---\n(.*?)\n---\n", text, flags=re.DOTALL)
    if not match:
        return ["SKILL.md must begin with YAML frontmatter delimited by --- lines."]
    frontmatter = match.group(1)
    name_m = re.search(r"^name:\s*(.+)$", frontmatter, flags=re.MULTILINE)
    desc_m = re.search(r"^description:\s*(.+)$", frontmatter, flags=re.MULTILINE)
    if not name_m:
        errors.append("YAML frontmatter missing 'name'.")
    else:
        name = name_m.group(1).strip().strip("\"'")
        if not re.match(r"^[a-z0-9-]{1,64}$", name):
            errors.append(f"Skill name {name!r} must be kebab-case <= 64 chars.")
    if not desc_m:
        errors.append("YAML frontmatter missing 'description'.")
    else:
        desc = desc_m.group(1).strip().strip("\"'")
        if len(desc) > 1024:
            errors.append(f"Skill description length {len(desc)} exceeds 1024 chars.")

    required_tokens = [
        ("execute_sql_readonly", "Skill must mandate read-only BigQuery execution (execute_sql_readonly)."),
        ("WITH AGGREGATION_THRESHOLD", "Skill must document Places Insights WITH AGGREGATION_THRESHOLD."),
        ("record_time", "Skill must document Roads Management Insights record_time partitioning."),
        ("_latest", "Skill must instruct querying Street View Insights *_latest views."),
    ]
    for token, msg in required_tokens:
        if token not in text:
            errors.append(msg)
    return errors


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate Gemini Enterprise Geospatial integration artifacts.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check-connector", type=Path, help="Path to connector JSON (bigquery_mcp or custom_mcp).")
    group.add_argument("--check-a2ui", type=Path, help="Path to A2UI v0.9 payload JSON.")
    group.add_argument("--check-mcp-manifest", type=Path, help="Path to MCP tools+resources JSON.")
    group.add_argument("--check-sql-skill", type=Path, help="Path to companion SQL SKILL.md.")
    args = parser.parse_args(argv)

    if args.check_connector:
        errors = validate_connector(json.loads(args.check_connector.read_text(encoding="utf-8")))
        label = str(args.check_connector)
    elif args.check_a2ui:
        errors = validate_a2ui_payload(json.loads(args.check_a2ui.read_text(encoding="utf-8")))
        label = str(args.check_a2ui)
    elif args.check_mcp_manifest:
        errors = validate_mcp_manifest(json.loads(args.check_mcp_manifest.read_text(encoding="utf-8")))
        label = str(args.check_mcp_manifest)
    else:
        errors = validate_sql_skill(args.check_sql_skill.read_text(encoding="utf-8"))
        label = str(args.check_sql_skill)

    if errors:
        print(f"FAIL ({label}): {len(errors)} issue(s) found:")
        for err in errors:
            print(f"  - {err}")
        return 1
    print(f"PASS ({label}): all checks satisfied.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
