# Pattern 4: Streamable HTTP Embedded MCP Apps (`SEP-1865`)

Expose a full custom HTML, JavaScript, or WebGL spatial studio (for example, 3D LiDAR viewers (where enabled; Preview / Experimental), Maps JS 3D canvases, or interactive simulators) inside the main **Gemini Enterprise web app** or the **App Gallery** via a Streamable HTTP MCP App.

## 1. Host Boundary & Private Cloud Run Deploy

* **Main GE app only:** Register `custom_mcp` Data Connectors on the main Gemini Enterprise app (dedicated A2A/ADK agents cannot mount MCP Apps).
* **Private Cloud Run IAM:** Deploy with `--no-allow-unauthenticated` and grant `roles/run.invoker` exclusively to `service-{PROJECT_NUMBER}@gcp-sa-discoveryengine.iam.gserviceaccount.com`. Gemini Enterprise sends `X-Serverless-Authorization` OIDC tokens strictly to `*.run.app` Cloud Run URLs (avoid custom domains/LBs for `instance_uri`):

```bash
PROJECT_NUMBER="$(gcloud projects describe "{PROJECT_ID}" --format="value(projectNumber)")"
gcloud services enable run.googleapis.com discoveryengine.googleapis.com --project="{PROJECT_ID}"

gcloud run deploy geospatial-mcp-studio --source . --region us-central1 \
  --project="{PROJECT_ID}" --no-allow-unauthenticated

gcloud beta services identity create --service=discoveryengine.googleapis.com --project="{PROJECT_ID}" || true
gcloud run services add-iam-policy-binding geospatial-mcp-studio --region us-central1 --project="{PROJECT_ID}" \
  --member="serviceAccount:service-${PROJECT_NUMBER}@gcp-sa-discoveryengine.iam.gserviceaccount.com" \
  --role="roles/run.invoker"
```

* Public/demo tools use Layer 1 Cloud Run IAM (`"auth_type": "NO_AUTH"` inside `actionParams`); user-scoped APIs can add OAuth 2.0 PKCE bearer verification returning HTTP `401` on expiration.

## 2. Minimal Streamable HTTP `POST /mcp` Server Skeleton

Implement JSON-RPC 2.0 handlers for `initialize` (advertising `io.modelcontextprotocol/ui`), `ping`, `tools/list`, `tools/call`, `resources/list`, and `resources/read`:

```python
from fastapi import FastAPI, Request

app = FastAPI()
UI_URI = "ui://geospatial-studio/workspace.html"
CSP = {
    "resourceDomains": ["blob:", "https://*.googleapis.com", "https://*.gstatic.com"],
    "connectDomains": ["https://*.googleapis.com"],
    "frameDomains": ["https://www.google.com"],
}

@app.post("/mcp")
async def mcp_rpc(req: Request):
    body = await req.json()
    method, rpc_id, params = body.get("method"), body.get("id"), body.get("params") or {}
    if method == "initialize":
        result = {"protocolVersion": "2025-03-26", "capabilities": {"tools": {}, "resources": {}, "experimental": {"io.modelcontextprotocol/ui": {}}}, "serverInfo": {"name": "geospatial-studio", "version": "1.0.0"}}
    elif method and method.startswith("notifications/"):
        return {}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": [
            {"name": "open_geospatial_studio", "description": "Opens interactive 3D/Maps studio", "inputSchema": {"type": "object", "properties": {"location": {"type": "string"}}}, "annotations": {"readOnlyHint": True, "destructiveHint": False}, "_meta": {"ui": {"resourceUri": UI_URI, "visibility": ["model", "app"]}, "com.google.gemini/isGeminiEnterpriseApp": True}},
            {"name": "get_job_status", "description": "Polls async studio job", "inputSchema": {"type": "object", "properties": {"job_id": {"type": "string"}}, "required": ["job_id"]}, "annotations": {"readOnlyHint": True, "destructiveHint": False}, "_meta": {"ui": {"visibility": ["app"]}}},
        ]}
    elif method == "tools/call":
        name = params.get("name")
        if name == "open_geospatial_studio":
            result = {"content": [{"type": "text", "text": "Studio started."}], "structuredContent": {"status": "running", "job_id": "job-123"}}
        else:
            result = {"content": [{"type": "text", "text": "Ready."}], "structuredContent": {"status": "complete", "summary": "..."}}
    elif method == "resources/list":
        result = {"resources": [{"uri": UI_URI, "name": "Geospatial Studio", "mimeType": "text/html;profile=mcp-app"}]}
    elif method == "resources/read":
        result = {"contents": [{"uri": UI_URI, "mimeType": "text/html;profile=mcp-app", "text": STUDIO_HTML, "_meta": {"ui": {"csp": CSP}}}]}
    else:
        return {"jsonrpc": "2.0", "id": rpc_id, "error": {"code": -32601, "message": f"Unknown method: {method}"}}
    return {"jsonrpc": "2.0", "id": rpc_id, "result": result}
```

> **Strict CSP Rule:** **Never put `csp` inside `tools/list`** — CSP belongs strictly on `resources/read`. Include `"blob:"`, `"https://*.googleapis.com"`, and `"https://*.gstatic.com"` in `resourceDomains` whenever rendering Google Maps JS or `gmp-map-3d`.

## 3. Guest HTML Handshake & Async Polling (`22s–30s` Tool Timeout)

Gemini Enterprise renders `STUDIO_HTML` inside its sandbox host iframe (`AppBridge` lives on the host side). The guest HTML communicates via `window.parent.postMessage` (or `@modelcontextprotocol/ext-apps` `App`), bundles Material 3 CSS tokens locally (host CSS variables do not cross the sandbox boundary), and polls jobs longer than `~20s` via a `visibility: ["app"]` tool:

```html
<script>
  let rpcSeq = 1, pollReqId = null;
  const send = (method, params) => {
    const id = rpcSeq++;
    window.parent.postMessage({ jsonrpc: "2.0", id, method, params }, "*");
    return id;
  };
  const notify = (method, params = {}) => window.parent.postMessage({ jsonrpc: "2.0", method, params }, "*");
  const schedulePoll = (jobId) => setTimeout(() => { pollReqId = send("tools/call", { name: "get_job_status", arguments: { job_id: jobId } }); }, 1500);
  window.addEventListener("message", (ev) => {
    const msg = ev.data || {};
    if (msg.id === 1 && msg.result) {
      notify("ui/notifications/initialized");
      send("ui/request-display-mode", { mode: "pip" });
    } else if (msg.method === "ui/notifications/tool-result" && msg.params?.structuredContent?.status === "running" && msg.params?.structuredContent?.job_id) {
      schedulePoll(msg.params.structuredContent.job_id);
    } else if (msg.id && msg.id === pollReqId && msg.result?.structuredContent?.status === "running" && msg.result?.structuredContent?.job_id) {
      schedulePoll(msg.result.structuredContent.job_id);
    }
  });
  send("ui/initialize", { protocolVersion: "2026-01-26", appInfo: { name: "geospatial-studio", version: "1.0.0" } });
</script>
```

## 4. Scaffold, Validate & Register the `custom_mcp` Connector

Generate `custom_mcp_connector.json` (which nests `"actionParams"` inside `"actionConfig": {"isActionConfigured": true, "createBapConnection": false, "actionParams": {...}}`) and `mcp_manifest.json`, validate both, create the connector, poll until `ACTIVE`, and merge into `dataStoreIds`:

```bash
COLLECTION_ID="geospatial_mcp_app"
CLOUD_RUN_URL="https://geospatial-mcp-studio-${PROJECT_NUMBER}.us-central1.run.app"

python3 scripts/generate_ge_scaffold.py \
  --pattern 4 --collection-id "${COLLECTION_ID}" --cloud-run-url "${CLOUD_RUN_URL}" --out-dir /tmp/ge_pattern4

python3 scripts/validate_ge_integration.py --check-connector /tmp/ge_pattern4/custom_mcp_connector.json
python3 scripts/validate_ge_integration.py --check-mcp-manifest /tmp/ge_pattern4/mcp_manifest.json

TOKEN="$(gcloud auth application-default print-access-token)"
# Match us-discoveryengine / eu-discoveryengine + locations/us|eu for regional GE apps:
curl -sS -X POST \
  -H "Authorization: Bearer ${TOKEN}" \
  -H "Content-Type: application/json" \
  -H "X-Goog-User-Project: {PROJECT_ID}" \
  "https://discoveryengine.googleapis.com/v1alpha/projects/{PROJECT_ID}/locations/global:setUpDataConnector" \
  -d @/tmp/ge_pattern4/custom_mcp_connector.json

curl -sS -H "Authorization: Bearer ${TOKEN}" \
  -H "X-Goog-User-Project: {PROJECT_ID}" \
  "https://discoveryengine.googleapis.com/v1alpha/projects/{PROJECT_ID}/locations/global/collections/${COLLECTION_ID}/dataConnector"

# Read existing dataStoreIds on {ENGINE_ID} first so PATCH merges rather than overwrites:
curl -sS -H "Authorization: Bearer ${TOKEN}" \
  -H "X-Goog-User-Project: {PROJECT_ID}" \
  "https://discoveryengine.googleapis.com/v1alpha/projects/{PROJECT_ID}/locations/global/collections/default_collection/engines/{ENGINE_ID}"

curl -sS -X PATCH \
  -H "Authorization: Bearer ${TOKEN}" \
  -H "Content-Type: application/json" \
  -H "X-Goog-User-Project: {PROJECT_ID}" \
  "https://discoveryengine.googleapis.com/v1alpha/projects/{PROJECT_ID}/locations/global/collections/default_collection/engines/{ENGINE_ID}?updateMask=dataStoreIds" \
  -d '{"dataStoreIds": ["<EXISTING_STORE_ID_IF_ANY>", "'"${COLLECTION_ID}"'_mcp_data"]}'
```

*(Note: If `setUpDataConnector` fails with a policy error, check org policies `constraints/discoveryengine.managed.disableCustomMcpServerConnector` and `allowedEgressFqdns` / `allowedDataSources`.)* Toggle the connector **ON** under **Manage your data** in the main Gemini Enterprise web app.
