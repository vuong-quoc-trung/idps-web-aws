"""Private, transactional file checkpoints and observation-only correlation journal."""
from collections import Counter
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import uuid

import correlate

KINDS = ("edge", "lua", "eve", "audit")
LIMIT = 16 * 1024
DAY = 86_400_000_000_000
DDL = """
CREATE TABLE IF NOT EXISTS cursor(kind,dev,ino,pos,anchor,discard,size,absent_since,PRIMARY KEY(kind,dev,ino));
CREATE TABLE IF NOT EXISTS full_set(rid PRIMARY KEY,stamp);
CREATE TABLE IF NOT EXISTS availability(kind PRIMARY KEY,present);
CREATE TABLE IF NOT EXISTS pending(kind,dev,ino,pos,size,digest,identity,received);
CREATE INDEX IF NOT EXISTS pending_age ON pending(received);
CREATE TABLE IF NOT EXISTS denied(kind,identity,until_ns,PRIMARY KEY(kind,identity));
CREATE TABLE IF NOT EXISTS requests(rid PRIMARY KEY,started INTEGER NOT NULL,reason,status);
CREATE INDEX IF NOT EXISTS open_requests ON requests(status,started);
CREATE TABLE IF NOT EXISTS decisions(rid PRIMARY KEY,status,ident,stamp);
CREATE TABLE IF NOT EXISTS nonce(token PRIMARY KEY,rid,stamp);
CREATE TABLE IF NOT EXISTS outbox(seq INTEGER PRIMARY KEY,body TEXT NOT NULL,dev,ino,pos);
"""


def utc(ns):
    return datetime.fromtimestamp(ns / 1e9, timezone.utc).isoformat()


def paths(base):
    return [base.with_name(base.name + "." + str(i)) for i in (3, 2, 1)] + [base]


def opened(path):
    return os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb")


def signature(stream, position):
    start = max(0, position - 64)
    stream.seek(start)
    return hashlib.sha256(stream.read(position - start)).hexdigest()


class Pipeline:
    def __init__(self, sources, output, core=correlate, http_metadata=None):
        self.core = core
        self.model = core.Correlator()
        self.sources = dict(zip(KINDS, ((Path(source),) for source in sources), strict=True))
        if http_metadata is not None:
            self.sources["eve"] += (Path(http_metadata),)
        self.output = Path(output)
        state = self.output.with_name("." + self.output.name + ".sqlite3")
        # Private checkpoint, one writer. No raw bytes, IPs, headers or MAC keys.
        self.lock = os.fdopen(os.open(state.with_suffix(".lock"), os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600), "r+")
        fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        os.close(os.open(state, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600))
        self.db = sqlite3.connect(state)
        self.db.executescript(DDL)
        self.started = False
        self.last_gc = 0

    def close(self):
        self.db.close()
        self.lock.close()

    def queue(self, row):
        self.db.execute("INSERT INTO outbox(body) VALUES(?)", (json.dumps(row, separators=(",", ":")),))

    def notice(self, rid, stage, reason, stamp, now):
        self.queue(dict(schema_version="pipeline-1", event_id=correlate.sha((rid + ":" + stage).encode()),
                        kind="request", request_id=rid, stage=stage, reason=reason,
                        cohort_at=utc(stamp), observed_at=utc(now)))

    def register(self, rid, now, reason):
        if self.db.execute("INSERT OR IGNORE INTO requests VALUES(?,?,NULL,NULL)", (rid, now)).rowcount:
            self.notice(rid, "RECEIVED", reason, now, now)
            if rid in self.model.emitted:
                self.finish(rid, "PRIOR_RESULT", "EXISTING_DECISION", now)

    def finish(self, rid, status, reason, now):
        row = self.db.execute("SELECT started FROM requests WHERE rid=? AND status IS NULL", (rid,)).fetchone()
        if row:
            self.db.execute("UPDATE requests SET status=?,reason=? WHERE rid=?", (status, reason, rid))
            self.notice(rid, status, reason, row[0], now)

    def mark(self, rid, reason):
        self.db.execute("UPDATE requests SET reason=? WHERE rid=? AND status IS NULL AND reason IS NULL", (reason, rid))

    def deny(self, kind, ident, now, reason):
        self.db.execute("INSERT OR REPLACE INTO denied VALUES(?,?,?)",
                        (kind, json.dumps(ident), now + self.core.MAX_AGE_NS))
        if kind != "eve":
            self.mark(ident, reason)
        else:
            for rid, entry in self.model.events["lua"].items():
                if entry.value and entry.value[0] == ident:
                    self.mark(rid, reason)

    def restore(self, now, counts):
        c = self.core
        if not self.db.execute("SELECT 1 FROM cursor LIMIT 1").fetchone():
            self.model.recover(self.output, now)  # one-time import of recent Beta proof rows
            self.db.executemany("INSERT OR IGNORE INTO decisions VALUES(?,?,?,?)",
                                [(rid,status,json.dumps(ident),stamp) for rid,(status,ident,stamp) in self.model.emitted.items()])
        for rid, status, ident, stamp in self.db.execute("SELECT * FROM decisions WHERE stamp>=?", (now-c.MAX_AGE_NS,)):
            self.model.emitted[rid] = (status, tuple(json.loads(ident)), stamp)
        for token, rid, stamp in self.db.execute("SELECT * FROM nonce WHERE stamp>=?", (now-c.MAX_AGE_NS,)):
            self.model.nonces[token] = (rid, stamp)
        handles = {}
        try:
            for kind, bases in self.sources.items():
                for p in self.segments(bases):
                    try:
                        f = opened(p)
                    except FileNotFoundError:
                        continue
                    st = os.fstat(f.fileno())
                    handles[kind, st.st_dev, st.st_ino] = f
            for kind, dev, ino, pos, size, digest, identity, stamp in self.db.execute(
                "SELECT * FROM pending WHERE received>=? ORDER BY rowid", (now-c.MAX_AGE_NS,)
            ):
                f = handles.get((kind, dev, ino))
                if f:
                    f.seek(pos)
                    data = f.read(size)
                    if c.sha(data) == digest:
                        ident, value = c.decode(kind, data, stamp)
                        self.model.accept(kind, ident, value, digest, stamp)
                        continue
                ident = json.loads(identity)
                self.deny(kind, tuple(ident) if isinstance(ident, list) else ident, now, "SOURCE_LOST")
                counts[kind]["source_lost"] += 1
        finally:
            for f in handles.values():
                f.close()
        self.started = True

    def input(self, kind, line, location, now):
        c = self.core
        try:
            if kind == "edge":
                row = json.loads(line)
                if isinstance(row, dict) and c.hex_id(row.get("request_id")):
                    if row.get("observation_leg") == "signed":
                        self.register(row["request_id"], now, "SIGNED_EDGE")
                    elif row.get("observation_leg") is None:
                        try:
                            c.stamp_ns(row.get("dispatch"))
                        except ValueError:
                            return "unknown_leg"
                        self.register(row["request_id"], now, "LEGACY_DISPATCH")
                    elif row["observation_leg"] == "edge_non_api":
                        return "outside"
                    elif row["observation_leg"] != "direct":
                        return "unknown_leg"
            ident, value = c.decode(kind, line, now)
        except c.OutsideScope:
            return "outside"
        except c.LateEvidence:
            self.finish(row["request_id"], "LATE", "DISPATCH_WINDOW", now)
            return "late"
        except (ValueError, AttributeError, TypeError, KeyError, OverflowError, OSError, RecursionError):
            if kind == "edge" and isinstance(locals().get("row"), dict) and c.hex_id(row.get("request_id")):
                self.mark(row["request_id"], "INVALID_INPUT")
            return "invalid"
        identity = json.dumps(ident)
        if self.db.execute("SELECT 1 FROM denied WHERE kind=? AND identity=? AND until_ns>=?",
                           (kind, identity, now)).fetchone():
            return "withheld"
        rows = self.model.events[kind]
        if ident not in rows and len(rows) >= c.MAX_ROWS:
            victim = next(iter(rows))
            self.deny(kind, victim, now, "CAPACITY")
            del rows[victim]
            self.db.execute("DELETE FROM pending WHERE kind=? AND identity=?", (kind, json.dumps(victim)))
            self.counts[kind]["evicted"] += 1
        digest = c.sha(line)
        previous = rows.get(ident)
        result = self.model.accept(kind, ident, value, digest, now)
        if not previous or (result == "conflict" and previous.value is not None):
            self.db.execute("INSERT INTO pending VALUES(?,?,?,?,?,?,?,?)",
                            (kind, *location, len(line), digest, identity, now))
        if result == "conflict" and kind != "eve":
            self.mark(ident, "CONFLICT")
        return result

    @staticmethod
    def segments(bases):
        return (segment for base in bases for segment in paths(base))

    def scan(self, kind, bases, now):
        counters = self.counts[kind]
        present = all(base.is_file() for base in bases)
        last = self.db.execute("SELECT present FROM availability WHERE kind=?", (kind,)).fetchone()
        if last is None or present != bool(last[0]):
            self.db.execute("INSERT OR REPLACE INTO availability VALUES(?,?)", (kind,present))
            if not present or last is not None:
                counters["source_restored" if present else "source_absent"] += 1
        seen = set()
        for path in self.segments(bases):
            try:
                f = opened(path)
            except FileNotFoundError:
                continue
            with f:
                st = os.fstat(f.fileno())
                key = (kind, st.st_dev, st.st_ino)
                if key[1:] in seen:
                    continue
                seen.add(key[1:])
                saved = self.db.execute("SELECT pos,anchor,discard,size,absent_since FROM cursor WHERE kind=? AND dev=? AND ino=?", key).fetchone()
                pos, discard = (saved[0], saved[2]) if saved else (0, False)
                if saved and (st.st_size < pos or signature(f, pos) != saved[1]):
                    pos, discard = 0, False
                    counters["truncated"] += 1
                start = pos
                f.seek(pos)
                while pos < min(st.st_size, start + self.core.CHUNK):
                    data = f.readline(LIMIT + 2)
                    if not data:
                        break
                    complete = data.endswith(b"\n")
                    if not complete and len(data) <= LIMIT and not discard:
                        break  # writer still holds an incomplete line
                    if not discard:
                        result = ("oversized" if not complete or len(data)-1 > LIMIT else
                                  self.input(kind, data[:-1], (*key[1:], pos), self.clock()))
                        counters[result] += 1
                    discard = not complete
                    pos += len(data)
                if pos != start or not saved or saved[0] != pos or saved[3] != st.st_size or saved[4] is not None:
                    self.db.execute("INSERT OR REPLACE INTO cursor VALUES(?,?,?,?,?,?,?,NULL)",
                                    (*key, pos, signature(f, pos), discard, st.st_size))

        # Renames can race a directory walk. Give a missing inode a full evidence
        # horizon to reappear before retiring its cursor and reporting unread bytes.
        for dev, ino, pos, size, since in self.db.execute(
            "SELECT dev,ino,pos,size,absent_since FROM cursor WHERE kind=?", (kind,)
        ).fetchall():
            if (dev,ino) in seen:
                continue
            key = (kind,dev,ino)
            if since is None:
                self.db.execute("UPDATE cursor SET absent_since=? WHERE kind=? AND dev=? AND ino=?", (now,*key))
            elif now-since > self.core.MAX_AGE_NS:
                if pos < size:
                    counters["unread_segment_lost"] += 1
                self.db.execute("DELETE FROM cursor WHERE kind=? AND dev=? AND ino=?",key)

    def flush(self):
        # Persist write intent before append. Recover a complete or torn append by
        # exact inode, offset and prefix, including retained rotated segments.
        while entry := self.db.execute("SELECT * FROM outbox ORDER BY seq LIMIT 1").fetchone():
            seq, body, dev, ino, pos = entry
            data = (body + "\n").encode()
            completed = False
            if dev is not None:
                for p in paths(self.output):
                    try:
                        f = os.fdopen(os.open(p, os.O_RDWR | os.O_APPEND | os.O_NOFOLLOW), "r+b", buffering=0)
                    except FileNotFoundError:
                        continue
                    with f:
                        st = os.fstat(f.fileno())
                        if (st.st_dev, st.st_ino) != (dev, ino):
                            continue
                        # Copy-truncate can retain the inode but invalidate the
                        # recorded append offset. Re-deliver via the active file.
                        if st.st_size < pos:
                            continue
                        f.seek(pos)
                        found = f.read(len(data))
                        if not data.startswith(found):
                            raise RuntimeError("Correlation output write intent conflicts with existing bytes")
                        if found != data:
                            if f.write(data[len(found):]) != len(data)-len(found):
                                raise OSError("Incomplete recovery of correlation journal")
                        os.fsync(f.fileno())
                        completed = True
                        break
            if not completed:
                fd = os.open(self.output, os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW)
                with os.fdopen(fd, "ab", buffering=0) as f:
                    st = os.fstat(fd)
                    with self.db:
                        self.db.execute("UPDATE outbox SET dev=?,ino=?,pos=? WHERE seq=?", (st.st_dev,st.st_ino,st.st_size,seq))
                    if f.write(data) != len(data):
                        raise OSError("Incomplete correlation journal write")
                    os.fsync(fd)
            with self.db:
                self.db.execute("DELETE FROM outbox WHERE seq=?", (seq,))

    def qualify(self, material, now):
        for rid, started, reason in self.db.execute(
            "SELECT rid,started,reason FROM requests WHERE status IS NULL"
        ).fetchall():
            events = self.model.events
            lua = events["lua"].get(rid)
            tx = events["eve"].get(lua.value[0]) if lua and lua.value else None
            legs = [events["edge"].get(rid), lua, tx, events["audit"].get(rid)]
            if any(entry is None or entry.value is None for entry in legs):
                if now-started >= self.core.MAX_AGE_NS and not reason:
                    missing = next((k.upper() for k,item in zip(KINDS,legs) if item is None), None)
                    self.mark(rid, "MISSING_" + missing if missing else "CONFLICT")
            else:
                if self.db.execute("INSERT OR IGNORE INTO full_set VALUES(?,?)", (rid,now)).rowcount:
                    self.notice(rid, "COMPLETE_INPUT", "FOUR_LEGS", started, now)
                if not material:
                    self.mark(rid, "KEY_UNAVAILABLE")
                if material and any(now-entry.received > self.core.MAX_AGE_NS for entry in legs):
                    self.mark(rid, "PROOF_WINDOW")
            if now-started >= self.core.MAX_AGE_NS and not material:
                self.mark(rid, "KEY_UNAVAILABLE")

    def tick(self, material, now, clock=None):
        c = self.core
        self.clock = clock or (lambda ns=now: ns)
        self.counts = {k: Counter() for k in KINDS}
        with self.db:
            if not self.started:
                self.restore(now, self.counts)
            for kind, base in self.sources.items():
                self.scan(kind, base, now)
            now = self.clock()
            self.qualify(material, now)
            if material:
                for row in self.model.finalize(material, now):
                    rid = row["request_id"]
                    state = self.db.execute("SELECT status FROM requests WHERE rid=?", (rid,)).fetchone()
                    if not state or (state[0] and not (state[0] == "MATCHED" and row["status"] == "AMBIGUOUS")):
                        continue
                    status, ident, stamp = self.model.emitted[rid]
                    if any(self.db.execute("SELECT 1 FROM denied WHERE kind=? AND identity=? AND until_ns>=?",
                           (k, json.dumps(ident if k=="eve" else rid), now)).fetchone() for k in KINDS):
                        self.mark(rid, "SOURCE_LOST")
                        continue
                    self.queue(row)
                    self.db.execute("INSERT OR REPLACE INTO decisions VALUES(?,?,?,?)", (rid,status,json.dumps(ident),stamp))
                    if state[0]:
                        self.notice(rid, "REVOKED", "CONFLICT", self.db.execute("SELECT started FROM requests WHERE rid=?", (rid,)).fetchone()[0], now)
                    else:
                        self.finish(rid, status, "VERIFIED_PROOF" if status=="MATCHED" else "CONFLICT", now)
                    if row["late_event"]:
                        self.counts["edge"]["late_result"] += 1
                for token,(rid,stamp) in self.model.nonces.items():
                    if stamp == now:
                        self.db.execute("INSERT OR REPLACE INTO nonce VALUES(?,?,?)", (token,rid,stamp))
                for rid, reason in self.model.reasons.items():
                    self.mark(rid, reason)
                self.model.reasons.clear()
            for rid, reason in self.db.execute("SELECT rid,reason FROM requests WHERE status IS NULL AND started<=?",
                                               (now - c.MAX_AGE_NS,)).fetchall():
                reason = reason or ("INCOMPLETE_SOURCES" if material else "KEY_UNAVAILABLE")
                if reason == "PROOF_WINDOW":
                    status = "LATE"
                elif reason.startswith("MISSING_") or reason == "INCOMPLETE_SOURCES":
                    status = "MISSING"
                else:
                    status = "ERROR"
                self.finish(rid, status, reason, now)
            for kind, counters in self.counts.items():
                if counters:
                    self.queue(dict(schema_version="pipeline-1", event_id=uuid.uuid4().hex,
                                    kind="batch", source=kind, observed_at=utc(now), counts=dict(counters)))
            if now - self.last_gc > c.MAX_AGE_NS:
                for table, field in (("pending","received"),("nonce","stamp"),("decisions","stamp"),("denied","until_ns")):
                    self.db.execute(f"DELETE FROM {table} WHERE {field}<?", (now-c.MAX_AGE_NS,))
                self.db.execute("DELETE FROM requests WHERE status IS NOT NULL AND started<?", (now-7*DAY,))
                self.db.execute("DELETE FROM full_set WHERE stamp<?", (now-7*DAY,))
                self.last_gc = now
        self.flush()
