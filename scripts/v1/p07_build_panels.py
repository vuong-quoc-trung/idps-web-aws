"""Build reproducible benign research lineage and optional WAF development arrays."""
import argparse
from collections import Counter
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlencode, quote, unquote
import zipfile

from p07_seal_holdout import ROOT, digest, leakage, read_rows, sha

ABI = "idps-uri100-raw-ascii-r26-v1"
CONTRACTS = ROOT / "ai-training/contracts"
R37 = CONTRACTS / "quality-freeze-r37"
WINDOW = {"from": "2026-12-04T00:00:00Z", "until": "2026-12-04T00:01:00Z"}


def scenarios():
    query = urlencode({"search": "Khoa Công nghệ", "page": 0, "size": 20})
    # Request descriptors and mock outcomes use an owned fixture oracle.
    # The bodies are represented as media categories, never stored or sent.
    return [
        ("catalog", "GET", "/api/classes?page=0&size=10", "NONE", 200),
        ("catalog", "GET", "/api/faculties", "NONE", 200),
        ("catalog", "GET", "/api/training-programs?size=10&page=2", "NONE", 200),
        ("catalog", "GET", "/api/majors/4", "NONE", 200),
        ("catalog", "GET", "/api/profile-options", "NONE", 200),
        ("search", "GET", "/api/students?" + query, "NONE", 200),
        ("search", "GET", "/api/majors?search=" + quote("Đà Nẵng"), "NONE", 200),
        ("search", "GET", "/api/training-programs?search=Data+Science", "NONE", 200),
        ("search", "GET", "/api/students?search=" + quote("Cơ sở dữ liệu"), "NONE", 200),
        ("catalog-write", "POST", "/api/faculties", "JSON", 201),
        ("catalog-write", "PUT", "/api/faculties/4", "JSON", 200),
        ("catalog-write", "DELETE", "/api/faculties/4", "NONE", 204),
        ("profile", "GET", "/api/me/profile", "NONE", 200),
        ("profile", "PUT", "/api/me/profile", "JSON", 200),
        ("identity", "GET", "/api/auth/csrf", "NONE", 200),
        ("identity", "POST", "/api/auth/login", "FORM", 204),
        ("identity", "GET", "/api/auth/me", "NONE", 200),
        ("identity", "POST", "/api/auth/logout", "NONE", 204),
        ("bootstrap", "GET", "/api/auth/me", "NONE", 401),
        ("multipart", "POST", "/catalog/preview", "MULTIPART", 200),
        ("form", "POST", "/catalog/preview", "FORM", 200),
    ]


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def native_score(cases, scorer, ort_lib):
    """Run the frozen native scorer on local synthetic targets only."""
    import numpy as np
    with (R37 / "release/manifest.json").open() as file:
        pinned = json.load(file)
    model = R37 / "release/finalist.onnx"
    assert sha(model) == pinned["model_sha256"] and pinned["operator"] == ">"
    historical = json.loads((ROOT / "release/v1/p06-rca-evidence.json").read_text())
    for path, name in ((scorer, "local_extractor"), (ort_lib, "native_ort_library")):
        if sha(path) != historical["parity"]["pin"][name]:
            raise ValueError("scorer or ORT does not match frozen P06 readback")
    requests = [{"schema": ABI, "mode": "HTTPS_EDGE_SHADOW", "method": m, "target": target}
                for _, m, target, _, _ in cases]
    result = subprocess.run([scorer, "--https-shadow", model, pinned["model_sha256"], ort_lib],
                            input="".join(json.dumps(r) + "\n" for r in requests),
                            text=True, capture_output=True, check=True, timeout=30)
    out = [json.loads(line) for line in result.stdout.splitlines()]
    if len(out) != len(cases):
        raise ValueError("missing scorer outcome")
    # Match receiver.vector_sha: little-endian f32, canonical positive zero.
    for row in out:
        if row["status"] == "SCORED":
            vector = np.asarray(row["features"], dtype="<f4")
            vector[vector == 0] = 0.
            row["vector_digest"] = hashlib.sha256(vector.tobytes()).hexdigest()
    return out, pinned["threshold"]


def suricata_controls(out, binary, support):
    from check_rule_quality_benign import replay
    from gateway import observed_label

    bodies = {
        "NONE": ("", b""),
        "JSON": ("application/json", '{"name":"Khoa Công nghệ","active":true}'.encode()),
        "FORM": ("application/x-www-form-urlencoded", urlencode({"topic": "Cơ sở dữ liệu"}).encode()),
        "MULTIPART": ("multipart/form-data; boundary=benign",
                      b'--benign\r\nContent-Disposition: form-data; name="title"\r\n\r\nCourse catalog\r\n--benign--\r\n'),
    }
    cases = [(str(i), method, target, status, *bodies[media])
             for i, (_, method, target, media, status) in enumerate(scenarios())]
    signed = {i for i, (_, m, target, *_rest) in enumerate(cases) if observed_label(m, target)}
    sensor_cases = [c for c in cases if c[2].startswith("/api/")]
    signed_indices = {i for i, (key, *_) in enumerate(sensor_cases) if int(key) in signed}
    sensor = replay(binary, support, sensor_cases, signed_indices)
    parsers = replay(binary, support, [c for c in cases if not c[2].startswith("/api/")], ())
    lineage = [row for row in read_rows(out / "benign-lineage.jsonl") if row["gate"] == "G03"]
    observed = set(sensor["cases"])
    predictions = []
    for i, row in enumerate(lineage):
        seen = str(i) in observed
        if seen != (row["in_scope"] == "IN_SCOPE"):
            raise ValueError("Suricata control not accounted at the expected observation point")
        predictions.append(dict(id=row["sample_id"], observed=seen, predicted=False if seen else None,
                                status="COMPLETE" if seen else "OUTSIDE_SCOPE"))
    output = out / "suricata-benign-predictions.json"
    output.write_text(json.dumps(predictions, indent=2) + "\n")
    return {"post_tls_api_controls":sensor, "parser_only_controls":parsers,
            "prediction_sha256":sha(output)}


def controls(out, scorer, ort_lib):
    sys.path.insert(0, str(ROOT / "security-web/deploy/aws-r48"))
    from gateway import observed_label
    cases = scenarios()
    observed, threshold = native_score(cases, scorer, ort_lib)
    prepared = []
    scores = []
    source = sha(Path(__file__))
    for i, (case, actual) in enumerate(zip(cases, observed, strict=True)):
        family, method, target, media, status = case
        identity = digest(f"p07-student-20261204:{i}:{canonical(case)}")
        signed = bool(observed_label(method, target))
        api = target.startswith("/api/")
        # Shared simulated capture scenarios, not human sessions.
        fingerprints = {"namespace": digest("p07-public-synthetic-cross-panel-v1"),
                        "exact": digest(canonical(case)), "source": digest("WS_STUDENT_CONTROL_1"),
                        "session": digest("mock-session:" + family), "capture_group": digest("mock-group:" + family),
                        "template": digest("mock-template:" + family),
                        "near_bands": [digest(f"mock-near-{j}:" + family) for j in range(4)],
                        "vector": actual.get("vector_digest")}
        for gate in ("G03", "G06"):
            sample_id = digest(f"{gate}:{identity}")
            prepare = dict(schema_version="evaluation-lineage-2", sample_id=sample_id,
                           source_artifact_sha256=source, gate=gate, unit="REQUEST", unit_id=identity,
                           task="RULE_DETECTION" if gate == "G03" else "AI_REQUEST_ANOMALY",
                           feature_abi=None if gate == "G03" else ABI, source_label="BENIGN",
                           research_label="BENIGN", label_basis="CONTROLLED_FIXTURE",
                           permission_ref=digest("P07-owner-authorized-controlled-benign-fixtures"),
                           adjudication_ref=digest("P07-synthetic-scenario-oracle-v1:" + identity),
                           reviewer_refs=[], independent_review=False, role="BENIGN_HARD_NEGATIVE",
                           source_kind="CONTROLLED", collection_window=WINDOW,
                           fingerprints={**fingerprints, "vector": fingerprints["vector"] if gate == "G06" else None},
                           in_scope="IN_SCOPE" if (api if gate == "G03" else signed) else "OUTSIDE_SCOPE",
                           observable_at="AFTER_REQUEST" if gate == "G03" else "AT_DISPATCH",
                           admission_reason="CONTROLLED_BENIGN_REGRESSION")
            prepared.append({"lineage":prepare, "control":{"family":family, "method":method, "media":media,
                             "mock_status":status, "route_leg":"SIGNED" if signed else "DIRECT" if api else "PARSER_ONLY",
                             "percent_encoded_unicode":not unquote(target).isascii()}})
            if gate == "G06":
                usable = signed and actual["status"] == "SCORED"
                scores.append(dict(id=sample_id, observed=signed, predicted=(actual["score"] > threshold) if usable else None,
                                   status=actual["status"] if signed else "OUTSIDE_SCOPE"))
    out.mkdir(parents=True, exist_ok=True)
    lineage = out / "benign-lineage.jsonl"
    lineage.write_text("".join(canonical(i["lineage"]) + "\n" for i in prepared))
    catalog = out / "benign-catalog.jsonl"
    score_path = out / "r37-benign-predictions.json"
    catalog.write_text("".join(canonical({"sample_id":i["lineage"]["sample_id"], **i["control"]})+"\n"
                                                    for i in prepared))
    score_path.write_text(json.dumps(scores, indent=2) + "\n")
    read_rows(lineage)
    return {"requests":len(cases),"lineage_rows":len(prepared),"groups":len({c[0] for c in cases}),
            "projector_outcomes_all_controls":dict(Counter(r["status"] for r in observed)),
            "encoded_unicode":sum(i["control"]["percent_encoded_unicode"] for i in prepared)//2,
            "files":{p.name:sha(p) for p in (catalog, lineage, score_path)}}


def publisher(root, destination):
    """Materialize only previously approved publisher development vectors outside Git."""
    import numpy as np
    from p07_evaluate import evaluate

    sys.path.insert(0, str(R37))
    from cohort import PLAN, load, r36
    import onnx

    if destination.resolve().is_relative_to(ROOT):
        raise ValueError("publisher numerical derivative must be staged outside Git")
    x, class_counts, _, groups, hold, tuning, labels, tuner_groups, role = load(root)
    splits = {
        "TRAIN": (x[~hold], class_counts[~hold], groups[~hold]),
        "VALIDATION": (tuning[role < 2], np.eye(2, dtype=np.int64)[labels[role < 2]], tuner_groups[role < 2]),
        "CAL_FIT": (tuning[role == 2], np.eye(2, dtype=np.int64)[labels[role == 2]], tuner_groups[role == 2]),
        "CAL_OP": (tuning[role == 3], np.eye(2, dtype=np.int64)[labels[role == 3]], tuner_groups[role == 3]),
    }
    destination.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (os.fdopen(os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as private_file,
          zipfile.ZipFile(private_file, "w", compression=zipfile.ZIP_DEFLATED) as file):
        for split, (vectors, counts, lineage) in splits.items():
            for name, d in (("features",vectors),("label_counts",counts),("component",lineage)):
                stream = io.BytesIO()
                np.save(stream, d, allow_pickle=False)
                file.writestr(zipfile.ZipInfo(f"{split}_{name}.npy"), stream.getvalue(), compress_type=zipfile.ZIP_DEFLATED)
    model_path = R37 / "release/finalist.onnx"
    pin = json.loads((R37 / "release/manifest.json").read_text())
    assert pin["model_sha256"] == sha(model_path)
    model = onnx.load(model_path)
    vectors, counts, lineage = splits["VALIDATION"]
    y = counts[:, 1]
    decisions = r36.ort_scores(model, vectors).astype("float64") > pin["threshold"]
    probs = r36.ort_scores(model, vectors, "publisher_probability")
    rows = [dict(label="POSITIVE" if label else "BENIGN", group=int(g), scope="IN_SCOPE", observed=True,
                 status="SCORED", predicted=bool(pred), probability=float(prob), target=True)
            for label, g, pred, prob in zip(y, lineage, decisions, probs, strict=True)]
    report = evaluate(rows, "G06")
    report["basis"] = "HISTORICAL_WAF_SELECT_PRECOMPUTED_VECTORS"
    report["decision_operator"] = ">"
    report["probability_for_brier_and_ece"] = "publisher_probability"
    return {"sha256":sha(destination), "bytes":destination.stat().st_size,
            "matrix_pin":PLAN["waf_cells_sha256"], "lineage_pin":PLAN["waf_lineage_sha256"],
            "roles":{k:{"label_counts_benign_positive":c.sum(axis=0).tolist(), "groups":len(set(g))}
                     for k, (_, c, g) in splits.items()},
            "development_validation":report}


def assign_development(rows):
    """Assign new approved development by source batch, then reject any cross-role bridges."""
    assigned = []
    for row in rows:
        if row["role"] not in ("TRAIN", "RULE_DEVELOPMENT") or row["source_kind"] == "CONTROLLED":
            raise ValueError("assignment takes prospective development only")
        if row["gate"] == "G03":
            role = "RULE_DEVELOPMENT"
        else:
            bucket = int(digest("p07-development-role-v1:" + row["fingerprints"]["source"])[:8], 16) % 10
            role = ("TRAIN" if bucket < 6 else "VALIDATION" if bucket < 8 else "CAL_FIT" if bucket == 8 else "CAL_OP")
        assigned.append({**row, "role":role})
    if any(leakage(assigned).values()):
        raise ValueError("derived roles overlap; resolve bridges before freezing development")
    return sorted(assigned,key=lambda row:row["sample_id"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--scorer", type=Path)
    parser.add_argument("--ort-library", type=Path)
    parser.add_argument("--publisher-root", type=Path)
    parser.add_argument("--publisher-out", type=Path)
    parser.add_argument("--suricata", type=Path)
    parser.add_argument("--suricata-support", type=Path)
    parser.add_argument("--assign-development", type=Path)
    args = parser.parse_args()
    if args.assign_development:
        if args.assign_development.resolve().is_relative_to(ROOT) or args.out.resolve().is_relative_to(ROOT):
            parser.error("private development assignment must read and write outside Git")
        assigned = assign_development(read_rows(args.assign_development))
        with os.fdopen(os.open(args.out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
            for row in assigned:
                file.write(canonical(row) + "\n")
        return
    if not (args.scorer and args.ort_library):
        parser.error("benign build needs the pinned scorer and ORT library")
    if bool(args.publisher_root) != bool(args.publisher_out):
        parser.error("publisher-root and publisher-out are required together")
    if bool(args.suricata) != bool(args.suricata_support):
        parser.error("suricata and suricata-support are required together")
    result = {"benign_controls":controls(args.out,args.scorer,args.ort_library)}
    if args.suricata:
        result["suricata_benign"] = suricata_controls(args.out, args.suricata, args.suricata_support)
    if args.publisher_root:
        result["publisher_development"] = publisher(args.publisher_root,args.publisher_out)
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
