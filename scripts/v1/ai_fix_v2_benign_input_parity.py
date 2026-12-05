"""Compare the frozen scorer against benign requests through a local NGINX gateway.

Run with a private loopback-only network namespace and the verified NGINX/njs,
native scorer and ONNX Runtime binaries. No credentials or real endpoints are used.
"""

import argparse
import contextlib
from dataclasses import dataclass
import hashlib
import http.client
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import secrets
import socket
import sqlite3
import ssl
import subprocess
import sys
import tempfile
from threading import Thread
import time
from urllib.parse import quote

import numpy as np
import onnxruntime

from p09a_pipeline_fixture import ROOT, scorer

sys.path.insert(0, str(ROOT / "ai-training/contracts/https-shadow-r35"))
from receiver import Scorer, vector_sha
from gateway import render


@dataclass(frozen=True)
class Case:
    method: str
    target: str
    leg: str
    body: bytes | None = None
    unicode: bool = False


SIGNED = "signed"
DIRECT = "direct"
OUTSIDE_SCOPE = "edge_non_api"
UNICODE = quote("Học thuật")
BARE_CATALOG = Case("GET", "/api/classes", SIGNED)
PAGINATED_CATALOG = Case("GET", "/api/classes?page=12&size=20", SIGNED)
LOGIN_VI = Case("POST", "/api/auth/login", SIGNED, b'{"locale":"vi"}')
LOGIN_EN = Case("POST", "/api/auth/login", SIGNED, b'{"locale":"en","theme":"blue"}')
CASES = (
    Case("GET", "/api/auth/csrf", SIGNED),
    Case("GET", "/api/auth/me", SIGNED),
    BARE_CATALOG,
    PAGINATED_CATALOG,
    Case("GET", "/api/classes?size=20&page=12", SIGNED),
    Case("GET", "/api/classes/42", SIGNED),
    LOGIN_VI,
    LOGIN_EN,
    Case("POST", "/api/auth/logout", SIGNED),
    Case("GET", "/api/students", DIRECT),
    Case("GET", "/api/students?name=" + UNICODE, DIRECT, unicode=True),
    Case("GET", "/api/classes?q=" + UNICODE, DIRECT, unicode=True),
    Case("POST", "/api/students", DIRECT, b'{"note":"synthetic"}'),
    Case("PUT", "/api/students/42", DIRECT, b'{"note":"synthetic revision"}'),
    Case("GET", "/", OUTSIDE_SCOPE),
)


class BenignUpstream(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def respond(self):
        size = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(size)
        self.server.observations.append((self.command, self.path, body or None))
        self.send_response(200)
        self.send_header("Content-Length", "0")
        self.end_headers()

    do_GET = do_POST = do_PUT = respond


@contextlib.contextmanager
def upstream():
    with HTTPServer(("127.0.0.1", 8080), BenignUpstream) as server:
        server.observations = []
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            yield server.observations
        finally:
            server.shutdown()
            thread.join()


@contextlib.contextmanager
def gateway(root, scorer_socket, nginx, njs):
    kit = root / "kit"
    kit.mkdir()
    for name in ("https-shadow-mirror.conf", "pbl4-access.conf"):
        (kit / name).symlink_to(ROOT / "security-web/nginx" / name)
    (kit / "proof-probe.js").symlink_to(ROOT / "security-web/tests/njs/proof-probe.js")
    key, cert, tls_key, access = (root / name for name in ("key.json", "cert.pem", "tls.pem", "access.jsonl"))
    key.write_text(json.dumps({"kid": "fixture", "epoch": secrets.token_hex(16), "key": secrets.token_hex(32)}))
    subprocess.run([
        "openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1",
        "-keyout", str(tls_key), "-out", str(cert), "-noenc", "-days", "1", "-subj", "/CN=localhost",
        "-addext", "subjectAltName=IP:127.0.0.1",
    ], check=True, capture_output=True)
    site = f"""server {{
    listen 127.0.0.1:18443 ssl;
    server_name 127.0.0.1;
    ssl_certificate {cert};
    ssl_certificate_key {tls_key};
    location = / {{ return 200; }}
    location /api/ {{
        proxy_pass http://127.0.0.1:8080;
    }}
}}
"""
    site = render(site, kit, key, '""', access, scorer_socket)
    config = root / "nginx.conf"
    config.write_text(f"""load_module {njs};
user root root;
master_process off;
daemon off;
pid {root}/nginx.pid;
error_log {root}/nginx.log error;
events {{ worker_connections 32; }}
http {{
    access_log off;
    client_body_temp_path {root}/client_body;
    proxy_temp_path {root}/proxy;
    fastcgi_temp_path {root}/fastcgi;
    uwsgi_temp_path {root}/uwsgi;
    scgi_temp_path {root}/scgi;
    {site}
}}
""")
    command = [str(nginx), "-c", str(config), "-p", str(root)]
    subprocess.run([*command, "-t"], check=True)
    tls = ssl.create_default_context(cafile=str(cert))
    with subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as process:
        try:
            for _ in range(100):
                if process.poll() is not None:
                    raise RuntimeError("Local NGINX exited during startup")
                try:
                    request(Case("GET", "/", OUTSIDE_SCOPE), tls)
                    break
                except ConnectionRefusedError:
                    time.sleep(0.025)
            else:
                raise RuntimeError("Local NGINX startup timeout")
            yield access, tls
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=3)


def request(case, tls):
    headers = {"Content-Type": "application/json"} if case.body is not None else {}
    with contextlib.closing(http.client.HTTPSConnection("127.0.0.1", 18443, timeout=3, context=tls)) as connection:
        connection.request(case.method, case.target, body=case.body, headers=headers)
        with connection.getresponse() as response:
            response.read()
            if response.status != 200:
                raise RuntimeError(f"Fixture upstream returned HTTP {response.status}")


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def wait_for_edge(access, count):
    for _ in range(120):
        if access.read_bytes().count(b"\n") == count:
            return
        time.sleep(0.025)
    raise RuntimeError("Timed out waiting for the fixture edge observation")


def verify(root, access, observations, binary, ort, model, identity):
    api_cases = [case for case in CASES if case.leg != OUTSIDE_SCOPE]
    assert observations == [(case.method, case.target, case.body) for case in api_cases]
    edges = [json.loads(line) for line in access.read_text().splitlines()]
    assert len(edges) == len(api_cases)
    with contextlib.closing(sqlite3.connect(root / "receipts.db")) as db:
        receipts = {rid: json.loads(row) for rid, row in db.execute("SELECT request_id, data FROM receipts")}
        assert db.execute("SELECT count(*) FROM https_outbox").fetchone() == (0,)
    journal = [json.loads(line) for line in (root / "ai.jsonl").read_text().splitlines()]
    markers = [row["request_id"] for row in journal if row.get("kind") == "input-receipt-1"]
    scored = {row["request_id"]: row for row in journal if row.get("status") == "SCORED"}
    assert len(journal) == len(markers) + len(scored) == 2 * len(receipts)
    assert len(set(markers)) == len(markers) and set(markers) == set(scored) == set(receipts)
    assert all(row.get("status") == "SCORED" and "features" not in row for row in receipts.values())
    assert all("features" not in row and "target" not in row for row in journal)

    maximum_onnx_delta = 0.0
    result_hashes = {}
    unicode_reference = 0
    reference_worker = Scorer(binary, model, identity["sha256"], ort)
    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    session = onnxruntime.InferenceSession(str(model), sess_options=options, providers=["CPUExecutionProvider"])
    try:
        assert reference_worker.score("GET", "/api/health") is not None
        for case, edge in zip(api_cases, edges, strict=True):
            rid = edge["request_id"]
            assert edge["observation_leg"] == case.leg and case.method == edge["http_method"]
            if case.leg == DIRECT:
                assert rid not in receipts
                if case.unicode:
                    assert reference_worker.score(case.method, case.target) is None
                    assert reference_worker.last_abstain_reason == "UNVALIDATED_DECODED_UNICODE"
                    unicode_reference += 1
                continue
            expected = reference_worker.score(case.method, case.target)
            assert expected is not None
            features, score, _ = expected
            feature_hash = vector_sha(features)
            result_hashes[case] = feature_hash
            assert receipts[rid]["vector_sha256"] == feature_hash
            assert receipts[rid]["score"] == scored[rid]["score"] == score
            assert scored[rid]["model_sha256"] == identity["sha256"] and scored[rid]["enforcement"] is False
            onnx_score = float(session.run(["score"], {"input": np.asarray([features], dtype=np.float32)})[0][0])
            maximum_onnx_delta = max(maximum_onnx_delta, abs(onnx_score - score))
            threshold = scored[rid]["threshold"]
            assert threshold == identity["threshold"]
            assert (onnx_score > threshold) == (score > threshold)
    finally:
        reference_worker.close()
    assert len(result_hashes) == len(receipts) == sum(case.leg == SIGNED for case in CASES)
    assert result_hashes[BARE_CATALOG] != result_hashes[PAGINATED_CATALOG]
    assert result_hashes[LOGIN_VI] == result_hashes[LOGIN_EN]
    assert maximum_onnx_delta == 0.0
    return {
        "all_https_responses_200": len(CASES),
        "signed_vector_hash_and_score_matches": len(receipts),
        "signed_input_markers": len(markers),
        "signed_journal_scores": len(scored),
        "direct_excluded_from_mirror": sum(case.leg == DIRECT for case in CASES),
        "static_outside_ai_scope": sum(case.leg == OUTSIDE_SCOPE for case in CASES),
        "valid_percent_encoded_unicode_excluded_on_direct_and_abstained_in_standalone": unicode_reference,
        "max_python_onnx_vs_native_score_delta": maximum_onnx_delta,
        "identical_scores_for_distinct_benign_login_bodies": True,
        "signed_above_threshold": sum(row["score"] > identity["threshold"] for row in scored.values()),
        "vector_payload_persistence": 0,
        "outbox_pending_rows": 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("nginx", "njs", "binary", "ort"):
        parser.add_argument("--" + arg, type=Path, required=True)
    parser.add_argument("--native-sha256", help="Pinned checksum if using a fresh baseline source build")
    args = parser.parse_args()
    if {name for _, name in socket.if_nameindex()} != {"lo"}:
        raise SystemExit("Run inside a new network namespace with only loopback available")
    os.umask(0o077)
    pins = json.loads((ROOT / "release/v1/p06-rca-evidence.json").read_text())["parity"]["pin"]
    slot_root = ROOT / "ai-training/contracts/quality-freeze-r37"
    slots = json.loads((slot_root / "slots.json").read_text())
    identity = slots["slots"][slots["default"]]
    model = slot_root / identity["model"]
    native_sha = args.native_sha256 or pins["local_extractor"]
    for path, expected in ((args.binary, native_sha), (args.ort, pins["native_ort_library"]), (model, pins["onnx"])):
        assert sha(path) == expected, f"Frozen artifact checksum mismatch for {path.name}"
    with tempfile.TemporaryDirectory(prefix="ws-r37-parity-", dir="/dev/shm") as directory:
        root = Path(directory)
        with upstream() as observations, scorer(root, args.binary, args.ort) as sock:
            with gateway(root, sock, args.nginx, args.njs) as (access, tls):
                expected_edges = 0
                for case in CASES:
                    request(case, tls)
                    if case.leg != OUTSIDE_SCOPE:
                        expected_edges += 1
                        wait_for_edge(access, expected_edges)
        result = verify(root, access, observations, args.binary, args.ort, model, identity)
    result["nginx"] = subprocess.run([str(args.nginx), "-v"], check=True, capture_output=True, text=True).stderr.strip()
    result["model_sha256"] = pins["onnx"]
    result["native_sha256"] = native_sha
    result["ort_sha256"] = pins["native_ort_library"]
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
