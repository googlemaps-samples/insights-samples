"""Hermetic unit tests for starter-agent SQL, Zero-URI token flow, A2A Card, and A2UI v0.9."""

from __future__ import annotations

import base64
import json
import sys
import unittest
from pathlib import Path

STARTER_DIR = Path(__file__).resolve().parents[1]
VALIDATOR_DIR = (
    STARTER_DIR.parent
    / "plugins"
    / "geospatial-insights"
    / "skills"
    / "connect-insights-to-gemini-enterprise"
    / "scripts"
)
for p in (STARTER_DIR, VALIDATOR_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import core  # noqa: E402
import validate_ge_integration as validator  # noqa: E402


class _FakeQueryJobConfig:
    def __init__(self, **kwargs):
        for k, v in kwargs.items():
            setattr(self, k, v)


class _FakeJob:
    def __init__(self, rows, total_bytes=1024, statement_type="SELECT"):
        self._rows = rows
        self.total_bytes_processed = total_bytes
        self.statement_type = statement_type

    def result(self, max_results=100):
        return self._rows[:max_results]


class _FakeRow:
    def __init__(self, data):
        self._data = data

    def items(self):
        return self._data.items()


class _FakeBqClient:
    def __init__(self, rows, statement_type="SELECT"):
        self._rows = rows
        self._statement_type = statement_type

    def query(self, sql, job_config=None):
        if job_config and getattr(job_config, "dry_run", False):
            return _FakeJob([], total_bytes=2048, statement_type=self._statement_type)
        return _FakeJob([_FakeRow(r) for r in self._rows])


class _FakeBlob:
    def __init__(self, data: bytes):
        self._data = data

    def download_as_bytes(self) -> bytes:
        return self._data


class _FakeBucket:
    def __init__(self, objects):
        self._objects = objects

    def blob(self, name: str):
        return _FakeBlob(self._objects[name])


class _FakeStorageClient:
    def __init__(self, objects):
        self._objects = objects

    def bucket(self, name: str):
        return _FakeBucket(self._objects[name])


class TestStarterAgentCore(unittest.TestCase):
    def test_readonly_sql_allows_select_and_blocks_mutations(self) -> None:
        ok, cleaned = core.validate_readonly_sql(
            "SELECT WITH AGGREGATION_THRESHOLD COUNT(*) AS c FROM `p.d.places`;"
        )
        self.assertTrue(ok)
        self.assertFalse(cleaned.endswith(";"))

        ok_with, _ = core.validate_readonly_sql(
            "WITH cte AS (SELECT 1 AS x) SELECT * FROM cte"
        )
        self.assertTrue(ok_with)

        for bad in (
            "DROP TABLE `p.d.places`",
            "DELETE FROM `p.d.places` WHERE TRUE",
            "INSERT INTO `p.d.places` VALUES (1)",
            "CREATE TABLE `p.d.t` AS SELECT 1",
            "UPDATE `p.d.t` SET x = 1",
            "MERGE `p.d.t` USING `p.d.s` ON FALSE WHEN NOT MATCHED THEN DELETE",
            "SELECT 1; DROP TABLE t",
        ):
            ok_bad, msg = core.validate_readonly_sql(bad)
            self.assertFalse(ok_bad, f"Expected failure for {bad!r}")
            self.assertTrue(msg)

    def test_scrub_storage_uris_preserves_inline_images(self) -> None:
        sample_uri = "data:image/jpeg;base64," + base64.b64encode(b"fakejpeg").decode("ascii")
        payload = {
            "text": "Found asset at gs://my-private-bucket/path/img.jpg and https://storage.googleapis.com/b/o?X-Goog-Signature=abc",
            "image": sample_uri,
            "nested": ["gs://another-bucket/a.png"],
        }
        cleaned = core.scrub_storage_uris(payload)
        self.assertNotIn("gs://", cleaned["text"])
        self.assertNotIn("storage.googleapis.com", cleaned["text"])
        self.assertEqual(cleaned["image"], sample_uri)
        self.assertNotIn("gs://", cleaned["nested"][0])

    def test_agent_card_passes_validator(self) -> None:
        card = core.build_agent_card_dict("https://geospatial-starter-123.us-central1.run.app/")
        self.assertEqual(validator.validate_agent_card(card), [])

    def test_a2ui_payload_passes_validator_with_and_without_image(self) -> None:
        msgs = core.build_a2ui_messages(
            title="Austin Summary",
            subtitle="Places within 2 km",
            center={"lat": 30.2672, "lng": -97.7431},
            markers=[{"lat": 30.267, "lng": -97.743, "title": "Downtown Austin"}],
            chart_rows=[{"label": "Cafe", "value": 42}, {"label": "EV", "value": 15}],
        )
        self.assertEqual(validator.validate_a2ui_payload(msgs), [])

        img_uri = "data:image/jpeg;base64," + base64.b64encode(b"abc123").decode("ascii")
        msgs_with_img = core.build_a2ui_messages(
            title="Austin Street View",
            subtitle="Cropped observations",
            center={"lat": 30.2672, "lng": -97.7431},
            image_data_uri=img_uri,
        )
        self.assertEqual(validator.validate_a2ui_payload(msgs_with_img), [])

    def test_turn_session_svi_preview_token_flow_and_prefix_isolation(self) -> None:
        expected_uri = "data:image/jpeg;base64," + base64.b64encode(b"jpeg-bytes").decode("ascii")
        fake_rows = [
            {
                "observation_id": "obs-1",
                "gcs_uri": "gs://allowed-bucket/svi/obs-1.jpg",
                "other_uri": "gs://allowed-bucket-evil/svi/leak.jpg",
            }
        ]
        storage_objs = {"allowed-bucket": {"svi/obs-1.jpg": b"raw-image-bytes"}}

        session = core.TurnSession(
            billing_project="demo-project",
            bq_client_factory=lambda _p: _FakeBqClient(fake_rows),
            storage_client_factory=lambda _p: _FakeStorageClient(storage_objs),
            image_encoder=lambda b: expected_uri if b == b"raw-image-bytes" else None,
            query_job_config_factory=_FakeQueryJobConfig,
            allowed_gcs_prefix="gs://allowed-bucket",
        )
        self.assertEqual(session.allowed_gcs_prefix, "gs://allowed-bucket/")

        bq_res = session.run_readonly_bq("SELECT observation_id, gcs_uri FROM `demo-project.ds.t` LIMIT 1")
        row = bq_res["rows"][0]
        self.assertEqual(row["gcs_uri"], "img_ref_1")
        self.assertEqual(row["other_uri"], "[redacted-storage-uri]")
        self.assertNotIn("gs://", json.dumps(bq_res))

        preview_res = session.fetch_svi_preview("img_ref_1")
        self.assertTrue(preview_res["ok"])
        self.assertNotIn("data:image/", json.dumps(preview_res))

        bad_preview = session.fetch_svi_preview("img_ref_999")
        self.assertFalse(bad_preview["ok"])

        model_json = json.dumps(
            {
                "answer": "Checked 1 Street View observation.",
                "canvas_title": "SVI Preview",
                "canvas_subtitle": "Austin corridor",
                "center": {"lat": 30.2672, "lng": -97.7431},
                "markers": [{"lat": 30.2672, "lng": -97.7431, "title": "obs-1"}],
                "chart_title": "Counts",
                "chart_rows": [{"label": "Signs", "value": 1}],
            }
        )
        md_answer, a2ui_msgs, _ = session.build_result(f"```json\n{model_json}\n```")
        self.assertNotIn("gs://", md_answer)
        self.assertEqual(validator.validate_a2ui_payload(a2ui_msgs), [])
        img_updates = [
            m["updateDataModel"]["value"]
            for m in a2ui_msgs
            if m.get("updateDataModel", {}).get("path") == "/streetView/imageUri"
        ]
        self.assertEqual(img_updates, [expected_uri])

    def test_turn_session_rejects_non_select_statement_type(self) -> None:
        session = core.TurnSession(
            billing_project="demo-project",
            bq_client_factory=lambda _p: _FakeBqClient([], statement_type="CALL"),
            storage_client_factory=lambda _p: _FakeStorageClient({}),
            image_encoder=lambda _b: None,
            query_job_config_factory=_FakeQueryJobConfig,
        )
        res = session.run_readonly_bq("SELECT 1")
        self.assertIn("Only SELECT queries are permitted", res["error"])


if __name__ == "__main__":
    unittest.main()
