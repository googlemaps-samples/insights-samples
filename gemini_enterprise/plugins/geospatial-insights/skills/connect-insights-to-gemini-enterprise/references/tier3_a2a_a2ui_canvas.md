# Pattern 3: Split-Screen Spatial Studios with A2A + A2UI v0.9

Build a **Dedicated Custom Agent** on Cloud Run that pairs concise narrative answers in the left chat pane with an auto-opening **right-hand `Canvas`** rendering native Google Maps, Place cards, charts, and fast Street View frames.

## 1. Private Cloud Run Hosting & A2A Discovery

* Deploy an A2A JSON-RPC server (`A2AStarletteApplication` from `a2a-sdk[http-server]>=0.3.22,<1.0` on FastAPI/Uvicorn) on **private Cloud Run** (`--no-allow-unauthenticated`).
* Grant `roles/run.invoker` exclusively to the Discovery Engine service agent (`service-{PROJECT_NUMBER}@gcp-sa-discoveryengine.iam.gserviceaccount.com`):

```bash
PROJECT_NUMBER="$(gcloud projects describe "{PROJECT_ID}" --format="value(projectNumber)")"
gcloud services enable run.googleapis.com discoveryengine.googleapis.com --project="{PROJECT_ID}"

gcloud run deploy geospatial-studio --source . --region us-central1 \
  --project="{PROJECT_ID}" --no-allow-unauthenticated

gcloud beta services identity create --service=discoveryengine.googleapis.com --project="{PROJECT_ID}" || true
gcloud run services add-iam-policy-binding geospatial-studio --region us-central1 --project="{PROJECT_ID}" \
  --member="serviceAccount:service-${PROJECT_NUMBER}@gcp-sa-discoveryengine.iam.gserviceaccount.com" \
  --role="roles/run.invoker"
```

* Serve the agent card on `GET /.well-known/agent-card.json` (or `/a2a/<agent>/.well-known/agent-card.json` with `adk api_server --a2a`), while setting `"url": "https://{CLOUD_RUN_HOST}/"` (the JSON-RPC `POST` root) and declaring `"skills"`, `"application/json+a2ui"`, and `"https://a2ui.org/a2a-extension/a2ui/v0.9"` in `agent_card.json`.

## 2. Minimal A2UI v0.9 + A2A Executor Skeleton

Always emit A2UI `v0.9` envelopes with `"version": "v0.9"` (`createSurface` **first**, then `updateComponents`, then `updateDataModel`), wrapped inside an A2A `DataPart` (`metadata.mimeType = "application/json+a2ui"`) paired with a non-empty `TextPart`:

```python
from a2a.server.agent_execution import AgentExecutor
from a2a.server.apps import A2AStarletteApplication
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import DataPart, Message, Role, TaskState, TaskStatus, TaskStatusUpdateEvent, TextPart

CATALOG = "https://www.gstatic.com/vertexaisearch/a2ui/v0_9/gemini_enterprise_composite_catalog.json"

class StudioExecutor(AgentExecutor):
    async def execute(self, context, event_queue):
        a2ui_messages = [
            {"version": "v0.9", "createSurface": {"surfaceId": "geospatial_studio", "catalogId": CATALOG}},
            {"version": "v0.9", "updateComponents": {"surfaceId": "geospatial_studio", "components": [...]}},
            {"version": "v0.9", "updateDataModel": {"surfaceId": "geospatial_studio", "path": "/charts/corridorSpec", "value": {...}}},
        ]
        parts = [DataPart(data=msg, metadata={"mimeType": "application/json+a2ui"}) for msg in a2ui_messages]
        parts.append(TextPart(text="Opened the interactive Corridor Studio map and chart."))
        await event_queue.enqueue_event(TaskStatusUpdateEvent(
            task_id=context.task_id, context_id=context.context_id, final=True,
            status=TaskStatus(state=TaskState.completed, message=Message(role=Role.agent, parts=parts, message_id="msg-1")),
        ))

# Wire with A2AStarletteApplication(agent_card=card, http_handler=DefaultRequestHandler(StudioExecutor(), InMemoryTaskStore())).build()
# Rotate taskId per terminal completed turn and enable X-A2A-Extensions headers on SSE responses.
```

Component rules:
* **`Canvas`:** Set `"autoOpen": true`, `"cardTitle"` **<= 20 chars**, `"cardDescription"`, and `"cardIcon": "map"`. Wrap `Canvas.children` in one `MaterialColumn` (`"justify": "start"`).
* **`GoogleMap`:** Configure `center`, `zoom`, `mode: "roadmap" | "satellite"`, `tilt`, `anchorMarker`, and `markers`. **Omit `routes`** to avoid blank 3D renders.
* **`PlaceDetailsCompact`:** Pass verified Place IDs (`ChIJ...`).
* **`VegaChart`:** Bind `spec` to a data-model path (`"spec": {"path": "/charts/corridorSpec"}`) populated by `updateDataModel` (inline objects fail validation), and omit hardcoded `"background"` colors so dark mode works cleanly.
* **Sub-second Street View Pan/Zoom:** Fetch `640x360` Street View Static API frames server-side into `MaterialImage`, wire `MaterialButton` `a2ui_action` controls (`Pan -45°`, `Pan +45°`, `Zoom +`, `Reset`), and pair with a `MaterialCard(href)` Maps link.

## 3. Payload & Contrast Guardrails

1. **Keep every `DataPart` strictly under `256 KiB` (`262,144` bytes):** `DataPart`s `>= 256 KiB` break session history reopen and `>= 1 MiB` (`1,048,576` bytes) drop during streaming. Keep `updateComponents < 50 KiB` and emit each base64 `MaterialImage` in its own `updateDataModel` `DataPart` `< 200 KiB`.
2. **Use `var(--mat-sys-*)` & `light-dark(...)`:** Never hardcode `#FFFFFF`, `#F8F9FA`, `#1F1F1F`, `#E8F0FE`, or `"white"` in `Material*` `style` objects.
3. **Prefer native widgets over `IFrameUrl` / `IFrameSrcdoc`:** Avoid gated iframe widgets unless domain-allowlisted.
4. **Zero-URI hygiene:** Scrub any `gs://` storage URIs before yielding parts (skipping base64 `data:image/` strings).

## 4. Scaffold, Validate & Register on Gemini Enterprise

```bash
CLOUD_RUN_URL="https://geospatial-studio-${PROJECT_NUMBER}.us-central1.run.app"
python3 scripts/generate_ge_scaffold.py --pattern 3 --cloud-run-url "${CLOUD_RUN_URL}" --out-dir /tmp/ge_pattern3

python3 scripts/validate_ge_integration.py --check-agent-card /tmp/ge_pattern3/agent_card.json
python3 scripts/validate_ge_integration.py --check-a2ui /tmp/ge_pattern3/sample_a2ui_surface.json

TOKEN="$(gcloud auth application-default print-access-token)"
# Serialize agent_card.json cleanly into a2aAgentDefinition.jsonAgentCard:
python3 - <<'PY' | curl -sS -X POST \
  -H "Authorization: Bearer ${TOKEN}" \
  -H "Content-Type: application/json" \
  -H "X-Goog-User-Project: {PROJECT_ID}" \
  "https://discoveryengine.googleapis.com/v1alpha/projects/{PROJECT_ID}/locations/global/collections/default_collection/engines/{ENGINE_ID}/assistants/default_assistant/agents" \
  -d @-
import json
card = open("/tmp/ge_pattern3/agent_card.json").read()
print(json.dumps({
    "displayName": "Geospatial Insights Canvas Studio",
    "description": "Split-screen A2A + A2UI v0.9 Geospatial Studio",
    "a2aAgentDefinition": {"jsonAgentCard": card},
    "sharingConfig": {"scope": "ALL_USERS"},
}))
PY
```

*(Note: `assistants/default_assistant` is the literal Discovery Engine REST collection segment; match `us-discoveryengine` / `eu-discoveryengine` + `locations/us|eu` for regional apps.)* Copy `{AGENT_ID}` from the returned `"name"` field and launch `https://business.gemini.google/home/cid/{CID}/r/agent/{AGENT_ID}/session/-`.
