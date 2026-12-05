"""Rehearse SQLite compaction and restoration using an internally created synthetic store."""

from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ai-training/contracts/https-model-r36"))
from serve import drain, initialize_journal, resume_journal, slot


def rows(db):
    return db.execute("SELECT * FROM receipts ORDER BY request_id").fetchall()


def backup(source, destination):
    with closing(sqlite3.connect(destination)) as snapshot:
        source.backup(snapshot)
    destination.chmod(0o600)


def rehearse():
    with tempfile.TemporaryDirectory() as root:
        folder = Path(root)
        live = folder / "fixture.db"
        snapshot = folder / "snapshot.db"
        restored = folder / "restored.db"
        selected = slot(None)
        with closing(sqlite3.connect(live)) as db:
            initialize_journal(db)
            with db:
                for label, old, vector in [("expired", True, True), ("current", False, False), ("retained", True, False)]:
                    record = dict(request_id=label, dispatch_ns=1, receipt_ns=2 if old else 20, available_ns=3,
                                  cutoff_ns=30, guard_ns=1, model_sha256=selected["sha256"],
                                  vector_sha256=hashlib.sha256(label.encode()).hexdigest(),
                                  status="SCORED", availability="AVAILABLE", score=0.1)
                    if vector:
                        record["features"] = [0.25] * 100
                    db.execute("INSERT INTO receipts VALUES('fixture',?,?,0)", (label, json.dumps(record)))
            # drain requires a real file to fsync. Never send fixture events to the live journal.
            with (folder / "fixture.jsonl").open("a+b") as journal:
                drain(db, journal, {selected["sha256"]: selected})
            before = rows(db)
            assert db.execute("SELECT count(*) FROM https_outbox").fetchone() == (0,)
            backup(db, snapshot)
            original_journal = folder / "fixture.jsonl"
            rotated = folder / "fixture.jsonl.1"
            original_journal.rename(rotated)
            with original_journal.open("a+b") as journal:
                journal.write(b'{"interrupted":')
                journal.flush()
                resume_journal(journal)
                drain(db, journal, {selected["sha256"]: selected})
            assert original_journal.read_bytes() == b'{"interrupted":\n'
            assert len(rotated.read_bytes().splitlines()) == 3
            record = db.execute("""
                SELECT request_id FROM receipts
                WHERE json_extract(data,'$.receipt_ns') < 10 AND json_type(data,'$.features') IS NOT NULL
            """).fetchall()
            assert record == [("expired",)]
            with db:
                db.execute("DELETE FROM receipts WHERE request_id=? AND lineage='fixture'", record[0])
            db.execute("VACUUM")
            assert db.execute("PRAGMA freelist_count").fetchone() == (0,)
            assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
            assert rows(db) == [row for row in before if row[1] != "expired"]
            assert db.execute("SELECT count(*) FROM https_outbox").fetchone() == (0,)
        with closing(sqlite3.connect(snapshot.as_uri() + "?mode=ro", uri=True)) as src:
            backup(src, restored)
        with closing(sqlite3.connect(restored)) as db:
            initialize_journal(db)
            assert rows(db) == before
            assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
            assert db.execute("SELECT count(*) FROM https_outbox").fetchone() == (0,)
        return {"scope": "synthetic SQLite and deployed-format journal only", "dry_run_candidates": 1,
                "receipt_rows_retained_unchanged": 2, "journal_rotation_and_partial_tail": "PASS", "free_pages_after_vacuum": 0,
                "restore_rows_reconciled": 3, "sqlite_integrity_check": "ok",
                "live_rows_changed": 0, "production_replay_retirement_verified": False}


if __name__ == "__main__":
    os.umask(0o077)
    print(json.dumps(rehearse(), sort_keys=True))
