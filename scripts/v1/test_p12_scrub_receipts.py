"""Replay regression against the deployed receipt writer and journal format."""

from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

from p12_scrub_receipts import copy_receipts, fingerprint, scrub, status

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ai-training/contracts/https-model-r36"))
from serve import drain, initialize_journal, slot
from receiver import record


class Retention(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(directory)
        self.db = self.enterContext(closing(sqlite3.connect(self.root / "receipts.db")))
        self.journal = self.enterContext((self.root / "journal.jsonl").open("a+b"))
        initialize_journal(self.db)
        model = slot(None)
        self.registry = {model["sha256"]: model}
        self.row = dict(lineage="fixture", request_id="a" * 32, dispatch_ns=1, receipt_ns=2,
                        available_ns=3, cutoff_ns=30, guard_ns=1, model_sha256=model["sha256"],
                        vector_sha256="1" * 64, status="SCORED", availability="AVAILABLE", score=0.1)
        self.assertEqual(record(self.db, dict(self.row, features=[0.25] * 100)), "COMMITTED")
        drain(self.db, self.journal, self.registry)

    def test_scrub_restore_replay_conflict_and_new_rows(self):
        snapshot = self.root / "precut.db"
        before = copy_receipts(self.db, snapshot)
        self.assertEqual(snapshot.stat().st_mode & 0o777, 0o600)
        expected = fingerprint(self.db, scrubbed=True)
        report = scrub(self.db, before)
        self.assertEqual(report["changed"], 1)
        self.assertEqual(report["after"]["free_pages"], 0)
        self.assertEqual(fingerprint(self.db), expected)
        self.assertEqual(record(self.db, self.row), "DUPLICATE")
        self.assertEqual(status(self.db)["outbox_pending"], 0)
        self.assertEqual(record(self.db, dict(self.row, vector_sha256="2" * 64)), "QUARANTINED")
        self.assertEqual(status(self.db)["outbox_pending"], 1)
        self.assertEqual(record(self.db, dict(self.row, request_id="b" * 32)), "COMMITTED")
        drain(self.db, self.journal, self.registry)
        observations = [json.loads(x) for x in (self.root / "journal.jsonl").read_text().splitlines()]
        self.assertEqual([o["status"] for o in observations], ["SCORED", "CONFLICT", "SCORED"])
        self.assertTrue(all("features" not in o and "vector_sha256" not in o for o in observations))
        self.assertEqual(status(self.db)["receipt_vectors"], 0)
        with closing(sqlite3.connect(snapshot.as_uri() + "?mode=ro", uri=True)) as backup, \
             closing(sqlite3.connect(":memory:")) as restored:
            backup.backup(restored)
            self.assertEqual(fingerprint(restored), before)
            self.assertEqual(record(restored, self.row), "DUPLICATE")

    def test_pending_outbox_blocks_write(self):
        record(self.db, dict(self.row, request_id="b" * 32))
        pending = fingerprint(self.db)
        with self.assertRaisesRegex(ValueError, "PRE_CUT_RECEIPT_INVARIANTS_FAILED"):
            scrub(self.db, pending)
        self.assertEqual(fingerprint(self.db), pending)

    def test_pre_cut_drift_blocks_write(self):
        original = fingerprint(self.db)
        record(self.db, dict(self.row, request_id="b" * 32))
        drain(self.db, self.journal, self.registry)
        advanced = fingerprint(self.db)
        with self.assertRaisesRegex(ValueError, "PRE_CUT_SNAPSHOT_DRIFT"):
            scrub(self.db, original)
        self.assertEqual(fingerprint(self.db), advanced)

    def test_invalid_digest_or_unrecognized_trigger_blocks_write(self):
        with self.db:
            self.db.execute("UPDATE receipts SET data=json_remove(data,'$.vector_sha256')")
        with self.assertRaisesRegex(ValueError, "PRE_CUT_RECEIPT_INVARIANTS_FAILED"):
            scrub(self.db, fingerprint(self.db))
        with self.db:
            self.db.execute("CREATE TRIGGER unknown AFTER UPDATE ON receipts BEGIN SELECT 1; END")
        with self.assertRaisesRegex(ValueError, "UNRECOGNIZED_RECEIPT_TRIGGER"):
            scrub(self.db, fingerprint(self.db))
