"""Measure frozen R37 coverage on benign HTTPS controls in a loopback namespace."""

import argparse
from collections import Counter
import contextlib
import http.client
import json
import os
from pathlib import Path
import socket
import sqlite3
import tempfile
from urllib.parse import urlencode

from ai_fix_v2_benign_input_parity import (
    BenignUpstream, Case, DIRECT, ROOT, SIGNED, gateway, scorer, sha, upstream, wait_for_edge,
)
from ai_real_detection_accounting import SCHEMA, account


def cases():
    for collection in ("classes", "faculties", "majors", "training-programs"):
        for page in range(1, 7):
            query = urlencode({"page": page, "size": 10})
            yield Case("GET", f"/api/{collection}?{query}", SIGNED)
    for _ in range(6):
        yield Case("POST", "/api/auth/logout", SIGNED)
    for index, term in enumerate((
        "Toán cơ bản", "Đại số", "Hóa học", "Địa lý", "Lịch sử", "Âm nhạc",
        "Kỹ thuật", "Tin học", "Giao thông", "Y tế công cộng", "Vật lý", "Văn học",
    )):
        query = urlencode({"search": term, "page": index // 4 + 1, "size": 10})
        yield Case("GET", f"/api/students?{query}", DIRECT, unicode=True)
    for collection in ("classes", "faculties"):
        for sample in range(1, 4):
            body = json.dumps({"name": "Nhóm thực hành", "code": f"DEMO-{sample}"}).encode()
            path = f"/api/{collection}"
            yield Case("POST", path, DIRECT, body)
            yield Case("PUT", f"{path}/{sample}", DIRECT, body)
            yield Case("DELETE", f"{path}/{sample}", DIRECT)


def request(case, tls):
    headers = {"Content-Type": "application/json"} if case.body is not None else {}
    client = http.client.HTTPSConnection("127.0.0.1", 18443, timeout=3, context=tls)
    with contextlib.closing(client):
        client.connect()
        port = client.sock.getsockname()[1]
        client.request(case.method, case.target, body=case.body, headers=headers)
        with client.getresponse() as response:
            response.read()
            if response.status != 200:
                raise ValueError("Unexpected contract-stub response")
    return port


def private_capture(args, pins):
    BenignUpstream.do_DELETE = BenignUpstream.respond
    expected = list(cases())
    with tempfile.TemporaryDirectory(prefix="ws-real-benign-", dir="/dev/shm") as tmp:
        root = Path(tmp)
        pending = {}
        with upstream() as observed, scorer(root, args.binary, args.ort) as sock:
            with gateway(root, sock, args.nginx, args.njs) as (access, tls):
                for count, case in enumerate(expected, 1):
                    port = request(case, tls)
                    if port in pending:
                        raise ValueError("Client roster contains a duplicate port")
                    pending[port] = case
                    wait_for_edge(access, count)
        if observed != [(case.method, case.target, case.body) for case in expected]:
            raise ValueError("Upstream contract did not receive exact benign cohort")

        roster = {}
        for line in access.read_text().splitlines():
            edge = json.loads(line)
            case = pending.pop(int(edge["src_port"]))
            rid = edge["request_id"]
            if rid in roster or (case.leg, case.method) != (edge["observation_leg"], edge["http_method"]):
                raise ValueError("Edge cohort identity mismatch")
            roster[rid] = case
        if pending:
            raise ValueError("Some client requests have no distinct edge observation")

        markers, outcomes = [], []
        disallowed = {"features", "target", "raw_uri", "body", "cookie", "token", "authorization", "password"}
        for line in (root / "ai.jsonl").read_text().splitlines():
            row = json.loads(line)
            if row["model_sha256"] != pins["onnx"] or disallowed.intersection(row):
                raise ValueError("Unexpected journal result or private data")
            rid = row["request_id"]
            if row.get("kind") == "input-receipt-1":
                markers.append(rid)
                continue
            status = row["status"]
            if row.get("enforcement") is not False or row["threshold"] != .7664756774902344:
                raise ValueError("Advisory threshold or enforcement contract changed")
            outcomes.append({"request_id": rid, "status": status,
                             "above_threshold": row["score"] > row["threshold"] if status == "SCORED" else None})
        if sorted(markers) != sorted(row["request_id"] for row in outcomes):
            raise ValueError("Journal input and result counts do not reconcile")

        with contextlib.closing(sqlite3.connect((root / "receipts.db").as_uri() + "?mode=ro", uri=True)) as db:
            stored = [json.loads(row[0]) for row in db.execute("SELECT data FROM receipts")]
            outbox = db.execute("SELECT count(*) FROM https_outbox").fetchone()[0]
        if outbox or len(stored) != len(outcomes) or any(disallowed.intersection(row) for row in stored):
            raise ValueError("SQLite did not preserve the receipt contract")

    # Mark both legs eligible for the proposed acceptance denominator. DIRECT is
    # explicitly out of scope in the frozen runtime even when the edge observed it.
    received = {row["request_id"] for row in outcomes}
    cohort = {
        "schema": SCHEMA,
        "roster": [{"request_id": rid, "leg": case.leg.upper(), "unicode": case.unicode, "eligible": True}
                   for rid, case in roster.items()],
        "receipts": outcomes + [{"request_id": rid, "status": "OUT_OF_SCOPE", "above_threshold": None}
                                for rid, case in roster.items() if case.leg == DIRECT
                                and rid not in received],
        "alerts": {"DB": [], "API": [], "CHROMIUM": []},
    }
    counts = account(cohort)
    return {
        "scope": "LOCAL_NGINX_GATEWAY_FROZEN_R37_WITH_STUDENT_CONTRACT_STUB",
        "component_checksums": {"native_scorer": pins["local_extractor"], "ort": pins["native_ort_library"],
                                "model": pins["onnx"]},
        "request_methods": dict(Counter(case.method for case in expected)),
        "request_and_edge_join": "ephemeral client TCP source port and exact method",
        "stage_assessed": "HTTPS edge through scorer journal",
        "stage_not_observed": ["DB", "API", "CHROMIUM"],
        "upstream_body_checks": sum(case.body is not None for case in expected),
        "input_markers": len(markers),
        "sqlite_receipts": len(stored),
        "sqlite_rows_with_monitored_private_keys": 0,
        "sqlite_outbox_pending": outbox,
        "coverage": counts["groups"],
        "coverage_gate": counts["gates"]["scoring_coverage"],
        "observed_above_threshold": counts["alerts"]["eligible_above_threshold"],
        "cohort_integrity": counts["integrity"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("nginx", "njs", "binary", "ort"):
        parser.add_argument("--" + arg, type=Path, required=True)
    args = parser.parse_args()
    if {name for _, name in socket.if_nameindex()} != {"lo"}:
        parser.exit(2, "Run in a private network namespace with only loopback available.\n")
    os.umask(0o077)
    pins = json.loads((ROOT / "release/v1/p06-rca-evidence.json").read_text())["parity"]["pin"]
    model = ROOT / "ai-training/contracts/quality-freeze-r37/release/finalist.onnx"
    for path, digest in ((args.binary, pins["local_extractor"]), (args.ort, pins["native_ort_library"]),
                         (model, pins["onnx"])):
        if sha(path) != digest:
            parser.exit(2, "Frozen component checksum mismatch.\n")
    try:
        print(json.dumps(private_capture(args, pins), indent=2, sort_keys=True))
    except (KeyError, ValueError, OSError, RuntimeError) as exc:
        parser.exit(2, f"Benign loopback failed ({type(exc).__name__}). Request contents withheld.\n")


if __name__ == "__main__":
    main()
