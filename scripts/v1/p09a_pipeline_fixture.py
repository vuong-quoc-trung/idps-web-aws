"""Drive the local frozen scorer and correlator using benign synthetic requests."""

import argparse
import contextlib
from datetime import datetime, timedelta, timezone
import hashlib
import http.client
import json
import os
from pathlib import Path
import signal
import socket
import sqlite3
import subprocess
import sys
import time
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "security-web/deploy/aws-r48"))
from test_pipeline import Files, fixture

RUNNER = ROOT / "ai-training/contracts/https-model-r36/serve.py"
CANARY = "p09a-private-search-canary"
COOKIE_CANARY = "p09a-private-cookie-canary"
TOKEN_CANARY = "p09a-private-token-canary"
PASSWORD_CANARY = "p09a-private-password-canary"
SCORE_CASES = 300
SCORE_FILES = ("receipts.db", "ai.jsonl", "scorer.log")
PROOF_REQUESTS = 8


class UnixHTTP(http.client.HTTPConnection):
    def __init__(self, path):
        super().__init__("localhost", timeout=4)
        self.path = str(path)

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(4)
        self.sock.connect(self.path)


def call(path, target, request_id=None, *, missing_header=False):
    connection = UnixHTTP(path)
    with contextlib.closing(connection):
        headers = {}
        url = "/healthz"
        if request_id is not None:
            ms = time.time_ns() // 1_000_000
            headers = {
                "X-IDPS-Request-Id": request_id, "X-IDPS-Method": "GET",
                "X-IDPS-Dispatch": f"{ms//1000}.{ms%1000:03}",
                "Cookie": COOKIE_CANARY, "Authorization": TOKEN_CANARY,
            }
            if not missing_header:
                headers["X-IDPS-Target"] = target
            url = "/project"
        connection.request("GET", url, headers=headers)
        with connection.getresponse() as response:
            response.read()
            return response.status


@contextlib.contextmanager
def scorer(root, binary, ort):
    sock = root / "receiver.sock"
    cmd = [
        sys.executable, "-B", str(RUNNER), "--socket", str(sock), "--database", str(root/"receipts.db"),
        "--journal", str(root/"ai.jsonl"), "--binary", str(binary), "--ort", str(ort), "--lineage", "p09a-benign",
    ]
    with (root / "scorer.log").open("ab") as log:
        child = subprocess.Popen(cmd, stdout=log, stderr=log)
        try:
            for _ in range(120):
                if child.poll() is not None:
                    raise RuntimeError("Local scorer did not start")
                if sock.exists():
                    break
                time.sleep(.025)
            if call(sock, "") != 200:
                raise RuntimeError("Local frozen scorer did not become healthy")
            yield sock
        finally:
            if child.poll() is None:
                child.send_signal(signal.SIGTERM)
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait(timeout=5)


def audit_privacy(root):
    canaries = tuple(s.encode() for s in (CANARY, COOKIE_CANARY, TOKEN_CANARY, PASSWORD_CANARY))
    for name in SCORE_FILES:
        data = (root/name).read_bytes()
        if any(marker in data for marker in (*canaries, b'"features"', b'"target"')):
            raise ValueError("Local scorer persisted forbidden test data")
    with contextlib.closing(sqlite3.connect(root/"receipts.db")) as db:
        rows = db.execute("SELECT data,conflicted FROM receipts").fetchall()
        assert len(rows) == SCORE_CASES + 1
        assert not any(is_conflict for _, is_conflict in rows)
        assert db.execute("SELECT count(*) FROM https_outbox").fetchone() == (0,)


def run(root, binary, ort):
    root.mkdir(mode=0o700, exist_ok=True)
    if not root.is_absolute() or root.stat().st_mode & 0o777 != 0o700 or any(root.iterdir()):
        raise ValueError("Empty private fixture directory required")
    pins = json.loads((ROOT/"release/v1/p06-rca-evidence.json").read_text())["parity"]["pin"]
    for p, pin in ((binary, pins["local_extractor"]), (ort, pins["native_ort_library"])):
        with p.open("rb") as f:
            if hashlib.file_digest(f,"sha256").hexdigest() != pin:
                raise ValueError("Frozen local native component mismatch")
    with scorer(root,binary,ort) as sock:
        for i in range(1, SCORE_CASES//2 + 1):
            assert call(sock, f"/api/classes?page={i}&size=20", f"{i:032x}") == 204
        assert call(sock, "/api/classes", f"{9000:032x}", missing_header=True) == 400

    # Replay one already journaled result from the durable outbox. The new
    # process must emit it without changing the canonical request outcome.
    with contextlib.closing(sqlite3.connect(root/"receipts.db")) as db, db:
        rid = f"{1:032x}"
        db.execute("INSERT INTO https_outbox(rid,data,conflict) SELECT request_id,data,conflicted FROM receipts WHERE request_id=?", (rid,))
        buffered = db.execute("SELECT data FROM https_outbox").fetchone()[0]
        assert "features" not in json.loads(buffered) and CANARY not in buffered
    with scorer(root,binary,ort) as sock:
        for i in range(SCORE_CASES//2 + 1, SCORE_CASES + 1):
            assert call(sock, f"/api/classes?page={i}&size=20", f"{i:032x}") == 204
        unicode_target = "/api/classes?topic=" + quote("Học thuật") + "&note=" + CANARY
        assert call(sock, unicode_target, f"{SCORE_CASES+1:032x}") == 204
    audit_privacy(root)

    correlated = root/"proof"
    correlated.mkdir(mode=0o700)
    files = Files(correlated)
    try:
        for i in range(PROOF_REQUESTS):
            f = fixture(i)
            f.bind_target(f"/api/classes?page={i+1}&size=20", f"{i+1:032x}")
            f.lua[1] = str(i)
            f.route = f.edge["uri_path"] = f.audit["uri_path"] = "/api/classes"
            files.add("edge",f.edge)
            files.add("lua",f.lua)
        files.pipeline.tick(f.material,f.now)
        files.restart()
        for i in range(PROOF_REQUESTS):
            f = fixture(i)
            f.bind_target(f"/api/classes?page={i+1}&size=20", f"{i+1:032x}")
            f.route = f.edge["uri_path"] = f.audit["uri_path"] = "/api/classes"
            files.add("eve",f.eve)
            files.add("audit",f.audit)
        files.pipeline.tick(f.material,f.now)
        rows = files.rows()
        matches = {r["request_id"]:r["tx_id"] for r in rows if r.get("status") == "MATCHED"}
        assert matches == {f"{i+1:032x}":i for i in range(PROOF_REQUESTS)}
    finally:
        files.pipeline.close()

    old = (datetime.now(timezone.utc) - timedelta(seconds=6)).isoformat()
    with (root/"edge.jsonl").open("x") as stream:
        for i in range(1, SCORE_CASES+5):
            rid = f"{i:032x}"
            leg = "signed" if i <= SCORE_CASES+1 else ["direct","edge_non_api","unknown"][i-SCORE_CASES-2]
            path = {"direct":"/api/students", "edge_non_api":"/index.html"}.get(leg,"/api/classes")
            event = dict(timestamp=old, request_id=rid, event_id=f"r51-main-{rid}", http_method="GET",
                         uri_path=path, status=200, observation_leg=leg, dispatch="1234.567")
            if leg == "direct":
                event["query_string"] = "search=" + quote("Tìm kiếm " + CANARY) + "&password=" + PASSWORD_CANARY
            stream.write(json.dumps(event) + "\n")
    print(json.dumps(dict(signed_scored=SCORE_CASES, signed_abstain=1, outside_scope=2, unknown=1,
                          over_scorer_restart=SCORE_CASES, scorer_outbox_replayed=1, proof_matches=PROOF_REQUESTS,
                          transport_rejects=1, scorer_sensitive_persistence=0)))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("root","binary","ort"):
        p.add_argument(key,type=Path)
    try:
        run(**vars(p.parse_args()))
    except Exception as error:
        p.exit(2,f"Local pipeline fixture stopped ({type(error).__name__}). Input values withheld.\n")
