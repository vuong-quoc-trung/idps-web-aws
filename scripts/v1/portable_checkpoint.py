"""Capture/rebind a stopped correlator's retained files in a trusted recovery generation.

All producers and rotation must be quiescent. Protect the manifest together with
the checkpoint in the authenticated recovery package. Rebind only a private copy.
"""
import argparse
from contextlib import closing, contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sqlite3

KINDS = ("edge", "lua", "eve", "audit", "output")


def fingerprint(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as stream:
        before = os.fstat(stream.fileno())
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
        after = os.fstat(stream.fileno())
        if (before.st_size, before.st_ctime_ns) != (after.st_size, after.st_ctime_ns):
            raise ValueError("Generation changed during capture")
        return dict(identity=[before.st_dev, before.st_ino], sha256=digest)


@contextmanager
def stopped(files):
    state = files[-1].with_name("." + files[-1].name + ".sqlite3")
    with state.with_suffix(".lock").open("rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if any(Path(str(state)+suffix).exists() for suffix in ("-wal", "-journal")):
            raise ValueError("Checkpoint requires a clean SQLite snapshot")
        yield state


def inventory(files, state):
    parts = {}
    for kind, base in zip(KINDS, files, strict=True):
        for suffix in ("", ".1", ".2", ".3"):
            path = base.with_name(base.name + suffix)
            if path.exists():
                parts[kind + suffix] = fingerprint(path)
    return dict(version=1, checkpoint=fingerprint(state)["sha256"], segments=parts)


def rebind(files, manifest):
    with stopped(files) as state:
        current = inventory(files, state)
        old = manifest["segments"]
        new = current["segments"]
        if manifest["version"] != 1 or manifest["checkpoint"] != current["checkpoint"] or old.keys() != new.keys():
            raise ValueError("Checkpoint or segment set differs")
        mapping = {}
        for slot, segment in old.items():
            kind = slot.split(".")[0]
            if segment["sha256"] != new[slot]["sha256"]:
                raise ValueError("Retained segment content differs")
            key = (kind, *segment["identity"])
            target = (kind, *new[slot]["identity"])
            if key in mapping or target in mapping.values():
                raise ValueError("Ambiguous file generation")
            mapping[key] = target
        with closing(sqlite3.connect(state)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            for table in ("cursor", "pending", "outbox"):
                kind = "'output'" if table == "outbox" else "kind"
                rows = db.execute(f"SELECT rowid,{kind},dev,ino FROM {table} WHERE dev IS NOT NULL").fetchall()
                changed = []
                for rowid, source, dev, ino in rows:
                    target = mapping.get((source,dev,ino))
                    if target is None:
                        raise ValueError("Referenced generation not in verified package")
                    if target[1:] != (dev,ino):
                        changed.append((rowid,*target[1:]))
                # Stage in a disjoint device namespace to handle inode swaps.
                for rowid, _, _ in changed:
                    db.execute(f"UPDATE {table} SET dev=-1,ino=? WHERE rowid=?", (rowid,rowid))
                for rowid, dev, ino in changed:
                    db.execute(f"UPDATE {table} SET dev=?,ino=? WHERE rowid=?", (dev,ino,rowid))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["capture","rebind"])
    cli.add_argument("manifest", type=Path)
    cli.add_argument("paths", type=Path, nargs=5, metavar="PATH",
                     help="edge, lua, eve, audit, output (in that order)")
    args = cli.parse_args()
    if args.action == "capture":
        with stopped(args.paths) as state:
            data = inventory(args.paths, state)
        with os.fdopen(os.open(args.manifest, os.O_CREAT|os.O_EXCL|os.O_WRONLY, 0o600), "w") as f:
            json.dump(data, f)
    else:
        rebind(args.paths, json.loads(args.manifest.read_text()))
