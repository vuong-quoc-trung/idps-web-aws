"""Remove only legacy SQLite receipt features, preserving replay and outbox state."""

import hashlib
import json
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import time


FEATURES = "json_type(data,'$.features') IS NOT NULL"
SCRUBBED_DATA = f"CASE WHEN {FEATURES} THEN json_remove(data,'$.features') ELSE data END"


def count(db, table, predicate="1=1"):
    return db.execute(f"SELECT count(*) FROM {table} WHERE {predicate}").fetchone()[0]


def fingerprint(db, scrubbed=False):
    """Compare internally. Never publish hashes of row content or replay keys."""
    data = SCRUBBED_DATA if scrubbed else "data"
    queries = (
        "SELECT type,name,tbl_name,sql FROM sqlite_schema ORDER BY type,name",
        f"SELECT lineage,request_id,{data},conflicted FROM receipts ORDER BY lineage,request_id",
        "SELECT seq,rid,data,conflict FROM https_outbox ORDER BY seq",
        "SELECT name,seq FROM sqlite_sequence ORDER BY name",
    )
    signature = hashlib.sha256()
    for number, query in enumerate(queries):
        for row in db.execute(query):
            signature.update(json.dumps((number, row), separators=(",", ":")).encode())
    return signature.digest()


def status(db):
    return {
        "receipt_rows": count(db, "receipts"),
        "receipt_vectors": count(db, "receipts", FEATURES),
        "vectors_without_replay_digest": count(db, "receipts", FEATURES + " AND ("
            "json_type(data,'$.vector_sha256') IS NOT 'text' OR "
            "length(json_extract(data,'$.vector_sha256')) != 64 OR "
            "json_extract(data,'$.vector_sha256') GLOB '*[^0-9a-f]*')"),
        "outbox_pending": count(db, "https_outbox"),
        "outbox_vectors": count(db, "https_outbox", FEATURES),
        "free_pages": db.execute("PRAGMA freelist_count").fetchone()[0],
        "quick_check_ok": db.execute("PRAGMA quick_check").fetchone() == ("ok",),
    }


def check_triggers(db):
    triggers = {name: "".join(sql.lower().split()) for name, sql in db.execute(
        "SELECT name,sql FROM sqlite_schema WHERE type='trigger' AND tbl_name='receipts'")}
    for name, operation in (("r36_insert", "insert"), ("r36_conflict", "updateofconflicted")):
        expected = (f"createtrigger{name}after{operation}onreceiptsbegin"
                    "insertintohttps_outbox(rid,data,conflict)"
                    "values(new.request_id,json_remove(new.data,'$.features'),new.conflicted);end")
        if triggers.get(name) != expected:
            raise ValueError("UNRECOGNIZED_RECEIPT_TRIGGER")
    if len(triggers) != 2:
        raise ValueError("UNRECOGNIZED_RECEIPT_TRIGGER")


def copy_receipts(source, snapshot):
    """Store a verified local SQLite backup, exclusively created with mode 0600."""
    fd = os.open(snapshot, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    try:
        with closing(sqlite3.connect(snapshot, timeout=0.1)) as destination:
            deadline = time.monotonic() + 2

            def check_deadline(*_):
                if time.monotonic() > deadline:
                    raise TimeoutError("BACKUP_WINDOW_EXCEEDED")

            source.backup(destination, pages=128, progress=check_deadline, sleep=0.01)
            if destination.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise ValueError("INVALID_PRE_CUT_SNAPSHOT")
            signature = fingerprint(destination)
        os.fsync(fd)
        parent = os.open(snapshot.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            os.fsync(parent)
        finally:
            os.close(parent)
        return signature
    finally:
        os.close(fd)


def scrub(db, expected_snapshot, max_sql_seconds=0.25):
    """Use a bounded write window, abort on drift and verify before committing."""
    db.execute("PRAGMA secure_delete=ON")
    db.execute("PRAGMA busy_timeout=0")
    db.execute("PRAGMA temp_store=MEMORY")
    if db.execute("PRAGMA journal_mode").fetchone() not in (("delete",), ("memory",)):
        raise ValueError("UNREHEARSED_JOURNAL_MODE")
    check_triggers(db)
    started = time.monotonic()
    db.set_progress_handler(lambda: time.monotonic() - started > max_sql_seconds, 1000)
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            before = status(db)
            if before["outbox_pending"] or before["vectors_without_replay_digest"] or not before["quick_check_ok"]:
                raise ValueError("PRE_CUT_RECEIPT_INVARIANTS_FAILED")
            if fingerprint(db) != expected_snapshot:
                raise ValueError("PRE_CUT_SNAPSHOT_DRIFT")
            expected = fingerprint(db, scrubbed=True)
            changed = db.execute(f"UPDATE receipts SET data=json_remove(data,'$.features') WHERE {FEATURES}").rowcount
            if changed != before["receipt_vectors"] or fingerprint(db) != expected:
                raise ValueError("NON_VECTOR_STATE_CHANGED")
        commit_seconds = time.monotonic() - started
        started = time.monotonic()
        db.execute("VACUUM")
        vacuum_seconds = time.monotonic() - started
    finally:
        db.set_progress_handler(None, 0)
    after = status(db)
    if after["receipt_vectors"] or after["outbox_vectors"] or after["free_pages"] or not after["quick_check_ok"]:
        raise ValueError("POST_CUT_VERIFICATION_FAILED")
    return {"before": before, "after": after, "changed": changed, "non_vector_state_preserved": True,
            "commit_seconds": round(commit_seconds, 4), "vacuum_seconds": round(vacuum_seconds, 4)}
