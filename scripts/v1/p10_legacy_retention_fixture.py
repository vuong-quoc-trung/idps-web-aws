"""Exercise a proposed retention boundary in-memory using synthetic receipts."""

import json
import sqlite3


def verify_fixture():
    """Dry-run shelf-life accounting. This script has no database path input."""
    with sqlite3.connect(":memory:") as db:
        db.executescript("""
            CREATE TABLE receipts(id text PRIMARY KEY, age_days INTEGER, has_vector INTEGER);
            CREATE TABLE outbox(id text PRIMARY KEY);
            INSERT INTO receipts VALUES
                ('legacy_expired',8,1), ('legacy_pending',8,1),
                ('legacy_fresh',3,1), ('new_receipt',1,0), ('unknown_clock',NULL,1);
            INSERT INTO outbox VALUES ('legacy_pending');
        """)
        archived_candidates = db.execute("""
            SELECT count(*) FROM receipts WHERE age_days >= 7 AND has_vector = 1
            AND NOT EXISTS (SELECT 1 FROM outbox WHERE outbox.id = receipts.id)
        """).fetchone()[0]
        protected_pending = db.execute("""
            SELECT count(*) FROM receipts JOIN outbox USING(id) WHERE age_days >= 7
        """).fetchone()[0]
        unknown_clock = db.execute("SELECT count(*) FROM receipts WHERE age_days IS NULL").fetchone()[0]
        return {"synthetic_receipts": 5, "eligible_after_review": archived_candidates,
                "blocked_by_pending_delivery": protected_pending, "unknown_clock_needs_review": unknown_clock,
                "retention_days_proposed": 7, "rows_deleted": 0}


if __name__ == "__main__":
    report = verify_fixture()
    assert report["eligible_after_review"] == report["blocked_by_pending_delivery"] == report["unknown_clock_needs_review"] == 1
    print(json.dumps(report))
