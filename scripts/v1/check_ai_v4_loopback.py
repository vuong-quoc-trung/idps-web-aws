"""Exercise both Student API legs with locked V4 over a private benign lab only."""
import argparse
from collections import Counter
from contextlib import closing
import json
import os
from pathlib import Path
import socket
import sqlite3
import sys
import subprocess
import tempfile
import time
from unittest.mock import patch

import ai_fix_v2_benign_input_parity as baseline
from ai_real_benign_loopback import cases, request
from train_ai_v4 import ABI, DIM, ROOT

def render_both_legs(base, kit, key, key_gid, edge_log, scorer_socket):
    # This renderer exists only inside the private lab. It preserves the signed
    # proof and changes neither the real gateway nor its release configuration.
    site = baseline_render(base, kit, key, key_gid, edge_log, scorer_socket)
    needle = "if ($r48_observed = 1) { return 418; }"
    if site.count(needle) != 1:
        raise ValueError("Frozen gateway changed")
    return site.replace(needle, needle + """
        set $r35_id $request_id;
        set $r35_method $request_method;
        set $r35_target $request_uri;
        set $r35_dispatch $msec;
        set $r35_api 1;
        mirror /_idps_https_projection;
        mirror_request_body off;
    """)


baseline_render = baseline.render


def capture(nginx, njs, model, lock, projector, binary, ort):
    model_sha256 = baseline.sha(model)
    if lock["model_sha256"] != model_sha256 or lock["operator"] != ">" or model.stat().st_mode & 0o777 != 0o600:
        raise ValueError("Private V4 lock validation failed")
    identity = {"version":"v4-hgb-uri100-utf8", "abi":ABI, "sha256":model_sha256, "threshold":lock["threshold"]}
    with (
        tempfile.TemporaryDirectory(prefix="ws-v4-loopback-", dir="/dev/shm") as tmp,
        patch.object(baseline, "render", render_both_legs),
    ):
        root = Path(tmp)
        sock = root / "v4.sock"
        sqlite_file = root / "receipts.db"
        journal_file = root / "results.jsonl"
        serve = ROOT / "ai-training/contracts/https-model-r36/serve.py"
        command = [
            sys.executable, str(serve), "--socket", str(sock), "--database", str(sqlite_file),
            "--journal", str(journal_file), "--binary", str(binary), "--ort", str(ort),
            "--v4-projector", str(projector), "--v4-onnx", str(model), "--lineage", "isolated-v4-benign",
        ]
        with subprocess.Popen(command) as scorer:
            try:
                deadline = time.monotonic() + 10
                while not sock.exists():
                    if scorer.poll() is not None or time.monotonic() >= deadline:
                        raise RuntimeError("Private scorer did not start")
                    time.sleep(0.03)
                rows = list(cases())
                baseline.BenignUpstream.do_DELETE = baseline.BenignUpstream.respond
                with baseline.upstream() as seen:
                    with baseline.gateway(root, sock, nginx, njs) as (access, tls):
                        port_roster = {}
                        for index, case in enumerate(rows, 1):
                            port = request(case, tls)
                            if port in port_roster:
                                raise ValueError("Repeated port in roster")
                            port_roster[port] = case
                            baseline.wait_for_edge(access, index)
                        edges = [json.loads(line) for line in access.read_text().splitlines()]
                if seen != [(case.method, case.target, case.body) for case in rows]:
                    raise ValueError("Unexpected application fixture input")
                deadline = time.monotonic() + 8
                while len(journal_file.read_bytes().splitlines()) < 2 * len(rows):
                    if scorer.poll() is not None or time.monotonic() >= deadline:
                        raise RuntimeError("Private scorer did not drain the cohort")
                    time.sleep(0.03)
            finally:
                if scorer.poll() is None:
                    scorer.terminate()
                    try:
                        scorer.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        scorer.kill()
                        scorer.wait()
            if scorer.returncode:
                raise RuntimeError("Private scorer exited unsuccessfully")
        expected = {}
        for row in edges:
            case = port_roster.pop(int(row["src_port"]))
            rid = row["request_id"]
            if (rid in expected or row["observation_leg"] != case.leg
                    or row["http_method"] != case.method):
                raise ValueError("V4 request identity differs at edge")
            expected[rid] = case
        projected, markers, fp = Counter(), set(), 0
        for row in map(json.loads,journal_file.read_text().splitlines()):
            rid = row["request_id"]
            if rid not in expected or any(k in row for k in ("features","target","raw_uri","body","cookie","token","password")):
                raise ValueError("Unexpected receipt content")
            if row.get("kind") == "input-receipt-1":
                if rid in markers:
                    raise ValueError("Duplicate input marker")
                markers.add(rid)
                continue
            case = expected[rid]
            projected["received"] += 1
            projected[case.leg+"/"+row["status"]] += 1
            if case.unicode:
                projected["unicode/"+row["status"]] += 1
            if row["status"] == "SCORED":
                fp += row["score"] > identity["threshold"]
            if row["enforcement"] or row["schema"] != ABI:
                raise ValueError("V4 journal contract mismatch")
        with closing(sqlite3.connect(sqlite_file.as_uri()+"?mode=ro", uri=True)) as db:
            receipts, forbidden = db.execute("""SELECT count(*), count(*) FILTER(WHERE
                json_type(data,'$.features') IS NOT NULL OR json_type(data,'$.target') IS NOT NULL
                OR json_type(data,'$.body') IS NOT NULL OR json_type(data,'$.cookie') IS NOT NULL
                OR json_type(data,'$.token') IS NOT NULL) FROM receipts""").fetchone()
            pending = db.execute("SELECT count(*) FROM https_outbox").fetchone()[0]
        if port_roster or len(markers)!=len(rows) or receipts!=len(rows) or forbidden or pending:
            raise ValueError("V4 receipt and privacy accounting failed")
        return dict(scope="LOCAL_NGINX_STUDENT_CONTRACT_NATIVE_V4_SERVE_AND_REAL_JOURNAL_DRAIN",
                    abi=ABI,dimension=DIM,model_sha256=model_sha256,request_count=len(rows),
                    edge_count=len(expected),input_markers=len(markers),sqlite_receipts=receipts,
                    sqlite_rows_with_monitored_private_keys=forbidden,pending_outbox=pending,
                    dispositions=dict(projected),false_positives=fp,
                    limitations=["temporary lab renderer","contract stub","no PostgreSQL/API/DOM acceptance"])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("nginx","njs","directory","projector","binary","ort"):
        parser.add_argument("--"+name, type=Path, required=True)
    options=parser.parse_args()
    if {name for _,name in socket.if_nameindex()} != {"lo"}:
        parser.exit(2,"Private loopback namespace required\n")
    os.umask(0o077)
    try:
        print(json.dumps(capture(options.nginx,options.njs,options.directory/"candidate.onnx",
                                 json.loads((options.directory/"candidate-lock.json").read_bytes()),
                                 options.projector,options.binary,options.ort),indent=2))
    except (ValueError, OSError, RuntimeError) as exc:
        parser.exit(2,f"Private V4 cohort failed ({type(exc).__name__})\n")
