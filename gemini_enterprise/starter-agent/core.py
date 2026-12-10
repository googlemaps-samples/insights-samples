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
"""Pure-stdlib guardrails, Zero-URI token session, A2A Card, and A2UI v0.9 builders."""

from __future__ import annotations

import json
import os
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

MAX_DATAPART_BYTES = 262_144
MAX_CARD_TITLE_LEN = 20
DEFAULT_MAX_BQ_BYTES = 5 * 1024 * 1024 * 1024
A2UI_MIME_TYPE = "application/json+a2ui"
A2UI_EXTENSION_PREFIX = "https://a2ui.org/a2a-extension/a2ui/"
A2UI_EXTENSION_URI_V09 = "https://a2ui.org/a2a-extension/a2ui/v0.9"
V09_COMPOSITE_CATALOG_ID = (
    "https://www.gstatic.com/vertexaisearch/a2ui/v0_9/"
    "gemini_enterprise_composite_catalog.json"
)

_GCS_URI_RE = re.compile(r"""gs://[^\s"'<>]+""", re.IGNORECASE)
_SIGNED_STORAGE_RE = re.compile(
    r"""https?://storage\.(?:googleapis|cloud\.google)\.com/[^\s"'<>]+""",
    re.IGNORECASE,
)
_BLOCKLISTED_SQL_KEYWORDS = re.compile(
    r"\b(?:CREATE|DROP|ALTER|INSERT|UPDATE|DELETE|MERGE|TRUNCATE|"
    r"GRANT|REVOKE|CALL|EXECUTE|EXPORT|LOAD|BEGIN|COMMIT|ROLLBACK)\b",
    re.IGNORECASE,
)


def normalize_allowed_gcs_prefix(raw_prefix: str) -> str:
    """Normalize ALLOWED_GCS_PREFIX to a gs://bucket/ prefix ending in '/'."""
    p = (raw_prefix or "").strip()
    if not p or not p.startswith("gs://"):
        return ""
    if not p.endswith("/"):
        p += "/"
    # Must contain at least a bucket name before trailing '/'
    if len(p) <= len("gs:///"):
        return ""
    return p


def scrub_storage_uris(obj: Any) -> Any:
    """Recursively redact raw Cloud Storage URIs while skipping inline base64 images."""
    if isinstance(obj, str):
        if obj.startswith("data:image/"):
            return obj
        cleaned = _GCS_URI_RE.sub("[redacted-storage-uri]", obj)
        cleaned = _SIGNED_STORAGE_RE.sub("[redacted-storage-url]", cleaned)
        return cleaned
    if isinstance(obj, dict):
        return {
            (scrub_storage_uris(k) if isinstance(k, str) else k): scrub_storage_uris(v)
            for k, v in obj.items()
        }
    if isinstance(obj, list):
        return [scrub_storage_uris(item) for item in obj]
    return obj


def _strip_sql_comments_and_literals(sql: str) -> str:
    """Strip SQL comments and quoted literals so keyword checks cannot be spoofed."""
    out: List[str] = []
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        if ch == "-" and i + 1 < n and sql[i + 1] == "-":
            end = sql.find("\n", i + 2)
            i = n if end == -1 else end + 1
            out.append(" ")
        elif ch == "/" and i + 1 < n and sql[i + 1] == "*":
            end = sql.find("*/", i + 2)
            i = n if end == -1 else end + 2
            out.append(" ")
        elif ch in ("'", '"', "`"):
            quote = ch
            i += 1
            while i < n:
                if sql[i] == "\\" and i + 1 < n:
                    i += 2
                    continue
                if sql[i] == quote:
                    if i + 1 < n and sql[i + 1] == quote:
                        i += 2
                        continue
                    i += 1
                    break
                i += 1
            out.append(" '' ")
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def validate_readonly_sql(sql: str) -> Tuple[bool, str]:
    """Validate that a BigQuery statement is single-statement read-only GoogleSQL."""
    raw = (sql or "").strip()
    if not raw:
        return False, "SQL query cannot be empty."
    stripped = _strip_sql_comments_and_literals(raw).strip()
    if stripped.endswith(";"):
        stripped = stripped[:-1].strip()
        if raw.endswith(";"):
            raw = raw[:-1].strip()
    if ";" in stripped:
        return False, "Only single-statement read-only SQL queries are permitted."
    if not re.match(r"^(?:SELECT|WITH)\b", stripped, re.IGNORECASE):
        return False, "Only SELECT or WITH read-only queries are permitted."
    m = _BLOCKLISTED_SQL_KEYWORDS.search(stripped)
    if m:
        return False, f"Forbidden SQL keyword detected: {m.group(0).upper()}."
    return True, raw


def extract_json_block(text: str) -> Optional[Dict[str, Any]]:
    """Extract the top-level JSON object from a model response string."""
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        parsed = json.loads(text[start : end + 1])
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


def build_agent_card_dict(base_url: str) -> Dict[str, Any]:
    """Build an A2A v0.3.0 Agent Card advertising A2UI v0.9 Canvas support."""
    normalized = base_url.rstrip("/") + "/"
    return {
        "name": "Geospatial Insights Starter Agent",
        "description": (
            "Queries Google Maps Platform Geospatial Analytics datasets in BigQuery, "
            "renders Street View imagery previews, and opens an interactive GoogleMap "
            "and VegaChart Canvas inside Gemini Enterprise."
        ),
        "url": normalized,
        "version": "1.0.0",
        "protocolVersion": "0.3.0",
        "preferredTransport": "JSONRPC",
        "defaultInputModes": ["text/plain"],
        "defaultOutputModes": ["text/plain", A2UI_MIME_TYPE],
        "capabilities": {
            "streaming": True,
            "extensions": [
                {
                    "uri": A2UI_EXTENSION_URI_V09,
                    "description": "A2UI v0.9 split-screen Geospatial Canvas",
                    "required": False,
                }
            ],
        },
        "skills": [
            {
                "id": "geospatial-analytics-studio",
                "name": "Geospatial Analytics Studio",
                "description": (
                    "Answers Places Insights, Roads Management Insights, and Street View "
                    "Insights questions with read-only BigQuery SQL, Zero-URI Street View "
                    "previews, and an interactive GoogleMap + VegaChart Canvas."
                ),
                "tags": ["geospatial", "google-maps", "bigquery"],
            }
        ],
        "supportsAuthenticatedExtendedCard": False,
    }


def _check_part_size(msg: Dict[str, Any]) -> None:
    envelope = {
        "kind": "data",
        "metadata": {"mimeType": A2UI_MIME_TYPE},
        "data": msg,
    }
    size = len(json.dumps(envelope, ensure_ascii=False).encode("utf-8"))
    if size >= MAX_DATAPART_BYTES:
        raise ValueError(
            f"A2UI DataPart exceeds 256 KiB safety threshold ({size} bytes)."
        )


def build_a2ui_messages(
    title: str,
    subtitle: str,
    center: Dict[str, float],
    markers: Optional[List[Dict[str, Any]]] = None,
    chart_rows: Optional[List[Dict[str, Any]]] = None,
    x_field: str = "label",
    y_field: str = "value",
    chart_title: str = "Summary Metrics",
    image_data_uri: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Build valid A2UI v0.9 envelopes for Gemini Enterprise's split-screen Canvas."""
    surface_id = "geospatial_studio"
    safe_markers = []
    for m in (markers or [])[:25]:
        if isinstance(m, dict) and "lat" in m and "lng" in m:
            safe_markers.append(
                {
                    "lat": float(m["lat"]),
                    "lng": float(m["lng"]),
                    "title": str(scrub_storage_uris(m.get("title", "Location")))[:60],
                }
            )

    col_children = ["header_text", "sub_text", "studio_map", "summary_chart"]
    components: List[Dict[str, Any]] = [
        {
            "id": "root",
            "component": "Canvas",
            "autoOpen": True,
            "cardTitle": (title or "Geospatial Studio")[:MAX_CARD_TITLE_LEN],
            "cardDescription": str(scrub_storage_uris(subtitle))[:120],
            "cardIcon": "map",
            "children": ["main_col"],
        },
        {
            "id": "main_col",
            "component": "MaterialColumn",
            "justify": "start",
            "children": col_children,
        },
        {
            "id": "header_text",
            "component": "MaterialText",
            "text": str(scrub_storage_uris(title or "Geospatial Studio")),
            "usageHint": "h3",
        },
        {
            "id": "sub_text",
            "component": "MaterialText",
            "text": str(scrub_storage_uris(subtitle)),
            "usageHint": "body2",
        },
        {
            "id": "studio_map",
            "component": "GoogleMap",
            "center": {
                "lat": float(center.get("lat", 30.2672)),
                "lng": float(center.get("lng", -97.7431)),
            },
            "zoom": 13,
            "mode": "roadmap",
            "tilt": 45,
            "markers": safe_markers,
        },
        {
            "id": "summary_chart",
            "component": "VegaChart",
            "spec": {"path": "/charts/summarySpec"},
        },
    ]

    if image_data_uri and image_data_uri.startswith("data:image/"):
        col_children.insert(3, "svi_preview")
        components.append(
            {
                "id": "svi_preview",
                "component": "MaterialImage",
                "url": {"path": "/streetView/imageUri"},
                "altText": "Street View observation preview",
            }
        )

    safe_rows = [
        {
            x_field: str(scrub_storage_uris(r.get(x_field, "")))[:40],
            y_field: float(r.get(y_field, 0) or 0),
        }
        for r in (chart_rows or [])[:20]
        if isinstance(r, dict)
    ]
    if not safe_rows:
        safe_rows = [{x_field: "Matched rows", y_field: float(len(safe_markers))}]

    vega_spec = {
        "$schema": "https://vega.github.io/schema/vega-lite/v5.json",
        "title": chart_title[:60],
        "width": "container",
        "height": 200,
        "data": {"values": safe_rows},
        "mark": {"type": "bar", "cornerRadiusEnd": 4},
        "encoding": {
            "x": {"field": x_field, "type": "nominal", "sort": "-y", "title": None},
            "y": {"field": y_field, "type": "quantitative", "title": y_field.title()},
        },
    }

    messages: List[Dict[str, Any]] = [
        {
            "version": "v0.9",
            "createSurface": {
                "surfaceId": surface_id,
                "catalogId": V09_COMPOSITE_CATALOG_ID,
            },
        },
        {
            "version": "v0.9",
            "updateComponents": {
                "surfaceId": surface_id,
                "components": components,
            },
        },
        {
            "version": "v0.9",
            "updateDataModel": {
                "surfaceId": surface_id,
                "path": "/charts/summarySpec",
                "value": vega_spec,
            },
        },
    ]

    if image_data_uri and image_data_uri.startswith("data:image/"):
        messages.append(
            {
                "version": "v0.9",
                "updateDataModel": {
                    "surfaceId": surface_id,
                    "path": "/streetView/imageUri",
                    "value": image_data_uri,
                },
            }
        )

    for msg in messages:
        _check_part_size(msg)
    return messages


class TurnSession:
    """Per-request tool closure keeping gs:// URIs and base64 blobs out of model context."""

    def __init__(
        self,
        *,
        billing_project: str,
        bq_client_factory: Callable[[str], Any],
        storage_client_factory: Callable[[Optional[str]], Any],
        image_encoder: Callable[[bytes], Optional[str]],
        query_job_config_factory: Optional[Callable[..., Any]] = None,
        allowed_gcs_prefix: str = "",
        max_bq_bytes: int = DEFAULT_MAX_BQ_BYTES,
    ) -> None:
        self.billing_project = billing_project
        self._bq_client_factory = bq_client_factory
        self._storage_client_factory = storage_client_factory
        self._image_encoder = image_encoder
        self._query_job_config_factory = query_job_config_factory or self._default_job_config
        self.allowed_gcs_prefix = normalize_allowed_gcs_prefix(allowed_gcs_prefix)
        self.max_bq_bytes = max_bq_bytes
        self._token_to_gcs: Dict[str, str] = {}
        self._gcs_to_token: Dict[str, str] = {}
        self.captured_image_uri: Optional[str] = None

    @staticmethod
    def _default_job_config(**kwargs: Any) -> Any:
        from google.cloud import bigquery

        return bigquery.QueryJobConfig(**kwargs)

    def _tokenize_gcs_uris(self, obj: Any) -> Any:
        if isinstance(obj, str) and obj.startswith("gs://"):
            if self.allowed_gcs_prefix and obj.startswith(self.allowed_gcs_prefix):
                token = self._gcs_to_token.get(obj)
                if not token:
                    token = f"img_ref_{len(self._token_to_gcs) + 1}"
                    self._gcs_to_token[obj] = token
                    self._token_to_gcs[token] = obj
                return token
            return "[redacted-storage-uri]"
        if isinstance(obj, dict):
            return {k: self._tokenize_gcs_uris(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [self._tokenize_gcs_uris(item) for item in obj]
        return scrub_storage_uris(obj)

    def list_datasets(self) -> Dict[str, Any]:
        """List BigQuery datasets in the configured billing project."""
        if not self.billing_project:
            return {"error": "GOOGLE_CLOUD_PROJECT or BQ_BILLING_PROJECT is not set."}
        client = self._bq_client_factory(self.billing_project)
        return {
            "project": self.billing_project,
            "datasets": [ds.dataset_id for ds in client.list_datasets()],
        }

    def list_tables(self, dataset_id: str, project_id: Optional[str] = None) -> Dict[str, Any]:
        """List tables and views inside a BigQuery dataset."""
        proj = project_id or self.billing_project
        if not proj:
            return {"error": "Project ID is required."}
        client = self._bq_client_factory(self.billing_project or proj)
        tables = [t.table_id for t in client.list_tables(f"{proj}.{dataset_id}")]
        return {"dataset": f"{proj}.{dataset_id}", "tables": tables[:100]}

    def run_readonly_bq(self, sql: str) -> Dict[str, Any]:
        """Dry-run and execute a bounded read-only GoogleSQL query against BigQuery."""
        ok, result = validate_readonly_sql(sql)
        if not ok:
            return {"error": result}
        if not self.billing_project:
            return {"error": "GOOGLE_CLOUD_PROJECT or BQ_BILLING_PROJECT is not set."}

        client = self._bq_client_factory(self.billing_project)
        dry_cfg = self._query_job_config_factory(dry_run=True, use_query_cache=False)
        dry_job = client.query(result, job_config=dry_cfg)
        stmt_type = getattr(dry_job, "statement_type", "SELECT")
        if stmt_type and str(stmt_type).upper() != "SELECT":
            return {"error": f"Only SELECT queries are permitted (got {stmt_type})."}

        est_bytes = int(getattr(dry_job, "total_bytes_processed", 0) or 0)
        if est_bytes > self.max_bq_bytes:
            return {
                "error": (
                    f"Query dry-run estimated {est_bytes} bytes, exceeding "
                    f"MAX_BQ_BYTES ({self.max_bq_bytes}). Add tighter spatial or date filters."
                )
            }

        run_cfg = self._query_job_config_factory(maximum_bytes_billed=self.max_bq_bytes)
        raw_rows = [
            dict(row.items())
            for row in client.query(result, job_config=run_cfg).result(max_results=100)
        ]
        safe_rows = scrub_storage_uris(self._tokenize_gcs_uris(raw_rows))
        return {
            "row_count": len(safe_rows),
            "bytes_estimated": est_bytes,
            "rows": safe_rows,
        }

    def fetch_svi_preview(self, image_ref: str) -> Dict[str, Any]:
        """Attach an image preview to the turn Canvas using an opaque img_ref_N token."""
        if not self.allowed_gcs_prefix:
            return {"ok": False, "error": "ALLOWED_GCS_PREFIX is not configured."}
        gcs_uri = self._token_to_gcs.get((image_ref or "").strip())
        if not gcs_uri:
            return {"ok": False, "error": "Unknown image_ref token; pass an img_ref_* from query rows."}
        if not gcs_uri.startswith(self.allowed_gcs_prefix):
            return {"ok": False, "error": "Requested object path is outside ALLOWED_GCS_PREFIX."}

        without_scheme = gcs_uri[len("gs://") :]
        bucket_name, _, blob_name = without_scheme.partition("/")
        if not bucket_name or not blob_name:
            return {"ok": False, "error": "Invalid storage object reference."}

        client = self._storage_client_factory(self.billing_project or None)
        raw_bytes = client.bucket(bucket_name).blob(blob_name).download_as_bytes()
        data_uri = self._image_encoder(raw_bytes)
        if not data_uri or not data_uri.startswith("data:image/"):
            return {"ok": False, "error": "Failed to encode image within A2UI payload limit."}

        self.captured_image_uri = data_uri
        return {
            "ok": True,
            "note": "Street View preview attached directly to interactive Canvas.",
        }

    def build_result(self, raw_text: str) -> Tuple[str, List[Dict[str, Any]], List[str]]:
        """Assemble scrubbed Markdown reply, A2UI v0.9 Canvas envelopes, and suggestions."""
        payload = extract_json_block(raw_text) or {}
        md_answer = str(scrub_storage_uris(payload.get("answer") or raw_text))
        a2ui_msgs = build_a2ui_messages(
            title=str(payload.get("canvas_title") or "Geospatial Studio"),
            subtitle=str(payload.get("canvas_subtitle") or "BigQuery Geospatial Insights"),
            center=(
                payload.get("center")
                if isinstance(payload.get("center"), dict)
                else {"lat": 30.2672, "lng": -97.7431}
            ),
            markers=payload.get("markers") if isinstance(payload.get("markers"), list) else [],
            chart_rows=payload.get("chart_rows") if isinstance(payload.get("chart_rows"), list) else [],
            chart_title=str(payload.get("chart_title") or "Summary Metrics"),
            image_data_uri=self.captured_image_uri,
        )
        suggestions = [
            "Filter to the top 5 locations with coordinates",
            "Summarize Street View coverage for this area",
            "Compare delays across corridors over the past 24 hours",
        ]
        return md_answer, a2ui_msgs, suggestions
