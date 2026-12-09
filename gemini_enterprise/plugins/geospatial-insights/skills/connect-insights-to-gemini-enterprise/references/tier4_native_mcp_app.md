# Pattern 4: Streamable HTTP Embedded MCP Apps (`SEP-1865`)

Expose a full custom HTML, JavaScript, or WebGL spatial studio (for example, 3D LiDAR viewers (where enabled; Preview / Experimental), Maps JS 3D canvases, or interactive simulators) inside **Gemini Enterprise Chat** or the **App Gallery** via a Streamable HTTP MCP App.

## 1. Host Boundary & Transport

* **Gemini Enterprise Chat only:** Register `custom_mcp` Data Connectors on Gemini Enterprise Chat (Custom A2A/ADK agents cannot mount MCP Apps).
* **Streamable HTTP (`POST /mcp`):** Implement JSON-RPC 2.0 handlers for `initialize`, `ping`, `tools/list`, `tools/call`, `resources/list`, and `resources/read`.

## 2. SEP-1865 UI Metadata & CSP

1. **`tools/list` metadata:**
   * Attach `"_meta": {"ui": {"resourceUri": "ui://{app-name}/workspace.html", "visibility": ["model", "app"]}}` (plus optional `"com.google.gemini/isGeminiEnterpriseApp": true` for Gallery launch).
   * Add `"annotations": {"readOnlyHint": true, "destructiveHint": false}` on read-only spatial tools to prevent unnecessary confirmation prompts.
   * Set `"visibility": ["app"]` on background polling tools called only by the guest UI.
   * **Never put `csp` inside `tools/list`** — CSP belongs strictly on `resources/read`.
2. **`resources/read` metadata & CSP:**
   * Return `"mimeType": "text/html;profile=mcp-app"` with `_meta.ui.csp`:

```json
{
  "uri": "ui://geospatial-studio/workspace.html",
  "mimeType": "text/html;profile=mcp-app",
  "text": "<!doctype html>...",
  "_meta": {
    "ui": {
      "csp": {
        "resourceDomains": ["blob:", "https://*.googleapis.com", "https://*.gstatic.com"],
        "connectDomains": ["https://*.googleapis.com"],
        "frameDomains": ["https://www.google.com"]
      }
    }
  }
}
```

* **Maps JS WebGL requirement:** Include `"blob:"`, `"https://*.googleapis.com"`, and `"https://*.gstatic.com"` in `resourceDomains` whenever rendering Google Maps JS or `gmp-map-3d`.

## 3. Private Cloud Run, `AppBridge` & Async Polling

1. **Two-layer authentication:** Deploy Cloud Run with `--no-allow-unauthenticated` and grant `roles/run.invoker` only to `service-{PROJECT_NUMBER}@gcp-sa-discoveryengine.iam.gserviceaccount.com`. Public/demo tools can use `"auth_type": "NO_AUTH"` (Layer 1 IAM only); user-scoped APIs can add OAuth 2.0 PKCE bearer verification returning HTTP `401` on expiration.
2. **Client `AppBridge` handshake:** Emit `ui/initialize` and `ui/notifications/initialized` immediately over `window.parent.postMessage`, send `ui/request-display-mode` (`{"mode": "pip"}`) to expand into the right-hand PiP panel, and bundle Material 3 CSS tokens inside your HTML (host CSS variables do not cross the sandbox iframe).
3. **Tool deadline & async polling:** Return `"status": "running"` + a `job_id` within `22s`–`30s` (ideally `<2s`) for heavy 3D LiDAR or Street View inference and poll via a `visibility: ["app"]` tool.

## 4. Registering the `custom_mcp` Connector

`POST .../locations/global:setUpDataConnector` with `"dataSource": "custom_mcp"`, `"dataSourceVersion": 1`, `"entities": [{"entityName": "mcp_data"}]`, `"connectorModes": ["ACTIONS"]`, `"actionParams": {"auth_type": "NO_AUTH", "instance_uri": "{CLOUD_RUN_URL}/mcp", "mcp_server_source": "BYO_MCP", "tool_list": "open_geospatial_studio get_job_status"}`, then attach `{COLLECTION_ID}_mcp_data` to `dataStoreIds` and toggle **ON** under **Manage your data** in Gemini Enterprise Chat.
