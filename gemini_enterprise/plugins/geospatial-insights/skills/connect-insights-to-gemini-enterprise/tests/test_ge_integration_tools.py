#!/usr/bin/env python3
"""Stdlib unit tests for Geospatial Insights Gemini Enterprise scaffolding & validators."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
PLUGIN_ROOT = SKILL_ROOT.parents[1]
SCRIPTS_DIR = SKILL_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import generate_ge_scaffold as scaffold  # noqa: E402
import validate_ge_integration as validator  # noqa: E402


class TestPluginPackaging(unittest.TestCase):
    def test_strict_plugin_manifest_schema(self) -> None:
        manifest_path = PLUGIN_ROOT / "plugin.json"
        if not manifest_path.exists():
            # When running from .agents/skills/ standalone mirror, skip plugin manifest check.
            return
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(
            data.get("$schema"),
            "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json",
        )
        self.assertNotIn("displayName", data)
        self.assertNotIn("suggestedPrompts", data)
        self.assertFalse((PLUGIN_ROOT / ".bundle-manifest.json").exists())


class TestScaffoldsAndValidators(unittest.TestCase):
    def test_pattern1_custom_collection_and_sql_skill(self) -> None:
        files = scaffold.build_tier1_files(
            project="demo-proj",
            collection_id="custom_geo_bq",
            project_number="99887766",
            engine_id="eng-123",
            region_location="us",
        )
        connector = json.loads(files["bigquery_connector.json"])
        self.assertEqual(connector["collectionId"], "custom_geo_bq")
        self.assertEqual(validator.validate_connector(connector), [])
        self.assertEqual(
            validator.validate_sql_skill(files["geospatial-insights-bigquery/SKILL.md"]),
            [],
        )
        self.assertIn("full_frame_observations_latest", files["geospatial-insights-bigquery/SKILL.md"])
        self.assertIn("custom_geo_bq_table", files["README_PATTERN1.txt"])
        self.assertIn("us-discoveryengine.googleapis.com", files["README_PATTERN1.txt"])

    def test_pattern2_adk_registration_clean(self) -> None:
        files = scaffold.build_tier2_files(
            project="demo-proj",
            project_number="99887766",
            engine_id="eng-123",
            region="europe-west4",
            ge_location="eu",
        )
        reg = json.loads(files["adk_agent_registration.json"])
        self.assertEqual(validator.validate_adk_registration(reg), [])
        self.assertIn("europe-west4", reg["adkAgentDefinition"]["provisionedReasoningEngine"]["reasoningEngine"])
        self.assertIn("eu-discoveryengine.googleapis.com", files["README_PATTERN2.txt"])
        self.assertNotIn("toolSettings", reg["adkAgentDefinition"])
        self.assertNotIn("authorizationConfig", reg)

    def test_pattern3_agent_card_and_a2ui_v09(self) -> None:
        files = scaffold.build_tier3_files("https://studio.example.run.app")
        card = json.loads(files["agent_card.json"])
        surface = json.loads(files["sample_a2ui_surface.json"])
        self.assertEqual(validator.validate_agent_card(card), [])
        self.assertEqual(validator.validate_a2ui_payload(surface), [])
        self.assertGreater(len(card["skills"]), 0)

    def test_pattern4_custom_collection_and_mcp_manifest(self) -> None:
        files = scaffold.build_tier4_files(
            cloud_run_url="https://mcp.example.run.app",
            collection_id="my_custom_mcp",
        )
        connector = json.loads(files["custom_mcp_connector.json"])
        manifest = json.loads(files["mcp_manifest.json"])
        self.assertEqual(connector["collectionId"], "my_custom_mcp")
        self.assertEqual(validator.validate_connector(connector), [])
        self.assertEqual(validator.validate_mcp_manifest(manifest), [])

    def test_validator_catches_regressions(self) -> None:
        bad_card = {"name": "x", "url": "http://insecure", "skills": []}
        self.assertTrue(len(validator.validate_agent_card(bad_card)) >= 4)

        bad_adk = {
            "displayName": "x",
            "adkAgentDefinition": {"toolSettings": {}, "provisionedReasoningEngine": {"reasoningEngine": "bad"}},
            "authorizationConfig": {},
        }
        self.assertTrue(len(validator.validate_adk_registration(bad_adk)) >= 4)

        bad_a2ui = {
            "parts": [
                {
                    "kind": "data",
                    "metadata": {"mimeType": "application/json+a2ui"},
                    "data": {
                        "updateComponents": {
                            "surfaceId": "s",
                            "components": [
                                {"id": "g", "component": "GoogleMap", "routes": []},
                                {"id": "t", "component": "MaterialText", "usageHint": "giantTitle"},
                            ],
                        }
                    },
                },
                {
                    "kind": "data",
                    "metadata": {"mimeType": "application/json+a2ui"},
                    "data": {
                        "version": "v0.9",
                        "updateDataModel": {
                            "surfaceId": "s",
                            "path": "/charts/spec",
                            "value": {"$schema": "https://vega.github.io/schema/vega-lite/v5.json", "background": "#FFFFFF"},
                        },
                    },
                },
            ]
        }
        errs = validator.validate_a2ui_payload(bad_a2ui)
        self.assertTrue(any("v0.9" in e for e in errs))
        self.assertTrue(any("createSurface" in e for e in errs))
        self.assertTrue(any("routes" in e for e in errs))
        self.assertTrue(any("usageHint" in e for e in errs))
        self.assertTrue(any("background" in e for e in errs))

    def test_cli_generation_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for pattern, fn_check in [
                (1, lambda d: validator.validate_connector(json.loads((d / "bigquery_connector.json").read_text()))),
                (2, lambda d: validator.validate_adk_registration(json.loads((d / "adk_agent_registration.json").read_text()))),
                (3, lambda d: validator.validate_a2ui_payload(json.loads((d / "sample_a2ui_surface.json").read_text()))),
                (4, lambda d: validator.validate_mcp_manifest(json.loads((d / "mcp_manifest.json").read_text()))),
            ]:
                out = Path(tmp) / f"p{pattern}"
                out.mkdir()
                if pattern == 1:
                    files = scaffold.build_tier1_files("p", "cid1", "11", "eng")
                elif pattern == 2:
                    files = scaffold.build_tier2_files("p", "11", "eng")
                elif pattern == 3:
                    files = scaffold.build_tier3_files("https://svc.run.app")
                else:
                    files = scaffold.build_tier4_files("https://svc.run.app", "cid4")
                for rel, body in files.items():
                    t = out / rel
                    t.parent.mkdir(parents=True, exist_ok=True)
                    t.write_text(body, encoding="utf-8")
                self.assertEqual(fn_check(out), [])


if __name__ == "__main__":
    unittest.main()
