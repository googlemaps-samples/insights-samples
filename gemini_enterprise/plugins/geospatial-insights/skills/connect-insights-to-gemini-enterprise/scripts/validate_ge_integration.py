#!/usr/bin/env python3
"""Validate Gemini Enterprise Geospatial Analytics integration artifacts."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict, Iterable, List

MAX_DATAPART_BYTES = 262_144
MAX_CARD_TITLE_LEN = 20
READONLY_BQ_ACTIONS = {
    "execute_sql_readonly",
    "get_dataset_info",
    "get_job",
    "get_query_results",
    "get_table_info",
    "list_dataset_ids",
    "list_table_ids",
}
FORBIDDEN_COLORS = {"#ffffff", "#f8f9fa", "#1f1f1f", "#e8f0fe", "white", "#000000"}
VALID_USAGE_HINTS = {
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "subtitle1",
    "subtitle2",
    "body1",
    "body2",
    "caption",
    "body",
}
A2UI_V09_EXTENSION = "https://a2ui.org/a2a-extension/a2ui/v0.9"
REASONING_ENGINE_RE = re.compile(
    r"^projects/[^/]+/locations/[^/]+/reasoningEngines/[^/]+$"
)


def _walk_strings(obj: Any) -> Iterable[str]:
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for value in obj.values():
            yield from _walk_strings(value)
    elif isinstance(obj, list):
        for item in obj:
            yield from _walk_strings(item)


def validate_connector(data: Dict[str, Any]) -> List[str]:
    """Validate bigquery_mcp v2 or custom_mcp v1 Discovery Engine connector payloads."""
    errors: List[str] = []
    dc = data.get("dataConnector", {})
    source = dc.get("dataSource")
    if source not in {"bigquery_mcp", "custom_mcp"}:
        errors.append(f"Unsupported dataSource: {source!r}")
        return errors

    if any("gs://" in s for s in _walk_strings(data)):
        errors.append("Zero-URI violation: raw gs:// URI found inside connector configuration.")

    entity_names = {
        e.get("entityName") for e in dc.get("entities", []) if isinstance(e, dict)
    }

    if source == "bigquery_mcp":
        if "table" not in entity_names:
            errors.append("bigquery_mcp connector must declare entityName 'table' in entities.")
        bap_actions = dc.get("bapConfig", {}).get("enabledActions", [])
        legacy_actions = (
            dc.get("actionConfig", {}).get("actionParams", {}).get("enabledActions", [])
        )
        actions = bap_actions or legacy_actions
        if not bap_actions:
            errors.append("bigquery_mcp v2 must declare enabledActions inside dataConnector.bapConfig.")
        unsafe = [a for a in actions if a not in READONLY_BQ_ACTIONS]
        if unsafe:
            errors.append(f"Unsafe or non-readonly BigQuery actions enabled: {unsafe}")
        billing_proj = (
            dc.get("actionConfig", {}).get("actionParams", {}).get("billing_project_id", "")
        )
        if not billing_proj:
            errors.append("bigquery_mcp must specify actionConfig.actionParams.billing_project_id.")
    else:
        if "mcp_data" not in entity_names:
            errors.append("custom_mcp connector must declare entityName 'mcp_data' in entities.")
        action_cfg = dc.get("actionConfig", {})
        if "actionParams" not in action_cfg:
            errors.append("custom_mcp must nest actionParams inside actionConfig.")
        ap = action_cfg.get("actionParams", {})
        if "spec_type" in ap:
            errors.append("custom_mcp actionParams must not inject non-standard 'spec_type'.")
        uri = ap.get("instance_uri", "")
        if not uri.startswith("https://"):
            errors.append(f"custom_mcp instance_uri must use https:// (got {uri!r}).")

    return errors


def validate_sql_skill(text: str) -> List[str]:
    """Validate companion BigQuery SQL SKILL.md rules for read-only & ToS safety."""
    errors: List[str] = []
    lower = text.lower()
    if "execute_sql_readonly" not in text:
        errors.append("SQL skill must mandate read-only execution via execute_sql_readonly.")
    if "aggregation_threshold" not in lower:
        errors.append("SQL skill must document WITH AGGREGATION_THRESHOLD for Places.")
    if "st_dwithin" not in lower and "st_intersects" not in lower:
        errors.append("SQL skill must require spatial filtering (ST_DWITHIN / ST_INTERSECTS).")
    if "never" not in lower or "gs://" not in lower:
        errors.append("SQL skill must explicitly prohibit returning gs:// URIs.")
    return errors


def _extract_a2ui_messages(payload: Any) -> tuple[List[Dict[str, Any]], List[str]]:
    errors: List[str] = []
    messages: List[Dict[str, Any]] = []

    if isinstance(payload, dict) and "parts" in payload:
        items = payload["parts"]
    elif isinstance(payload, list):
        items = payload
    else:
        items = [payload]

    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            errors.append(f"Item {idx} is not a JSON object.")
            continue
        encoded_bytes = len(json.dumps(item).encode("utf-8"))
        if encoded_bytes >= MAX_DATAPART_BYTES:
            errors.append(
                f"A2A DataPart {idx} is {encoded_bytes} bytes (>= {MAX_DATAPART_BYTES} byte limit)."
            )
        if item.get("kind") == "data" and "data" in item:
            meta_mime = item.get("metadata", {}).get("mimeType")
            if meta_mime != "application/json+a2ui":
                errors.append(
                    f"DataPart {idx} metadata.mimeType must be 'application/json+a2ui', got {meta_mime!r}."
                )
            messages.append(item["data"])
        else:
            messages.append(item)
    return messages, errors


def validate_a2ui_payload(payload: Any) -> List[str]:
    """Validate A2UI v0.9 sequence, Canvas nesting, GoogleMap, VegaChart, and Zero-URI rules."""
    messages, errors = _extract_a2ui_messages(payload)
    if not messages:
        errors.append("Empty A2UI payload.")
        return errors

    created_surfaces = set()
    updated_data_paths = set()
    referenced_chart_paths: List[str] = []

    for idx, msg in enumerate(messages):
        if not isinstance(msg, dict):
            errors.append(f"A2UI message {idx} must be a dict.")
            continue
        if any("gs://" in s for s in _walk_strings(msg)):
            errors.append(f"Zero-URI violation in message {idx}: raw gs:// URI exposed.")

        is_a2ui_envelope = any(
            k in msg for k in ("version", "createSurface", "updateComponents", "updateDataModel")
        )
        if not is_a2ui_envelope:
            continue

        if msg.get("version") != "v0.9":
            errors.append(f"A2UI message {idx} must declare version == 'v0.9'.")

        if "createSurface" in msg:
            sid = msg["createSurface"].get("surfaceId")
            if not sid:
                errors.append(f"createSurface in message {idx} missing surfaceId.")
            else:
                created_surfaces.add(sid)

        if "updateDataModel" in msg:
            udm = msg["updateDataModel"]
            if udm.get("path"):
                updated_data_paths.add(udm["path"])
            val = udm.get("value")
            if isinstance(val, dict) and ("$schema" in val or "mark" in val) and "background" in val:
                errors.append(
                    f"Vega-Lite spec in updateDataModel ({udm.get('path')!r}) must omit hardcoded background."
                )

        if "updateComponents" in msg:
            uc = msg["updateComponents"]
            sid = uc.get("surfaceId")
            if sid and sid not in created_surfaces:
                errors.append(
                    f"updateComponents for {sid!r} appeared before createSurface."
                )
            comps = uc.get("components", [])
            comp_ids = {c.get("id") for c in comps if isinstance(c, dict) and c.get("id")}
            comp_by_id = {
                c["id"]: c for c in comps if isinstance(c, dict) and "id" in c
            }

            for c in comps:
                ctype = c.get("component")
                for child_id in c.get("children", []):
                    if child_id not in comp_ids:
                        errors.append(
                            f"Component {c.get('id')!r} references missing child {child_id!r}."
                        )

                if ctype == "Canvas":
                    title = c.get("cardTitle", "")
                    if len(title) > MAX_CARD_TITLE_LEN:
                        errors.append(
                            f"Canvas cardTitle {title!r} exceeds {MAX_CARD_TITLE_LEN} chars."
                        )
                    children = c.get("children", [])
                    if len(children) != 1 or (
                        comp_by_id.get(children[0], {}).get("component")
                        != "MaterialColumn"
                    ):
                        errors.append(
                            "Canvas.children must wrap layout inside a single MaterialColumn."
                        )

                if ctype == "GoogleMap" and "routes" in c:
                    errors.append(
                        "GoogleMap must omit 'routes' to avoid blank 3D map renders."
                    )

                if ctype == "MaterialText" and "usageHint" in c:
                    hint = c.get("usageHint")
                    if hint not in VALID_USAGE_HINTS:
                        errors.append(
                            f"MaterialText {c.get('id')!r} has invalid usageHint {hint!r}."
                        )

                if ctype == "VegaChart":
                    spec = c.get("spec")
                    if not isinstance(spec, dict) or "path" not in spec:
                        errors.append(
                            "VegaChart.spec must bind to a data-model {'path': '...'}."
                        )
                    else:
                        referenced_chart_paths.append(spec["path"])
                    if isinstance(spec, dict) and "background" in spec:
                        errors.append("VegaChart spec must omit hardcoded background.")

                if ctype in {"IFrameUrl", "IFrameSrcdoc"}:
                    errors.append(f"Disallowed iframe widget {ctype!r} in untrusted check.")

                style = c.get("style", {})
                if isinstance(style, dict):
                    for s in _walk_strings(style):
                        if s.strip().lower() in FORBIDDEN_COLORS:
                            errors.append(f"Hardcoded theme color {s!r} in {c.get('id')!r}.")

    for path in referenced_chart_paths:
        if path not in updated_data_paths:
            errors.append(
                f"VegaChart spec path {path!r} has no matching updateDataModel message."
            )

    return errors


def validate_agent_card(card: Dict[str, Any]) -> List[str]:
    """Validate Pattern 3 A2A Agent Card for Gemini Enterprise discovery and A2UI v0.9."""
    errors: List[str] = []
    if any("gs://" in s for s in _walk_strings(card)):
        errors.append("Zero-URI violation: Agent Card must not contain gs:// URIs.")
    for field in ("name", "description", "version", "protocolVersion"):
        if not card.get(field):
            errors.append(f"Agent Card missing required field {field!r}.")
    url = card.get("url", "")
    if not isinstance(url, str) or not url.startswith("https://"):
        errors.append(f"Agent Card url must use https:// (got {url!r}).")
    if "application/json+a2ui" not in card.get("defaultOutputModes", []):
        errors.append("Agent Card defaultOutputModes must include 'application/json+a2ui'.")
    exts = card.get("capabilities", {}).get("extensions", [])
    if not any(e.get("uri") == A2UI_V09_EXTENSION for e in exts if isinstance(e, dict)):
        errors.append(f"Agent Card capabilities.extensions must include {A2UI_V09_EXTENSION!r}.")
    skills = card.get("skills", [])
    if not isinstance(skills, list) or not skills:
        errors.append("Agent Card must declare at least one item in 'skills'.")
    else:
        for i, skill in enumerate(skills):
            for req in ("id", "name", "description"):
                if not isinstance(skill, dict) or not skill.get(req):
                    errors.append(f"Agent Card skills[{i}] missing {req!r}.")
    return errors


def validate_adk_registration(reg: Dict[str, Any]) -> List[str]:
    """Validate Pattern 2 Discovery Engine ADK registration JSON."""
    errors: List[str] = []
    if any("gs://" in s for s in _walk_strings(reg)):
        errors.append("Zero-URI violation: ADK registration must not contain gs:// URIs.")
    for field in ("displayName", "description"):
        if not reg.get(field):
            errors.append(f"ADK registration missing {field!r}.")
    adk_def = reg.get("adkAgentDefinition", {})
    if "toolSettings" in adk_def:
        errors.append("Remove deprecated adkAgentDefinition.toolSettings.")
    engine_path = adk_def.get("provisionedReasoningEngine", {}).get("reasoningEngine", "")
    if not REASONING_ENGINE_RE.match(engine_path):
        errors.append(
            "adkAgentDefinition.provisionedReasoningEngine.reasoningEngine must match "
            "projects/<num>/locations/<region>/reasoningEngines/<id>."
        )
    if "sharingConfig" not in reg:
        errors.append("ADK registration missing sharingConfig.")
    inv = reg.get("agentInvocationSpec")
    if isinstance(inv, dict) and not inv.get("description"):
        errors.append("agentInvocationSpec must include a non-empty description.")
    auth_cfg = reg.get("authorizationConfig")
    if auth_cfg == {}:
        errors.append("Remove empty authorizationConfig: {} placeholder.")
    return errors


def validate_mcp_manifest(manifest: Dict[str, Any]) -> List[str]:
    """Validate Pattern 4 SEP-1865 MCP tools/resources manifest and WebGL/Maps CSP."""
    errors: List[str] = []
    if any("gs://" in s for s in _walk_strings(manifest)):
        errors.append("Zero-URI violation: MCP manifest must not expose gs:// URIs.")

    tools = manifest.get("tools", [])
    for tool in tools:
        meta = tool.get("_meta", {})
        if "csp" in tool or "csp" in meta.get("ui", {}):
            errors.append(
                f"Tool {tool.get('name')!r} in tools/list must not declare csp "
                "(CSP belongs strictly on resources/read)."
            )
        ann = tool.get("annotations", {})
        if ann.get("destructiveHint") is True:
            errors.append(f"Tool {tool.get('name')!r} cannot enable destructiveHint=True.")

    res_items = manifest.get("resources") or manifest.get("contents") or []
    if not res_items:
        errors.append("MCP manifest must declare UI resources with mimeType and _meta.ui.csp.")
    for idx, res in enumerate(res_items):
        if res.get("mimeType") != "text/html;profile=mcp-app":
            errors.append(
                f"Resource[{idx}] mimeType must be 'text/html;profile=mcp-app'."
            )
        csp = res.get("_meta", {}).get("ui", {}).get("csp", {})
        res_domains = set(csp.get("resourceDomains", []))
        for required in ("blob:", "https://*.googleapis.com", "https://*.gstatic.com"):
            if required not in res_domains:
                errors.append(
                    f"Resource[{idx}] _meta.ui.csp.resourceDomains missing {required!r}."
                )
    return errors


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate Gemini Enterprise Geospatial configs.")
    parser.add_argument("--check-connector")
    parser.add_argument("--check-sql-skill")
    parser.add_argument("--check-adk-registration")
    parser.add_argument("--check-agent-card")
    parser.add_argument("--check-a2ui")
    parser.add_argument("--check-mcp-manifest")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    checks = []
    if args.check_connector:
        checks.append(("connector", validate_connector(_load_json(Path(args.check_connector)))))
    if args.check_sql_skill:
        checks.append(("sql-skill", validate_sql_skill(Path(args.check_sql_skill).read_text(encoding="utf-8"))))
    if args.check_adk_registration:
        checks.append(("adk-registration", validate_adk_registration(_load_json(Path(args.check_adk_registration)))))
    if args.check_agent_card:
        checks.append(("agent-card", validate_agent_card(_load_json(Path(args.check_agent_card)))))
    if args.check_a2ui:
        checks.append(("a2ui", validate_a2ui_payload(_load_json(Path(args.check_a2ui)))))
    if args.check_mcp_manifest:
        checks.append(("mcp-manifest", validate_mcp_manifest(_load_json(Path(args.check_mcp_manifest)))))

    if not checks:
        print("Pass at least one --check-* flag.")
        return 2

    all_errors: List[str] = []
    for name, errs in checks:
        if errs:
            for err in errs:
                all_errors.append(f"[{name}] {err}")
        else:
            print(f"[PASS] {name}")

    if all_errors:
        for err in all_errors:
            print(f"[FAIL] {err}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
