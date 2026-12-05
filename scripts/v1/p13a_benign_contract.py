"""Exercise controlled benign HTTP shapes and compare prior exposure using digests only."""

import argparse
from collections import Counter
from dataclasses import replace
from hashlib import sha256
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, HTTPServer
from itertools import product
import json
import os
from pathlib import Path
from threading import Thread
from urllib.parse import unquote

import pyarrow.parquet as pq

from p07b_build_benign_corpus import CATALOG, Case, build_cases, course_body, query
from p08br21_audit import DATA_SHA, PANEL_SHA, EXPECTED, panel_cases
from p08br2_project import material, origin_view
from p12_data_admit import check_path, privacy, sha


R3_SHA = "03b34612d56e23245272ad58134c58ac0412f5ef56805da6912e78a50de0e019"
TERMS = ("Hội thảo liên trường", "Tài liệu môn học tự chọn", "Thời khóa biểu bổ sung", "Sổ tay thực hành")


def planned_cases():
    for collection, i in product(CATALOG, (83, 97, 113, 132)):
        url = "/api/" + collection
        yield Case(collection + "/list", "GET", query(url, page=i // 10, size=7))
        yield Case(collection + "/detail", "GET", f"{url}/{i}")
        yield Case(collection + "/create", "POST", url, 201, "application/json", course_body(collection, i, False))
        yield Case(collection + "/edit", "PUT", f"{url}/{i}", 200, "application/json", course_body(collection, i, True))
        yield Case(collection + "/remove", "DELETE", f"{url}/{i}", 204)
    for term in TERMS:
        yield Case("student-query", "GET", query("/api/students", search=term, status="ACTIVE", page=2, size=7))
        yield Case("classmate-query", "GET", query("/api/me/academic/classmates", search=term, page=2, size=7))
    # Cover genuine nested reads once per shape. Synthetic IDs never form new groups.
    for collection in ("addresses", "family-members", "emergency-contacts", "post-graduation-contacts"):
        route = f"/api/students/83/{collection}"
        yield Case(collection + "/list", "GET", route)
        yield Case(collection + "/detail", "GET", route + "/11")
    yield Case("completion/read", "GET", "/api/students/83/completion")
    yield Case("audit/read", "GET", "/api/access-logs/83")


def fixture_exchange(cases):
    by_wire = {(c.method, c.target, c.body): c for c in cases}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def handle_fixture(self):
            size = int(self.headers.get("Content-Length", "0"))
            if size > 4096:
                self.send_error(413)
                return
            body = self.rfile.read(size)
            case = by_wire.get((self.command, self.path, body))
            if case is None or (body and self.headers.get_content_type() != "application/json"):
                self.send_error(400)
                return
            if body:
                json.loads(body.decode("utf-8"))
            self.send_response(case.status)
            self.send_header("Content-Length", "0")
            self.end_headers()

        do_GET = do_POST = do_PUT = do_DELETE = handle_fixture

    with HTTPServer(("127.0.0.1", 0), Handler) as fixture:
        thread = Thread(target=fixture.serve_forever, daemon=True)
        thread.start()
        try:
            for case in cases:
                conn = HTTPConnection("127.0.0.1", fixture.server_port, timeout=3)
                try:
                    headers = {"Content-Type": case.media} if case.body else {}
                    conn.request(case.method, case.target, body=case.body or None, headers=headers)
                    response = conn.getresponse()
                    if response.status != case.status or response.read() != b"":
                        raise ValueError("Benign loopback exchange failed")
                finally:
                    conn.close()
        finally:
            fixture.shutdown()
            thread.join()


def exposure(catalog, waf, r2, r3):
    for path, checksum in ((waf, DATA_SHA), (r2, PANEL_SHA), (r3, R3_SHA)):
        check_path(path)
        if sha(path) != checksum:
            raise ValueError("Historical exposure checksum mismatch")
    indexes = {panel: tuple(set() for _ in range(3)) for panel in ("P07B", "R2_FRESH", "R3_FRESH")}
    p07b = list(build_cases())
    r2_rows = [case for case, _ in panel_cases(r2).values()]
    r3_rows = json.loads(r3.read_text())
    if (len(p07b), len(r2_rows), len(r3_rows)) != (1086, 706, 1321):
        raise ValueError("Historical benign denominators changed")
    inputs = {"P07B": [(c.method, c.target) for c in p07b],
              "R2_FRESH": [(c.method, c.target) for c in r2_rows],
              "R3_FRESH": [(c["method"], c["target"]) for c in r3_rows]}
    for panel, rows in inputs.items():
        for method, target in rows:
            for seen, fingerprint in zip(indexes[panel], material(method, target), strict=True):
                seen.add(fingerprint)
    compare = tuple({record[i] for record in catalog} for i in range(3))
    waf_matches = tuple(set() for _ in range(3))
    roles = Counter()
    # Only read the approved four-role Development projection, never a Holdout.
    for block in pq.ParquetFile(waf).iter_batches(columns=["role", "method", "url"], batch_size=4096, use_threads=False):
        cols = block.to_pydict()
        if not set(cols["role"]) <= set(EXPECTED):
            raise ValueError("WAF Development role set changed")
        roles.update(cols["role"])
        for method, url in zip(cols["method"], cols["url"], strict=True):
            target = origin_view(url)
            if target is None:
                raise ValueError("Historical origin-target coverage changed")
            for i, fp in enumerate(material(method, target)):
                if fp in compare[i]:
                    waf_matches[i].add(fp)
    if roles != EXPECTED:
        raise ValueError("WAF Development role denominators changed")
    return dict(indexes, WAF_DEVELOPMENT=waf_matches), dict(roles)


def stage(output, waf, r2, r3):
    check_path(output, directory=True)
    cases = list(planned_cases())
    # Explicitly model collection CRUD as test fixtures, with no application credentials.
    cases = [replace(case, session="CONTROLLED_LOOPBACK") for case in cases]
    fixture_exchange(cases)
    catalog = [material(c.method, c.target) for c in cases]
    exposed, roles = exposure(catalog, waf, r2, r3)
    axes = ("wire", "decoded", "template")
    measurements = {name: {axis: sum(row[i] in pool[i] for row in catalog) for i, axis in enumerate(axes)}
                    for name, pool in exposed.items()}
    overlapping = [any(fp in pool[i] for pool in exposed.values() for i, fp in enumerate(row)) for row in catalog]
    mode_counts = Counter(case.scope for case in cases)
    groups = Counter(row[2] for row in catalog)
    retained = Counter(row[2] for row, excluded in zip(catalog, overlapping, strict=True) if not excluded)

    def kish(counts):
        return round(sum(counts.values()) ** 2 / sum(n * n for n in counts.values()), 3) if counts else 0

    path = output / "benign-contract-metadata.jsonl"
    with path.open("x") as stream:
        for case, keys, excluded in zip(cases, catalog, overlapping, strict=True):
            row = {"label": "BENIGN_CONTROL_ONLY", "method": case.method, "scope": case.scope,
                   "percent_encoded_unicode": not unquote(case.target).isascii(), "utf8_body": not case.body.isascii(),
                   "shape_digests": {axis: key.hex() for axis, key in zip(axes, keys, strict=True)},
                   "overlaps_prior_shape": excluded}
            privacy(row)
            stream.write(json.dumps(row, separators=(",", ":")) + "\n")
    return {"status": "LOOPBACK_SYNTHETIC_CONTROLS_ONLY", "fixture_rows": len(cases), "successful_exchanges": len(cases),
            "positive_rows": 0, "scope_counts": dict(mode_counts), "method_counts": dict(Counter(c.method for c in cases)),
            "percent_encoded_unicode": sum(not unquote(c.target).isascii() for c in cases),
            "template_groups": len(groups), "template_kish": kish(groups),
            "rows_remaining_after_screen": len(cases) - sum(overlapping), "template_kish_remaining": kish(retained),
            "admitted_effective": 0, "waf_development_roles": roles, "pinned_panels": {"P07B": 1086, "R2_FRESH": 706, "R3_FRESH": 1321},
            "overlap_matches": measurements, "metadata_sha256": sha(path),
            "full_exposure_roster": "INCOMPLETE_CAPTURE_TIME_SESSION_AND_COMPARABLE_ABI_LINEAGE"}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("output", "waf", "r2", "r3"):
        p.add_argument("--" + name, required=True, type=Path)
    os.umask(0o077)
    print(json.dumps(stage(**vars(p.parse_args())), indent=2))


if __name__ == "__main__":
    main()
