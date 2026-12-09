# Pattern 2: Multimodal ADK Agents on Agent Engine

Deploy an ADK agent on **Agent Engine** (GA runtime; Gemini Enterprise registration Preview) when workflows combine **BigQuery spatial queries** with **Gemini multimodal inspection of Street View imagery in Cloud Storage**, with no Cloud Run server to manage.

## 1. Choose Pattern 2 vs. Pattern 3

* **Pattern 2 (`AdkApp` on Agent Engine):** Best for inline annotated JPEG/PNG images (with lightbox zoom), clickable suggestion chips, and CSV/HTML downloads in Dedicated Custom Agent chat.
* **Pattern 3 (Split-Screen Canvas via A2A + A2UI `v0.9` on Cloud Run):** Best for split-screen `Canvas` layouts with native `GoogleMap`, `PlaceDetailsCompact`, `VegaChart`, and `<1s` photo pan/zoom.

## 2. Visuals, Suggestion Chips & File Downloads

* **Inline images:** Yield `Part(inline_data=Blob(mime_type="image/jpeg", data=jpeg_bytes))` inside `Event(content=Content(...))`. Rasterize SVGs to PNG/JPEG first, and avoid unallowlisted `![Alt](https://...)` markdown image URLs (blocked by default).
* **Suggestion chips:** Emit an `<a2a_datapart_json>` envelope inside `mime_type="text/plain"` `inline_data`:

```python
import json
from google.genai import types

payload = {
    "data": {"recommendedQuestionsResponse": {"questions": ["Inspect nearby corridors", "Compare hazard scores"]}},
    "metadata": {"mimeType": "application/json+suggestions"},
}
part = types.Part(
    inline_data=types.Blob(
        mime_type="text/plain",
        data=f"<a2a_datapart_json>{json.dumps(payload)}</a2a_datapart_json>".encode("utf-8"),
    )
)
```

* **Downloadable files:** Yielding `inline_data` with `text/csv` or `text/html` creates downloadable attachment cards in chat.

## 3. Five Production `AdkApp` Invariants & Deploy Snippet

1. **Strict `[thought, inlineData, finalText]` wire order:** Emit hero `inline_data` after thinking finishes and before non-thought final text, followed by charts and suggestion chips.
2. **Thread-safe visual store (`tool_context.invocation_id`):** ADK worker threads drop `ContextVar` values, and `threading.Lock` breaks `cloudpickle`. Key a bounded `OrderedDict` by `tool_context.invocation_id`.
3. **Turn 2+ history cleanup (32 MiB cap):** Strip historical model `inline_data` blobs and `data:image/...` strings before calling `super().streaming_agent_run_with_events`.
4. **Per-loop `genai.Client` cache:** Cache `google.genai.Client(vertexai=True, location="global")` in a `weakref.WeakKeyDictionary()` keyed by `asyncio.get_running_loop()` (`not loop.is_closed()`).
5. **Subscribed Service Account & Gemini config:** Pass a `service_account` with BigQuery + Cloud Storage imagery permissions to `agent_engines.create`, override `clone()`, and use `ThinkingConfig(thinking_level="LOW" | "MEDIUM" | "HIGH")` on `gemini-4-hydrogen` / `gemini-4-argon` (fall back to `gemini-3.5-flash` if Gemini 4 is not yet enabled on the target project):

```python
import os
import vertexai
from google.adk.agents import LlmAgent
from google.genai import types
from vertexai import agent_engines
from vertexai.preview.reasoning_engines import AdkApp

os.environ.setdefault("GOOGLE_CLOUD_PROJECT", "{PROJECT_ID}")
os.environ.setdefault("GOOGLE_CLOUD_LOCATION", "global")

root_agent = LlmAgent(
    name="geospatial_insights_agent",
    model="gemini-4-hydrogen",  # or gemini-4-argon; fallback: gemini-3.5-flash
    instruction="Analyze Geospatial Analytics datasets and never output raw gs:// URIs.",
    generate_content_config=types.GenerateContentConfig(
        thinking_config=types.ThinkingConfig(thinking_level="LOW")
    ),
)

class GeospatialAgentEngine(AdkApp):
    def clone(self):
        return GeospatialAgentEngine(agent=self._agent)

vertexai.init(project="{PROJECT_ID}", location="us-central1", staging_bucket="gs://{STAGING_BUCKET}")
remote_app = agent_engines.create(
    agent_engine=GeospatialAgentEngine(agent=root_agent),
    requirements=["google-adk", "google-genai", "google-cloud-aiplatform[agent_engines]"],
    service_account="{SUBSCRIBED_SA}@{PROJECT_ID}.iam.gserviceaccount.com",
    display_name="geospatial-insights-adk",
)
print(remote_app.resource_name)
```

*(Note: match Vertex AI `--region` such as `us-central1` or `europe-west4` to your GE app geography `us` / `eu`.)*

## 4. Scaffold, Validate & Register the Agent

Generate `adk_agent_registration.json` and `README_PATTERN2.txt`, replace `{REASONING_ENGINE_ID}` with the ID printed by `remote_app.resource_name`, validate, and register on Gemini Enterprise:

```bash
python3 scripts/generate_ge_scaffold.py \
  --pattern 2 --project "{PROJECT_ID}" --project-number "{PROJECT_NUMBER}" \
  --engine-id "{ENGINE_ID}" --region "us-central1" --out-dir /tmp/ge_pattern2

# Edit {REASONING_ENGINE_ID} in /tmp/ge_pattern2/adk_agent_registration.json, then validate:
python3 scripts/validate_ge_integration.py --check-adk-registration /tmp/ge_pattern2/adk_agent_registration.json

TOKEN="$(gcloud auth application-default print-access-token)"
# Global endpoint shown (use us-discoveryengine / eu-discoveryengine + locations/us|eu to match app region):
curl -sS -X POST \
  -H "Authorization: Bearer ${TOKEN}" \
  -H "Content-Type: application/json" \
  -H "X-Goog-User-Project: {PROJECT_ID}" \
  "https://discoveryengine.googleapis.com/v1alpha/projects/{PROJECT_ID}/locations/global/collections/default_collection/engines/{ENGINE_ID}/assistants/default_assistant/agents" \
  -d @/tmp/ge_pattern2/adk_agent_registration.json
```

To update an existing agent registration, `PATCH .../agents/{AGENT_ID}?updateMask=adkAgentDefinition,displayName,description`.

Copy `{AGENT_ID}` from the final path segment of `"name"` in the `POST` response and `{CID}` from Cloud Console / your Gemini Enterprise Web App URL, then open `https://business.gemini.google/home/cid/{CID}/r/agent/{AGENT_ID}/session/-` (or `https://vertexaisearch.cloud.google.com/home/cid/{CID}/r/agent/{AGENT_ID}/session/-`; the `/r/agent/{AGENT_ID}/session/-` suffix deep-links directly to your custom agent).
