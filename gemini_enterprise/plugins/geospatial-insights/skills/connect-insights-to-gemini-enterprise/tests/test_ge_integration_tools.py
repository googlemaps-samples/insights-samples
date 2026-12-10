#!/usr/bin/env python3
"""Stdlib unit, parity, schema, and public hygiene tests for Geospatial Insights GE skill."""

from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]


def _resolve_ge_root() -> Path | None:
    if len(SKILL_ROOT.parents) >= 4 and SKILL_ROOT.parents[1].name == "geospatial-insights":
        return SKILL_ROOT.parents[3]
    if len(SKILL_ROOT.parents) >= 3 and SKILL_ROOT.parents[1].name == ".agents":
        return SKILL_ROOT.parents[2]
    return None


GE_ROOT = _resolve_ge_root()
SCRIPTS_DIR = SKILL_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import generate_ge_scaffold as scaffold  # noqa: E402
import validate_ge_integration as validator  # noqa: E402


class TestPluginPackagingAndHygiene(unittest.TestCase):
    def test_skill_folder_matches_frontmatter_name(self) -> None:
        skill_md = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        m = re.search(r"^name:\s*(.+)$", skill_md, flags=re.MULTILINE)
        self.assertIsNotNone(m)
        self.assertEqual(SKILL_ROOT.name, m.group(1).strip().strip("\"'"))

    def test_strict_plugin_manifest_schema(self) -> None:
        if GE_ROOT is None:
            self.skipTest("Standalone skill install outside gemini_enterprise repository tree")
        plugin_root = GE_ROOT / "plugins" / "geospatial-insights"
        data = json.loads((plugin_root / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(
            data.get("$schema"),
            "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json",
        )
        self.assertNotIn("displayName", data)
        self.assertNotIn("suggestedPrompts", data)
        self.assertFalse((plugin_root / ".bundle-manifest.json").exists())
        self.assertFalse((plugin_root / (".cl" + "aude-plugin")).exists())
        self.assertFalse((plugin_root / (".co" + "dex-plugin")).exists())

    def test_agents_mirror_parity(self) -> None:
        if GE_ROOT is None:
            self.skipTest("Standalone skill install outside gemini_enterprise repository tree")
        plugin_root = GE_ROOT / "plugins" / "geospatial-insights" / "skills" / SKILL_ROOT.name
        mirror_root = GE_ROOT / ".agents" / "skills" / SKILL_ROOT.name
        self.assertTrue(plugin_root.is_dir())
        self.assertTrue(mirror_root.is_dir())
        self.assertFalse(mirror_root.is_symlink())
        src_files = sorted(
            p.relative_to(plugin_root)
            for p in plugin_root.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts and ".pytest_cache" not in p.parts
        )
        dst_files = sorted(
            p.relative_to(mirror_root)
            for p in mirror_root.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts and ".pytest_cache" not in p.parts
        )
        self.assertEqual(src_files, dst_files)
        for rel in src_files:
            self.assertEqual(
                (plugin_root / rel).read_bytes(),
                (mirror_root / rel).read_bytes(),
                f"Mirror drift on {rel}",
            )

    def test_public_leak_hygiene(self) -> None:
        shortlink_patterns = [
            re.compile(r"\b" + "go" + r"/[A-Za-z0-9_-]+"),
            re.compile(r"\b" + "b" + r"/\d+"),
            re.compile(r"\b" + "cl" + r"/\d+"),
        ]
        forbidden = [
            "Default " + "Assistant",
            "bigquery_" + "geospatial_mcp",
            "commercial_" + "insurance",
            "insights-agents-" + "access-control",
            "google" + "3",
            "." + "gcl",
            "Dol" + "phin",
            "So" + "bi",
            "ucs-widget." + "corp",
            "GE" + "fG",
            "imagery-insights-" + "sandbox",
            "7696025" + "82640",
            "ea4c" + "8c25",
            "525260932" + "848042144",
            "sarthak" + "gy",
            "depot.code." + "corp",
            "Co" + "pilot",
            "Gemini " + "Vision",
            "zero " + "code",
            "zero-" + "code",
            "no-" + "code",
            "no " + "code",
            "without writing " + "code",
            "gemini enterprise " + "chat",
            "ge " + "host",
            "cl" + "aude",
            "co" + "dex",
            "open" + "ai",
            "coding " + "assistant",
            "coding-" + "assistant",
        ]
        scan_root = GE_ROOT if (GE_ROOT is not None and (GE_ROOT / "README.md").is_file()) else SKILL_ROOT
        for path in scan_root.rglob("*"):
            if not path.is_file() or "__pycache__" in path.parts or ".pytest_cache" in path.parts:
                continue
            content = path.read_text(encoding="utf-8")
            for pat in shortlink_patterns:
                m = pat.search(content)
                self.assertIsNone(m, f"Forbidden shortlink found in {path}")
            for term in forbidden:
                self.assertNotIn(
                    term.lower(),
                    content.lower(),
                    f"Forbidden internal/banned term {term!r} found in {path}",
                )


class TestScaffoldsAndValidators(unittest.TestCase):
    def test_pattern1_bigquery_mcp_v2_and_sql_skill(self) -> None:
        files = scaffold.build_tier1_files(
            project="demo-proj",
            collection_id="custom_geo_bq",
            project_number="99887766",
            engine_id="eng-123",
            region_location="us",
        )
        connector = json.loads(files["bigquery_connector.json"])
        dc = connector["dataConnector"]
        self.assertEqual(connector["collectionId"], "custom_geo_bq")
        self.assertEqual(dc["entities"], [{"entityName": "table"}])
        self.assertIn("execute_sql_readonly", dc["bapConfig"]["enabledActions"])
        self.assertEqual(validator.validate_connector(connector), [])
        self.assertEqual(
            validator.validate_sql_skill(files["geospatial-insights-bigquery/SKILL.md"]),
            [],
        )
        self.assertIn("places_insights___us___sample", files["geospatial-insights-bigquery/SKILL.md"])
        self.assertIn("capture_location.latitude", files["geospatial-insights-bigquery/SKILL.md"])
        self.assertIn("nullable `STRING`", files["geospatial-insights-bigquery/SKILL.md"])
        self.assertIn("Skills -> Add -> Upload", files["README_PATTERN1.txt"])
        self.assertIn("/dataConnector", files["README_PATTERN1.txt"])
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
        self.assertEqual(card.get("protocolVersion"), "0.3.0")
        self.assertEqual(card.get("preferredTransport"), "JSONRPC")
        self.assertEqual(validator.validate_agent_card(card), [])
        self.assertEqual(validator.validate_a2ui_payload(surface), [])
        self.assertGreater(len(card["skills"]), 0)

    def test_pattern4_custom_mcp_and_sep1865_manifest(self) -> None:
        files = scaffold.build_tier4_files(
            cloud_run_url="https://mcp.example.run.app",
            collection_id="my_custom_mcp",
        )
        connector = json.loads(files["custom_mcp_connector.json"])
        manifest = json.loads(files["mcp_manifest.json"])
        dc = connector["dataConnector"]
        self.assertEqual(connector["collectionId"], "my_custom_mcp")
        self.assertEqual(dc["dataSourceVersion"], 1)
        self.assertEqual(dc["entities"], [{"entityName": "mcp_data"}])
        self.assertEqual(dc["actionConfig"]["actionParams"]["mcp_server_source"], "BYO_MCP")
        self.assertEqual(validator.validate_connector(connector), [])
        self.assertEqual(validator.validate_mcp_manifest(manifest), [])

    def test_validators_catch_regressions(self) -> None:
        bad_bq = {
            "dataConnector": {
                "dataSource": "bigquery_mcp",
                "bapConfig": {"enabledActions": ["execute_sql"]},
            }
        }
        bq_errs = validator.validate_connector(bad_bq)
        self.assertTrue(any("entityName 'table'" in e for e in bq_errs))
        self.assertTrue(any("execute_sql" in e for e in bq_errs))

        bad_mcp = {
            "dataConnector": {
                "dataSource": "custom_mcp",
                "actionConfig": {"actionParams": {"instance_uri": "http://bad", "spec_type": "TOOL"}},
            }
        }
        mcp_errs = validator.validate_connector(bad_mcp)
        self.assertTrue(any("mcp_data" in e for e in mcp_errs))
        self.assertTrue(any("spec_type" in e for e in mcp_errs))

        bad_card = {"name": "x", "url": "http://insecure", "skills": []}
        card_errs = validator.validate_agent_card(bad_card)
        self.assertTrue(any("protocolVersion" in e for e in card_errs))

        valid_hints_surface = {
            "parts": [
                {
                    "kind": "data",
                    "metadata": {"mimeType": "application/json+a2ui"},
                    "data": {"version": "v0.9", "createSurface": {"surfaceId": "s", "catalogId": "c"}},
                },
                {
                    "kind": "data",
                    "metadata": {"mimeType": "application/json+a2ui"},
                    "data": {
                        "version": "v0.9",
                        "updateComponents": {
                            "surfaceId": "s",
                            "components": [{"id": "t1", "component": "MaterialText", "usageHint": "subtitle1"}],
                        },
                    },
                },
            ]
        }
        self.assertEqual(validator.validate_a2ui_payload(valid_hints_surface), [])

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

        bad_manifest = {
            "tools": [{"name": "t1", "_meta": {"ui": {"csp": {"resourceDomains": []}}}}],
            "resources": [
                {
                    "uri": "ui://app/index.html",
                    "mimeType": "text/html;profile=mcp-app",
                    "_meta": {"ui": {"csp": {"resourceDomains": ["https://*.googleapis.com"]}}},
                }
            ],
        }
        m_errs = "\n".join(validator.validate_mcp_manifest(bad_manifest))
        self.assertIn("tools/list", m_errs)
        self.assertIn("blob:", m_errs)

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

    def test_minimal_kit_files_and_guardrails(self) -> None:
        if GE_ROOT is None:
            self.skipTest("Standalone skill install outside gemini_enterprise repository tree")
        ge_skill_md = GE_ROOT / "ge-skill" / "geospatial-insights-bigquery" / "SKILL.md"
        self.assertTrue(ge_skill_md.is_file(), f"Missing {ge_skill_md}")
        skill_text = ge_skill_md.read_text(encoding="utf-8")
        m = re.search(r"^name:\s*(.+)$", skill_text, flags=re.MULTILINE)
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1).strip().strip("\"'"), ge_skill_md.parent.name)
        self.assertEqual(validator.validate_sql_skill(skill_text), [])

        starter_dir = GE_ROOT / "starter-agent"
        for fname in (
            "app.py",
            "core.py",
            "Dockerfile",
            "requirements.txt",
            "requirements.lock",
            "deploy.sh",
            "README.md",
        ):
            self.assertTrue((starter_dir / fname).is_file(), f"Missing starter-agent/{fname}")
        df_text = (starter_dir / "Dockerfile").read_text(encoding="utf-8")
        self.assertRegex(df_text, r"(?im)^[ \t]*USER[ \t]+appuser\b")
        deploy_text = (starter_dir / "deploy.sh").read_text(encoding="utf-8")
        self.assertIn("--no-allow-unauthenticated", deploy_text)


if __name__ == "__main__":
    unittest.main()
