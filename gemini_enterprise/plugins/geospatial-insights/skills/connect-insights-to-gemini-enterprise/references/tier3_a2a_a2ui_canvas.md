# Pattern 3: Split-Screen Spatial Studios with A2A + A2UI v0.9

Build a **Dedicated Custom Agent** on Cloud Run that pairs concise narrative answers in the left chat pane with an auto-opening **right-hand `Canvas`** rendering native Google Maps, Place cards, charts, and fast Street View frames.

## 1. Hosting & Registration

* Deploy an A2A JSON-RPC server (such as `A2AStarletteApplication` on FastAPI) on **private Cloud Run** (`--no-allow-unauthenticated`).
* Grant `roles/run.invoker` exclusively to `service-{PROJECT_NUMBER}@gcp-sa-discoveryengine.iam.gserviceaccount.com`.
* Declare `"application/json+a2ui"` output mode and extension `https://a2ui.org/a2a-extension/a2ui/v0.9` in your `AgentCard`.
* Register via `POST https://discoveryengine.googleapis.com/v1alpha/projects/{PROJECT_ID}/locations/global/collections/default_collection/engines/{ENGINE_ID}/assistants/default_assistant/agents` with `"a2aAgentDefinition": {"jsonAgentCard": card_json_str}`. *(Note: `assistants/default_assistant` is the literal Discovery Engine REST collection segment.)*

## 2. Native `Canvas` & Maps Components

Use catalog `https://www.gstatic.com/vertexaisearch/a2ui/v0_9/gemini_enterprise_composite_catalog.json`:

* **`Canvas`:** Set `"autoOpen": true`, `"cardTitle"` **<= 20 chars**, `"cardDescription"`, and `"cardIcon": "map"`. Wrap `Canvas.children` in one `MaterialColumn` (`"justify": "start"`) so short tabs stay compact.
* **`GoogleMap`:** Configure `center`, `zoom`, `mode: "roadmap" | "satellite"`, `tilt`, `anchorMarker`, and `markers`. **Omit `routes`** to avoid blank 3D renders.
* **`PlaceDetailsCompact`:** Pass verified Place IDs (`ChIJ...`).
* **`VegaChart`:** Bind `spec` to a data-model path (`"spec": {"path": "/charts/corridorSpec"}`) updated via `updateDataModel` (inline objects fail validation), and omit hardcoded `"background"` colors so dark mode works cleanly.
* **Sub-second Street View Pan/Zoom:** Fetch `640x360` Street View Static API frames server-side into `MaterialImage`, wire `MaterialButton` `a2ui_action` controls (`Pan -45°`, `Pan +45°`, `Zoom +`, `Reset`), and pair with a `MaterialCard(href)` Maps link.

## 3. Payload & Contrast Guardrails

1. **Keep every `DataPart` strictly under `256 KiB` (`262,144` bytes):** `DataPart`s `>= 256 KiB` break session history reopen and `>= 1 MiB` (`1,048,576` bytes) drop during streaming. Keep `updateComponents < 50 KiB` and emit each base64 `MaterialImage` in its own `updateDataModel` `DataPart` `< 200 KiB`.
2. **Use `var(--mat-sys-*)` & `light-dark(...)`:** Never hardcode `#FFFFFF`, `#F8F9FA`, `#1F1F1F`, `#E8F0FE`, or `"white"` in `Material*` `style` objects.
3. **Prefer native widgets over `IFrameUrl` / `IFrameSrcdoc`:** Avoid gated iframe widgets unless domain-allowlisted.
4. **Zero-URI hygiene:** Scrub any `gs://` storage URIs before yielding parts (skipping base64 `data:image/` strings).
