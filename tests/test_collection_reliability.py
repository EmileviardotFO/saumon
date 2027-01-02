"""Tests sans reseau ni collecte reelle."""
import datetime as dt
import json
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
import update_national_trade as trade
import build_sources as sources


class ReliabilityTests(unittest.TestCase):
    def setUp(self):
        trade._comtrade_blocked = None

    def tearDown(self):
        trade._comtrade_blocked = None

    def test_quota_stops_all_requests_in_same_pass(self):
        with tempfile.TemporaryDirectory() as d, patch.object(trade, "DBG", d), \
             patch.object(trade, "http", return_value=(403, b"Out of call volume quota")) as http:
            rows, meta = trade.fetch_comtrade("CL", trade.SOURCES["CL"], lambda *_: None, {})
            self.assertEqual(rows, [])
            self.assertTrue(meta["failed_months"])
            trade.fetch_comtrade("CA", trade.SOURCES["CA"], lambda *_: None, {})
            self.assertEqual(http.call_count, 1)

    def test_429_no_retry_and_old_china_data_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            out = pathlib.Path(d) / "cn.json"
            old = [[202301, "NO", 0, 5.0, 6.0, 7.0, "CN"], [202302, "CL", 2, 1.0, 2.0, 3.0, "HK"]]
            out.write_text(json.dumps({"rows": old}))
            with patch.object(trade, "CN_OUT", str(out)), patch.object(trade, "DBG", d), \
                 patch.object(trade, "http", return_value=(429, b"limit")) as http:
                with self.assertRaises(RuntimeError):
                    trade.fetch_cn_imports(lambda *_: None, {})
                self.assertEqual(http.call_count, 1)
                self.assertCountEqual(json.loads(out.read_text())["rows"], old)

    def test_capped_preview_not_published(self):
        class FakeDate(dt.date):
            @classmethod
            def today(cls): return cls(2023, 1, 1)
        with tempfile.TemporaryDirectory() as d, patch.object(trade, "DBG", d), \
             patch.object(trade.dt, "date", FakeDate), patch.object(trade, "http", return_value=(200, json.dumps({"data": [{}] * 500}).encode())):
            rows, meta = trade.fetch_comtrade("CL", trade.SOURCES["CL"], lambda *_: None, {})
            self.assertEqual(rows, [])
            self.assertEqual(meta["failed_months"], [202301])

    def test_workflow_red_not_independent_source_failure(self):
        c = {"wf": "maj-international", "what": "Annual accounts of privately held farmers", "cad": ("twice", 5)}
        today = dt.date(2026, 12, 18)
        run = {"date": "2026-12-17", "ok": False, "current": True}
        steps = {"ACCOUNTS": {"group": "maj-international", "at": "2026-12-17T11:40:00Z", "outcome": "success"}}
        self.assertEqual(sources.execution_flag(c, run, today, steps)[0], "ok")
        self.assertEqual(sources.execution_flag(c, run, today, {})[0], "unknown")
        self.assertEqual(sources.execution_flag(c, dict(run, current=False), today, steps)[0], "unknown")
        steps["ACCOUNTS"]["outcome"] = "failure"
        self.assertEqual(sources.execution_flag(c, run, today, steps)[0], "failed")

if __name__ == "__main__":
    unittest.main()
