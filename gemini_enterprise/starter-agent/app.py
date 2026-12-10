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
"""Single-service Cloud Run A2A + A2UI v0.9 starter agent for Geospatial Analytics."""

from __future__ import annotations

import asyncio
import base64
import io
import os
import uuid
from typing import Any, Dict, List, Optional, Tuple

from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.apps import A2AStarletteApplication
from a2a.server.context import ServerCallContext
from a2a.server.events.event_queue import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.request_handlers.default_request_handler import TERMINAL_TASK_STATES
from a2a.server.tasks import InMemoryTaskStore, TaskUpdater
from a2a.types import (
    AgentCard,
    Artifact,
    DataPart,
    Message,
    MessageSendParams,
    Part,
    Role,
    Task,
    TaskArtifactUpdateEvent,
    TaskState,
    TaskStatus,
    TaskStatusUpdateEvent,
    TextPart,
)
from fastapi import FastAPI
from google import genai
from google.cloud import bigquery, storage
from google.genai import types as genai_types
from PIL import Image
from starlette.types import ASGIApp, Receive, Scope, Send

from core import (
    A2UI_EXTENSION_PREFIX,
    A2UI_EXTENSION_URI_V09,
    A2UI_MIME_TYPE,
    DEFAULT_MAX_BQ_BYTES,
    TurnSession,
    build_agent_card_dict,
    scrub_storage_uris,
)

DEFAULT_MODEL = os.environ.get("GEMINI_MODEL", "gemini-4-hydrogen")
MAX_BQ_BYTES = int(os.environ.get("MAX_BQ_BYTES", str(DEFAULT_MAX_BQ_BYTES)))
MAX_IMAGE_DATA_URI_BYTES = 150_000

_SYSTEM_PROMPT = """You are a Geospatial Analytics assistant in Gemini Enterprise.
You answer questions strictly from BigQuery tool results over subscribed Google Maps Platform
Geospatial Analytics datasets (Places Insights, Roads Management Insights, Street View Insights,
Weather Insights, WeatherNext, and Earth AI).

Rules:
1. Inspect datasets first if unsure (`list_datasets` / `list_tables`), then run read-only SQL.
2. Qualify every table as `<project>.<dataset>.<table>` and filter spatially (`ST_DWITHIN`,
   `ST_INTERSECTS`) or by partition (`record_time`) plus `LIMIT`.
3. Places Insights: use `SELECT WITH AGGREGATION_THRESHOLD` on `places` / `places_historical`,
   or omit `WITH AGGREGATION_THRESHOLD` when using `PLACES_COUNT*` TVFs.
4. Street View Insights: query `*_latest` views; never output raw `gs://` storage URIs in text.
   Query rows replace allowlisted storage paths with opaque tokens (`img_ref_1`, ...). When the
   user asks for Street View imagery or visual inspection and an `img_ref_*` token is present,
   call `fetch_svi_preview(image_ref)` once so the preview attaches safely to the right-hand Canvas.
5. Never invent rows, counts, place names, or coordinates on 0-row results.
6. After gathering results, return a JSON object wrapped ONLY in ```json ... ``` with keys:
   - "answer": concise Markdown summary with a Data & Scope footer (zero `gs://` links or tokens)
   - "canvas_title": <= 20 character title
   - "canvas_subtitle": 1-line scope summary
   - "center": {"lat": float, "lng": float}
   - "markers": [{"lat": float, "lng": float, "title": str}] (up to 20)
   - "chart_title": short chart heading
   - "chart_rows": [{"label": str, "value": float}] (up to 15)
"""


def _project_id() -> str:
    return (
        os.environ.get("BQ_BILLING_PROJECT")
        or os.environ.get("GOOGLE_CLOUD_PROJECT")
        or ""
    )


def _thinking_config(model_name: str) -> genai_types.ThinkingConfig:
    if "gemini-2.5" in (model_name or "").lower():
        return genai_types.ThinkingConfig(thinking_budget=128)
    return genai_types.ThinkingConfig(thinking_level="LOW")


def encode_jpeg_data_uri(raw_bytes: bytes) -> Optional[str]:
    """Resize raw image bytes to a JPEG data URI strictly under 150 KiB."""
    img = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
    img.thumbnail((640, 360))
    for quality in (82, 68, 54):
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=quality, optimize=True)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        uri = f"data:image/jpeg;base64,{b64}"
        if len(uri.encode("utf-8")) < MAX_IMAGE_DATA_URI_BYTES:
            return uri
    return None


def run_geospatial_turn(prompt: str) -> Tuple[str, List[Dict[str, Any]], List[str]]:
    """Run one grounded Gemini + BigQuery turn and emit A2UI v0.9 Canvas messages."""
    project = os.environ.get("GOOGLE_CLOUD_PROJECT") or _project_id()
    session = TurnSession(
        billing_project=_project_id(),
        bq_client_factory=lambda p: bigquery.Client(project=p),
        storage_client_factory=lambda p: storage.Client(project=p),
        image_encoder=encode_jpeg_data_uri,
        query_job_config_factory=bigquery.QueryJobConfig,
        allowed_gcs_prefix=os.environ.get("ALLOWED_GCS_PREFIX", ""),
        max_bq_bytes=MAX_BQ_BYTES,
    )

    def list_datasets() -> Dict[str, Any]:
        """List BigQuery datasets in the configured billing project."""
        return session.list_datasets()

    def list_tables(dataset_id: str, project_id: Optional[str] = None) -> Dict[str, Any]:
        """List tables and views inside a BigQuery dataset."""
        return session.list_tables(dataset_id=dataset_id, project_id=project_id)

    def run_readonly_bq(sql: str) -> Dict[str, Any]:
        """Dry-run and execute a bounded read-only GoogleSQL query against BigQuery."""
        return session.run_readonly_bq(sql=sql)

    def fetch_svi_preview(image_ref: str) -> Dict[str, Any]:
        """Attach a Street View preview for an opaque img_ref_* token to the Canvas."""
        return session.fetch_svi_preview(image_ref=image_ref)

    client = genai.Client(vertexai=True, project=project, location="global")
    config = genai_types.GenerateContentConfig(
        system_instruction=_SYSTEM_PROMPT,
        tools=[list_datasets, list_tables, run_readonly_bq, fetch_svi_preview],
        thinking_config=_thinking_config(DEFAULT_MODEL),
        temperature=0.2,
    )
    response = client.models.generate_content(
        model=DEFAULT_MODEL,
        contents=prompt,
        config=config,
    )
    raw_text = response.text or "No response returned."
    return session.build_result(raw_text)


def _extract_user_text(message: Optional[Message]) -> str:
    if not message or not message.parts:
        return "List available geospatial datasets and summarize sample metrics."
    texts: List[str] = []
    for part in message.parts:
        root = getattr(part, "root", part)
        if isinstance(root, TextPart) and root.text:
            texts.append(root.text)
    return "\n".join(texts).strip() or "Summarize available geospatial datasets."


def _new_task(context: RequestContext) -> Task:
    message = context.message
    return Task(
        id=(context.task_id or (message.task_id if message else None) or str(uuid.uuid4())),
        context_id=(context.context_id or (message.context_id if message else None) or str(uuid.uuid4())),
        status=TaskStatus(state=TaskState.submitted),
        history=[message] if message else [],
    )


class ResilientRequestHandler(DefaultRequestHandler):
    """Rotate terminal or evicted taskIds while preserving conversation contextId."""

    async def _setup_message_execution(
        self,
        params: MessageSendParams,
        context: Optional[ServerCallContext] = None,
    ) -> Tuple[Any, ...]:
        msg = params.message
        if msg and msg.task_id:
            existing = await self.task_store.get(msg.task_id, context)
            if existing is None or existing.status.state in TERMINAL_TASK_STATES:
                preserved_cid = msg.context_id or (existing.context_id if existing else None)
                new_msg = msg.model_copy(update={"task_id": None, "context_id": preserved_cid})
                params = params.model_copy(update={"message": new_msg})
        return await super()._setup_message_execution(params, context)


class A2uiExtensionHeaderMiddleware:
    """Echo requested A2UI X-A2A-Extensions headers on HTTP/SSE responses."""

    def __init__(self, app_asgi: ASGIApp) -> None:
        self._app = app_asgi

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        requested = ",".join(
            v.decode("latin-1")
            for k, v in scope.get("headers", [])
            if k.decode("latin-1").lower() == "x-a2a-extensions"
        )
        a2ui_uris = sorted(
            {uri.strip() for uri in requested.split(",") if uri.strip().startswith(A2UI_EXTENSION_PREFIX)}
        )

        async def _send(message: Dict[str, Any]) -> None:
            if message["type"] == "http.response.start" and a2ui_uris:
                headers = [
                    (k, v)
                    for k, v in message.get("headers", [])
                    if k.decode("latin-1").lower() != "x-a2a-extensions"
                ]
                headers.append((b"x-a2a-extensions", ", ".join(a2ui_uris).encode("latin-1")))
                message = {**message, "headers": headers}
            await send(message)

        await self._app(scope, receive, _send)


class GeospatialStarterExecutor(AgentExecutor):
    """A2A AgentExecutor emitting chat narrative plus split-screen A2UI v0.9 Canvas."""

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        for uri in sorted(u for u in (context.requested_extensions or []) if u.startswith(A2UI_EXTENSION_PREFIX)):
            context.add_activated_extension(uri)

        task = context.current_task or _new_task(context)
        if not context.current_task:
            await event_queue.enqueue_event(task)
        task_id, context_id = task.id, task.context_id
        prompt = _extract_user_text(context.message)

        await event_queue.enqueue_event(
            TaskStatusUpdateEvent(
                task_id=task_id,
                context_id=context_id,
                final=False,
                status=TaskStatus(
                    state=TaskState.working,
                    message=Message(
                        message_id=uuid.uuid4().hex,
                        role=Role.agent,
                        context_id=context_id,
                        task_id=task_id,
                        parts=[Part(root=TextPart(text="Querying BigQuery Geospatial Insights..."))],
                    ),
                ),
            )
        )

        updater = TaskUpdater(event_queue, task_id, context_id)
        try:
            md_answer, a2ui_msgs, suggestions = await asyncio.to_thread(run_geospatial_turn, prompt)
            parts: List[Part] = [Part(root=TextPart(text=md_answer))]
            for msg_dict in a2ui_msgs:
                parts.append(
                    Part(
                        root=DataPart(
                            data=scrub_storage_uris(msg_dict),
                            metadata={"mimeType": A2UI_MIME_TYPE},
                        )
                    )
                )
            if suggestions:
                parts.append(
                    Part(
                        root=DataPart(
                            data={"recommendedQuestionsResponse": {"questions": suggestions}},
                            metadata={"mimeType": "application/json+suggestions"},
                        )
                    )
                )

            await event_queue.enqueue_event(
                TaskArtifactUpdateEvent(
                    task_id=task_id,
                    context_id=context_id,
                    last_chunk=True,
                    artifact=Artifact(
                        artifact_id=uuid.uuid4().hex,
                        parts=parts,
                        extensions=[A2UI_EXTENSION_URI_V09],
                    ),
                )
            )
            await updater.update_status(
                TaskState.completed,
                Message(
                    message_id=uuid.uuid4().hex,
                    role=Role.agent,
                    parts=[Part(root=TextPart(text=md_answer))],
                    context_id=context_id,
                    task_id=task_id,
                ),
                final=True,
            )
        except Exception as exc:
            err_msg = scrub_storage_uris(f"Request failed ({type(exc).__name__}): {str(exc)[:220]}")
            await updater.update_status(
                TaskState.failed,
                Message(
                    message_id=uuid.uuid4().hex,
                    role=Role.agent,
                    parts=[Part(root=TextPart(text=err_msg))],
                    context_id=context_id,
                    task_id=task_id,
                ),
                final=True,
            )

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        task_id = context.task_id or uuid.uuid4().hex
        context_id = context.context_id or uuid.uuid4().hex
        await event_queue.enqueue_event(
            TaskStatusUpdateEvent(
                task_id=task_id,
                context_id=context_id,
                final=True,
                status=TaskStatus(state=TaskState.canceled),
            )
        )


def create_app() -> FastAPI:
    """Create the FastAPI application exposing A2A routes and /healthz."""
    fastapi_app = FastAPI(title="Geospatial Insights A2A + A2UI Starter")

    @fastapi_app.get("/healthz")
    def healthz() -> Dict[str, str]:
        return {"status": "ok"}

    base_url = os.environ.get("PUBLIC_BASE_URL", "https://localhost:8080")
    card = AgentCard.model_validate(build_agent_card_dict(base_url))
    handler = ResilientRequestHandler(
        agent_executor=GeospatialStarterExecutor(),
        task_store=InMemoryTaskStore(),
    )
    a2a_starlette = A2AStarletteApplication(
        agent_card=card,
        http_handler=handler,
        max_content_length=25 * 1024 * 1024,
    ).build()
    for route in a2a_starlette.routes:
        fastapi_app.router.routes.append(route)
    fastapi_app.add_middleware(A2uiExtensionHeaderMiddleware)
    return fastapi_app


app = create_app()
