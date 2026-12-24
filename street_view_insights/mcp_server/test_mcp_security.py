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

"""Unit tests for FastMCP v3 server security controls, dataset resolution, and tools."""

import asyncio
import importlib.util
import io
import json
import os
import sys
import types as pytypes
import unittest
from unittest.mock import MagicMock, patch

from PIL import Image

# Provide lightweight stubs only if fastmcp/starlette are not installed in the runner venv.
if importlib.util.find_spec("fastmcp") is None:
    fastmcp_mod = pytypes.ModuleType("fastmcp")

    class _StubFastMCP:
        def __init__(self, *args, **kwargs):
            pass

        def tool(self):
            def _dec(fn):
                return fn
            return _dec

        def http_app(self, *args, middleware=None, **kwargs):
            async def _inner(scope, receive, send):
                await send({"type": "http.response.start", "status": 200, "headers": []})
                await send({"type": "http.response.body", "body": b"ok"})

            app = _inner
            for mw in reversed(middleware or []):
                app = mw.cls(app, *mw.args, **mw.kwargs)
            return app

    fastmcp_mod.FastMCP = _StubFastMCP
    sys.modules["fastmcp"] = fastmcp_mod

if importlib.util.find_spec("starlette.middleware") is None:
    starlette_mod = sys.modules.setdefault("starlette", pytypes.ModuleType("starlette"))
    mw_mod = pytypes.ModuleType("starlette.middleware")

    class _StubMiddleware:
        def __init__(self, cls, *args, **kwargs):
            self.cls = cls
            self.args = args
            self.kwargs = kwargs

    mw_mod.Middleware = _StubMiddleware
    sys.modules["starlette.middleware"] = mw_mod

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import main as mcp_main  # noqa: E402


class McpSecurityTests(unittest.TestCase):
    def setUp(self):
        self.orig_prefix = mcp_main.ALLOWED_GCS_PREFIX
        self.orig_require_auth = mcp_main.REQUIRE_AUTH
        self.orig_service_url = mcp_main.MCP_SERVICE_URL
        mcp_main.ALLOWED_GCS_PREFIX = "gs://geoai_published_test__us/"
        mcp_main.REQUIRE_AUTH = True
        mcp_main.MCP_SERVICE_URL = "https://mcp-test.run.app"

    def tearDown(self):
        mcp_main.ALLOWED_GCS_PREFIX = self.orig_prefix
        mcp_main.REQUIRE_AUTH = self.orig_require_auth
        mcp_main.MCP_SERVICE_URL = self.orig_service_url

    def test_default_model_is_gemini_4_hydrogen(self):
        self.assertEqual(mcp_main.DEFAULT_MODEL, "gemini-4-hydrogen")
        model, prompt = mcp_main.validate_model_and_prompt("", "Inspect pole")
        self.assertEqual(model, "gemini-4-hydrogen")
        self.assertEqual(prompt, "Inspect pole")

    def test_rejects_unlisted_model_and_oversized_prompt(self):
        with self.assertRaises(ValueError):
            mcp_main.validate_model_and_prompt("projects/evil/endpoints/123", "ok")
        with self.assertRaises(ValueError):
            mcp_main.validate_model_and_prompt("gemini-4-hydrogen", "x" * 5000)

    def test_rejects_sqli_and_unlisted_dataset(self):
        with self.assertRaises(ValueError):
            mcp_main.validate_project_and_dataset(
                "valid-project-123",
                "imagery_insights___us` UNION ALL SELECT 1 --",
            )
        with self.assertRaises(ValueError):
            mcp_main.validate_project_and_dataset(
                "valid-project-123",
                "other_untrusted_dataset",
            )
        proj, ds = mcp_main.validate_project_and_dataset(
            "valid-project-123", "imagery_insights___us"
        )
        self.assertEqual((proj, ds), ("valid-project-123", "imagery_insights___us"))

    def test_resolve_and_validate_dataset_formats(self):
        self.assertEqual(
            mcp_main.resolve_and_validate_dataset(
                "valid-project-123", "imagery_insights___us"
            ),
            ("valid-project-123", "imagery_insights___us"),
        )
        self.assertEqual(
            mcp_main.resolve_and_validate_dataset(
                "default-project-1", "other-project-2.imagery_insights___us"
            ),
            ("other-project-2", "imagery_insights___us"),
        )
        self.assertEqual(
            mcp_main.resolve_and_validate_dataset(
                "default-project-1", "other-project-2:imagery_insights___eu"
            ),
            ("other-project-2", "imagery_insights___eu"),
        )
        with self.assertRaises(ValueError):
            mcp_main.resolve_and_validate_dataset(
                "valid-project-123",
                "imagery_insights___us.all_assets` WHERE 1=1 --",
            )
        with self.assertRaises(ValueError):
            mcp_main.resolve_and_validate_dataset(
                "valid-project-123", "a.b.imagery_insights___us"
            )

    def test_gcs_allowlist_blocks_confused_deputy(self):
        self.assertTrue(
            mcp_main.is_allowed_gcs_uri(
                "gs://geoai_published_test__us/snap/v0/obs1.jpg"
            )
        )
        self.assertFalse(
            mcp_main.is_allowed_gcs_uri("gs://private-secret-bucket/secret.jpg")
        )
        self.assertFalse(
            mcp_main.is_allowed_gcs_uri(
                "gs://geoai_published_test__us/../secret.jpg"
            )
        )
        self.assertFalse(
            mcp_main.is_allowed_gcs_uri("https://storage.googleapis.com/a/b.jpg")
        )
        with patch.object(mcp_main.storage, "Client") as mock_storage:
            with self.assertRaises(ValueError):
                mcp_main.download_image_bytes("gs://private-secret-bucket/secret.jpg")
            mock_storage.assert_not_called()

    def test_list_assets_blocks_sql_injection_before_bq_query(self):
        mock_bq = MagicMock()
        mock_bq.project = "valid-project-123"
        with patch.object(mcp_main, "_get_bq_client", return_value=mock_bq):
            out = json.loads(
                mcp_main.list_assets(
                    dataset_id="imagery_insights___us.all_assets` WHERE 1=1 --"
                )
            )
            self.assertIn("error", out)
            mock_bq.query.assert_not_called()

    def test_list_assets_supports_unqualified_and_qualified_datasets(self):
        mock_bq = MagicMock()
        mock_bq.project = "valid-project-123"
        mock_row = pytypes.SimpleNamespace(
            asset_id="asset-1",
            asset_type="UTILITY_POLE",
            location={"latitude": 37.42, "longitude": -122.08},
            detection_time="2026-08-01T00:00:00Z",
        )
        mock_bq.query.return_value.result.return_value = [mock_row]

        with patch.object(mcp_main, "_get_bq_client", return_value=mock_bq):
            out_short = json.loads(
                mcp_main.list_assets(dataset_id="imagery_insights___us")
            )
            self.assertEqual(len(out_short), 1)
            self.assertEqual(out_short[0]["asset_id"], "asset-1")
            self.assertIn(
                "`valid-project-123.imagery_insights___us.full_frame_assets_latest`",
                mock_bq.query.call_args.args[0],
            )

            out_qualified = json.loads(
                mcp_main.list_assets(
                    dataset_id="other-project-456.imagery_insights___eu"
                )
            )
            self.assertEqual(len(out_qualified), 1)
            self.assertIn(
                "`other-project-456.imagery_insights___eu.full_frame_assets_latest`",
                mock_bq.query.call_args.args[0],
            )

    def test_analyze_tools_handle_nullable_bbox_and_mocked_backends(self):
        buf = io.BytesIO()
        Image.new("RGB", (320, 200), color=(30, 120, 210)).save(buf, format="JPEG")
        sample_jpeg = buf.getvalue()

        mock_bq = MagicMock()
        mock_bq.project = "valid-project-123"
        obs_row = pytypes.SimpleNamespace(
            gcs_uri="gs://geoai_published_test__us/frame1.jpg",
            bbox={"xmin": 10, "ymin": 10, "xmax": 100, "ymax": 100, "lo": None, "hi": None},
            asset_type="UTILITY_POLE",
        )
        pano_row = pytypes.SimpleNamespace(
            gcs_uri="gs://geoai_published_test__us/pano1.jpg"
        )
        mock_genai = MagicMock()
        mock_genai.models.generate_content.return_value = pytypes.SimpleNamespace(
            text="Wooden utility pole."
        )

        with patch.object(mcp_main, "_get_bq_client", return_value=mock_bq), \
             patch.object(mcp_main, "download_image_bytes", return_value=sample_jpeg), \
             patch.object(mcp_main.genai, "Client", return_value=mock_genai):
            mock_bq.query.return_value.result.return_value = [obs_row]
            crop_out = json.loads(
                mcp_main.analyze_cropped_asset(
                    "valid-project-123.imagery_insights___us",
                    "obs-1",
                    "Inspect pole",
                )
            )
            self.assertEqual(crop_out["analysis_result"], "Wooden utility pole.")

            ctx_out = json.loads(
                mcp_main.analyze_full_frame_context(
                    "imagery_insights___us",
                    "obs-1",
                    "Check surroundings",
                )
            )
            self.assertEqual(ctx_out["analysis_result"], "Wooden utility pole.")

            mock_bq.query.return_value.result.return_value = [pano_row]
            pano_out = json.loads(
                mcp_main.analyze_panorama_perspective(
                    "imagery_insights___us",
                    "pano-1",
                    heading=45.0,
                    pitch=0.0,
                    prompt="Inspect scene",
                )
            )
            self.assertEqual(pano_out["analysis_result"], "Wooden utility pole.")

    def test_bearer_auth_middleware_enforces_oidc_audience_methods_and_headers(self):
        captured = []

        async def send(msg):
            captured.append(msg)

        async def receive():
            return {"type": "http.request", "body": b""}

        # Missing Authorization -> 401 + security headers
        asyncio.run(mcp_main.app({"type": "http", "headers": []}, receive, send))
        self.assertEqual(captured[0]["status"], 401)
        resp_headers = {k.lower(): v for k, v in captured[0]["headers"]}
        self.assertEqual(resp_headers.get(b"x-content-type-options"), b"nosniff")
        self.assertEqual(resp_headers.get(b"x-frame-options"), b"DENY")

        # Disallowed HTTP method (TRACE) -> 405
        captured.clear()
        asyncio.run(
            mcp_main.app(
                {"type": "http", "method": "TRACE", "headers": []}, receive, send
            )
        )
        self.assertEqual(captured[0]["status"], 405)

        # Wrong audience -> 403
        captured.clear()
        with patch.object(
            mcp_main.id_token,
            "verify_oauth2_token",
            return_value={
                "aud": "https://unrelated-app.example.com",
                "email": "user@example.com",
                "email_verified": True,
            },
        ):
            asyncio.run(
                mcp_main.app(
                    {
                        "type": "http",
                        "method": "POST",
                        "headers": [(b"authorization", b"Bearer valid-token")],
                    },
                    receive,
                    send,
                )
            )
        self.assertEqual(captured[0]["status"], 403)

        # Valid /mcp audience passes verify_oidc_bearer_header
        with patch.object(
            mcp_main.id_token,
            "verify_oauth2_token",
            return_value={
                "aud": "https://mcp-test.run.app/mcp",
                "email": "user@example.com",
                "email_verified": True,
            },
        ):
            self.assertIsNone(
                mcp_main.verify_oidc_bearer_header("Bearer valid-token")
            )

        # Explicit ALLOWED_TOKEN_AUDIENCES allows configured extra audience
        with patch.dict(
            os.environ,
            {"ALLOWED_TOKEN_AUDIENCES": "32555940559.apps.googleusercontent.com"},
        ), patch.object(
            mcp_main.id_token,
            "verify_oauth2_token",
            return_value={
                "aud": "32555940559.apps.googleusercontent.com",
                "email": "user@example.com",
                "email_verified": True,
            },
        ):
            self.assertIsNone(
                mcp_main.verify_oidc_bearer_header("Bearer valid-token")
            )

    def test_fastmcp_v3_http_and_sse_apps_and_in_memory_client(self):
        http_app = mcp_main.create_http_app("http")
        sse_app = mcp_main.create_http_app("sse")
        self.assertIsNotNone(http_app)
        self.assertIsNotNone(sse_app)
        with self.assertRaises(ValueError):
            mcp_main.create_http_app("invalid-transport")

        if importlib.util.find_spec("fastmcp") is not None:
            from fastmcp import Client

            mock_bq = MagicMock()
            mock_bq.project = "valid-project-123"
            mock_bq.query.return_value.result.return_value = []

            async def _exercise_client():
                async with Client(mcp_main.mcp) as client:
                    tools = await client.list_tools()
                    names = sorted(t.name for t in tools)
                    self.assertEqual(
                        names,
                        [
                            "analyze_cropped_asset",
                            "analyze_full_frame_context",
                            "analyze_panorama_perspective",
                            "get_asset_observations",
                            "list_assets",
                        ],
                    )
                    with patch.object(mcp_main, "_get_bq_client", return_value=mock_bq):
                        res = await client.call_tool(
                            "list_assets",
                            {"dataset_id": "imagery_insights___us", "limit": 5},
                        )
                        self.assertEqual(json.loads(res.content[0].text), [])

            asyncio.run(_exercise_client())


if __name__ == "__main__":
    unittest.main()
