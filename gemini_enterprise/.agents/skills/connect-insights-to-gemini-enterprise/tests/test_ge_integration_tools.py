#!/usr/bin/env python3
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
"""Unit, scaffold-to-validator, mirror parity, and public hygiene tests."""

from __future__ import annotations

import re
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent


def _resolve_ge_root() -> Path | None:
    if len(SKILL_ROOT.parents) >= 4 and SKILL_ROOT.parents[1].name == "geospatial-insights":
        return SKILL_ROOT.parents[3]
    if len(SKILL_ROOT.parents) >= 3 and SKILL_ROOT.parents[1].name == ".agents":
        return SKILL_ROOT.parents[2]
    return None


GE_ROOT = _resolve_ge_root()
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

import generate_ge_scaffold as gen  # noqa: E402
import validate_ge_integration as val  # noqa: E402


class TestIntegrationValidatorsAndScaffolds(unittest.TestCase):
    def test_skill_folder_matches_frontmatter_name(self) -> None:
        skill_md = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")
        m = re.search(r"^name:\s*(.+)$", skill_md, flags=re.MULTILINE)
        self.assertIsNotNone(m)
        self.assertEqual(SKILL_ROOT.name, m.group(1).strip().strip("\"'"))

    def test_agents_mirror_parity(self) -> None:
        if GE_ROOT is None:
            self.skipTest("Standalone skill install outside gemini_enterprise repository tree")
        plugin_root = GE_ROOT / "plugins" / "geospatial-insights" / "skills" / SKILL_ROOT.name
        mirror_root = GE_ROOT / ".agents" / "skills" / SKILL_ROOT.name
        self.assertTrue(plugin_root.is_dir(), f"Missing plugin skill directory at {plugin_root}")
        self.assertTrue(mirror_root.is_dir(), f"Missing .agents/skills mirror at {mirror_root}")
        self.assertFalse(mirror_root.is_symlink(), ".agents/skills mirror must use real files, not a symlink")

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
            self.assertFalse((mirror_root / rel).is_symlink(), f"Mirror file {rel} must not be a symlink")
            self.assertEqual(
                (plugin_root / rel).read_bytes(),
                (mirror_root / rel).read_bytes(),
                f"Mirror file {rel} diverges from plugin source",
            )

    def test_end_to_end_scaffolds_pass_validation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            p1_dir = tmp_path / "p1"
            self.assertEqual(gen.main(["--pattern", "1", "--out-dir", str(p1_dir)]), 0)
            self.assertEqual(val.main(["--check-connector", str(p1_dir / "bigquery_connector.json")]), 0)
            self.assertEqual(
                val.main(["--check-sql-skill", str(p1_dir / "geospatial-insights-bigquery" / "SKILL.md")]), 0
            )

            p2_dir = tmp_path / "p2"
            self.assertEqual(gen.main(["--tier", "2", "--out-dir", str(p2_dir)]), 0)
            self.assertTrue((p2_dir / "adk_agent_registration.json").is_file())

            p3_dir = tmp_path / "p3"
            self.assertEqual(gen.main(["--pattern", "3", "--out-dir", str(p3_dir)]), 0)
            self.assertEqual(val.main(["--check-a2ui", str(p3_dir / "sample_a2ui_surface.json")]), 0)

            p4_dir = tmp_path / "p4"
            self.assertEqual(gen.main(["--pattern", "4", "--out-dir", str(p4_dir)]), 0)
            self.assertEqual(val.main(["--check-connector", str(p4_dir / "custom_mcp_connector.json")]), 0)
            self.assertEqual(val.main(["--check-mcp-manifest", str(p4_dir / "mcp_manifest.json")]), 0)

    def test_rejects_mutative_bigquery_action(self) -> None:
        bad = {
            "dataConnector": {
                "dataSource": "bigquery_mcp",
                "entities": [{"entityName": "table"}],
                "bapConfig": {"enabledActions": ["execute_sql_readonly", "execute_sql"]},
            }
        }
        errs = val.validate_connector(bad)
        self.assertTrue(any("execute_sql" in e for e in errs))

    def test_rejects_a2ui_size_routes_inline_vega_and_hardcoded_bg(self) -> None:
        oversized = "x" * 270_000
        bad = {
            "parts": [
                {
                    "updateComponents": {
                        "components": [
                            {"id": "root", "component": "Canvas", "cardTitle": "Way Too Long Title Over 20 Chars"},
                            {"id": "map1", "component": "GoogleMap", "routes": [{"id": "r1"}]},
                            {"id": "c1", "component": "VegaChart", "spec": {"$schema": "v5"}},
                            {"id": "col1", "component": "MaterialColumn", "style": {"backgroundColor": "#FFFFFF"}},
                        ]
                    },
                    "blob": oversized,
                }
            ]
        }
        errs = val.validate_a2ui_payload(bad)
        joined = "\n".join(errs)
        self.assertIn("256 KiB", joined)
        self.assertIn("cardTitle", joined)
        self.assertIn("routes", joined)
        self.assertIn("VegaChart", joined)
        self.assertIn("hardcoded light color", joined)

    def test_rejects_mcp_csp_on_tools_list_and_missing_blob(self) -> None:
        bad = {
            "tools": [{"name": "t1", "_meta": {"ui": {"csp": {"resourceDomains": []}}}}],
            "resources": [
                {
                    "uri": "ui://app/index.html",
                    "mimeType": "text/html;profile=mcp-app",
                    "_meta": {"ui": {"csp": {"resourceDomains": ["https://*.googleapis.com"]}}},
                }
            ],
        }
        errs = val.validate_mcp_manifest(bad)
        joined = "\n".join(errs)
        self.assertIn("tools/list", joined)
        self.assertIn("blob:", joined)

    def test_rejects_raw_gcs_uri_in_outputs(self) -> None:
        bad = {"parts": [{"text": "See gs://private-bucket/obs/frame.jpg"}]}
        errs = val.validate_a2ui_payload(bad)
        self.assertTrue(any("Zero-URI" in e for e in errs))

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
            "anubis" + "05",
            "Pan" + "theon",
            "Bo" + "rg",
            "Span" + "ner",
            "Co" + "pilot",
            "Gemini " + "Vision",
            "Men" + "del",
        ]
        scan_root = GE_ROOT if (GE_ROOT is not None and (GE_ROOT / "README.md").is_file()) else SKILL_ROOT
        for path in scan_root.rglob("*"):
            if not path.is_file() or "__pycache__" in path.parts or ".pytest_cache" in path.parts:
                continue
            content = path.read_text(encoding="utf-8")
            for pat in shortlink_patterns:
                m = pat.search(content)
                self.assertIsNone(m, f"Forbidden shortlink {m.group(0) if m else ''} found in {path}")
            for term in forbidden:
                self.assertNotIn(term.lower(), content.lower(), f"Forbidden internal/banned term {term!r} found in {path}")


if __name__ == "__main__":
    unittest.main()
