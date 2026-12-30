import json
import tempfile
import unittest
import os
from unittest.mock import patch
from io import BytesIO
from pathlib import Path
from lead_hunter.normalization import fingerprint, normalise_domain
from lead_hunter.osm_source import is_business, make_record, read_window
from lead_hunter.researcher import _public_http_url
from lead_hunter.state import load_state, save_state
from company_scanner import make_lead
from lead_hunter.crm_client import post_batch


class PipelineTests(unittest.TestCase):
    def test_osm_business_filter_and_mapping(self):
        tags = {"name": "Кофейня", "amenity": "cafe", "addr:city": "Гомель"}
        self.assertTrue(is_business(tags))
        self.assertFalse(is_business({"name": "Дом", "building": "yes"}))
        row = make_record(tags, "node", 1, 52.4, 31.0)
        self.assertEqual(row["city"], "Гомель")
        self.assertEqual(row["osm_id"], 1)

    def test_fingerprint_is_source_independent(self):
        a = {"name": "Кафе Ромашка", "city": "Гомель", "address": "ул. Ленина 1"}
        b = {"name": "Кафе Ромашка", "city": "Гомель", "address": "ул. Ленина 1", "osm_id": 999}
        self.assertEqual(fingerprint(a), fingerprint(b))
        self.assertEqual(normalise_domain("https://www.example.by/path"), "example.by")

    def test_ssrf_guards(self):
        for url in ("file:///etc/passwd", "http://127.0.0.1", "http://10.0.0.1", "http://169.254.169.254"):
            with self.assertRaises(ValueError):
                _public_http_url(url)

    def test_jsonl_window_and_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rows.jsonl"
            path.write_text("\n".join(json.dumps({"id": i}) for i in range(5)) + "\n", encoding="utf-8")
            rows, offset, eof = read_window(path, 2, 2)
            self.assertEqual([x["id"] for x in rows], [2, 3])
            self.assertEqual(offset, 4)
            self.assertFalse(eof)
            rows2, offset2, eof2 = read_window(path, 4, 2)
            self.assertEqual([x["id"] for x in rows2], [4])
            self.assertTrue(eof2)

    def test_state_atomic_schema_migration(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            path.write_text(json.dumps({"cursor": 42, "seen_fingerprints": []}), encoding="utf-8")
            state = load_state(path)
            self.assertEqual(state["schema_version"], 2)
            self.assertEqual(state["osm_offset"], 0)
            save_state(path, state)
            self.assertEqual(load_state(path)["schema_version"], 2)

    def test_crm_hmac_and_full_batch_ack(self):
        lead = {"fingerprint": "by-company:test", "type": "prospect"}
        class FakeResponse:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def read(self, size=-1): return b'{"inserted":1,"duplicates":0}'
        captured = {}
        def fake_open(request, timeout=0):
            captured["body"] = request.data
            captured["signature"] = request.headers.get("X-crm-signature")
            captured["timeout"] = timeout
            return FakeResponse()
        with patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN":"test-secret", "CRM_API_URL":"https://crm.example.test"}):
            with patch("urllib.request.urlopen", side_effect=fake_open):
                result = post_batch([lead])
        import hashlib, hmac
        expected = hmac.new(b"test-secret", captured["body"], hashlib.sha256).hexdigest()
        self.assertEqual(captured["signature"], expected)
        self.assertEqual(result, {"inserted":1,"duplicates":0})

    def test_crm_payload(self):
        row = {"name":"Клиника", "city":"Минск", "address":"ул. Тестовая, 1", "category_key":"amenity", "category_value":"clinic", "source_url":"https://www.openstreetmap.org/node/1"}
        lead = make_lead(row, {"digital_potential_score": 50, "signals":[], "evidence":[], "links":[], "contacts":{}, "search_status":"not_configured"})
        self.assertEqual(lead["type"], "prospect")
        self.assertIn("fingerprint", lead)
        self.assertIn("potential_directions", lead)


if __name__ == "__main__":
    unittest.main(verbosity=2)
