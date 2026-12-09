# Pattern 2: Multimodal ADK Agents on Agent Engine

Deploy an ADK agent on **Agent Engine** (GA runtime; GE registration Preview) when workflows combine **BigQuery spatial queries** with **Gemini multimodal inspection of Street View imagery in Cloud Storage**, with no Cloud Run server to manage.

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

## 3. Five Production `AdkApp` Invariants

1. **Strict `[thought, inlineData, finalText]` wire order:** Emit hero `inline_data` after thinking finishes and before non-thought final text, followed by charts and suggestion chips.
2. **Thread-safe visual store (`tool_context.invocation_id`):** ADK worker threads drop `ContextVar` values, and `threading.Lock` breaks `cloudpickle`. Key a bounded `OrderedDict` by `tool_context.invocation_id`.
3. **Turn 2+ history cleanup (32 MiB cap):** Strip historical model `inline_data` blobs and `data:image/...` strings before calling `super().streaming_agent_run_with_events`.
4. **Per-loop `genai.Client` cache:** Cache `google.genai.Client(vertexai=True, location="global")` in a `weakref.WeakKeyDictionary()` keyed by `asyncio.get_running_loop()` (`not loop.is_closed()`).
5. **Subscribed Service Account & Gemini config:** Pass a `service_account` with BigQuery + Cloud Storage imagery permissions to `agent_engines.create/update`, and use `ThinkingConfig(thinking_level="LOW" | "MEDIUM" | "HIGH")` on `gemini-4-hydrogen` / `gemini-4-argon` (never `thinking_budget`; fall back to `gemini-3.5-flash` if Gemini 4 is not yet enabled on the target project).

## 4. Registering the Agent

Register with `"adkAgentDefinition": {"provisionedReasoningEngine": {"reasoningEngine": "{REASONING_ENGINE_RESOURCE}"}}`, `"sharingConfig": {"scope": "ALL_USERS"}`, and `"agentInvocationSpec": {"invocationMode": "AUTOMATIC"}`.

After registering, copy `{CID}` and `{AGENT_ID}` from Cloud Console or your Gemini Enterprise Web App URL and open:
`https://business.gemini.google/home/cid/{CID}/r/agent/{AGENT_ID}/session/-`.
