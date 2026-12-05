"""Check the isolated research projector on approved benign and invalid frames."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import unicodedata
from urllib.parse import unquote

import numpy as np

from p07_seal_holdout import ROOT
from p07b_build_benign_corpus import build_cases

sys.path.insert(0, str(ROOT / "ai-training/contracts/https-model-p08b-r2"))
from projector import ABI, NAMES, projection


def fixture():
    cases = [(c.method, c.target) for c in build_cases()]
    return cases, [
        ("GET", "/academic/" + "a" * 8100),
        ("GET", "/academic?topic=Học+thuật&topic=Ngôn%20ngữ"),
        ("GET", "/academic?empty=&tag&topic=Da%CC%A3ng"),
    ]


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("rust", type=Path)
    args = cli.parse_args()
    schema = json.loads((ROOT / "ai-training/contracts/https-model-p08b-r2/schema-v2.json").read_text())
    if (schema["id"], schema["dimension"], schema["columns"], schema["normalization"]["python_unicode_database"]) != (
        ABI, len(NAMES), NAMES, unicodedata.unidata_version,
    ):
        raise SystemExit("Research schema does not match the Python projector")
    raw, additional = fixture()
    valid = raw + additional
    invalid = [{"schema": ABI, "method": "GET", "target": "/catalog?topic=%FF"},
               {"schema": ABI, "method": "GET", "target": None},
               {"schema": ABI, "method": None, "target": "/catalog"},
               {"schema": ABI, "method": "GET", "target": "catalog"},
               {"schema": "invalid", "method": "GET", "target": "/catalog"},
               {"schema": ABI, "method": "GET", "target": "/catalog?topic=%C3"},
               {"schema": ABI, "method": "GET", "target": "/catalog\n"},
               {"schema": ABI, "method": "GET", "target": "/" + "a" * 8192}]
    frames = [{"schema": ABI, "method": method, "target": target} for method, target in valid] + invalid
    run = subprocess.run([args.rust], input="".join(json.dumps(row) + "\n" for row in frames), text=True,
                         capture_output=True, check=True, timeout=45)
    outcomes = [json.loads(row) for row in run.stdout.splitlines()]
    if len(outcomes) != len(frames):
        raise SystemExit("Incomplete Rust dispositions")
    for (method, target), row in zip(valid, outcomes[:len(valid)], strict=True):
        status, expected = projection(method, target)
        vec = np.asarray(row.get("vector"), dtype=np.float32)
        if status != "SCORED" or row["status"] != status or len(expected) != len(NAMES) or not np.isfinite(vec).all() or not np.array_equal(vec, expected):
            raise SystemExit("Benign projection mismatch")
    redaction = [
        {"schema": ABI, "method": "GET", "target": "/catalog?topic=history&email=marker%40example.test"},
        {"schema": ABI, "method": "GET", "target": "/catalog?topic=history&email=longer-marker%40example.test"},
        {"schema": ABI, "method": "GET", "target": "/catalog?topic=history"},
    ]
    redaction_run = subprocess.run([args.rust], input="".join(json.dumps(row) + "\n" for row in redaction),
                                   text=True, capture_output=True, check=True, timeout=10)
    redaction_rows = [json.loads(row) for row in redaction_run.stdout.splitlines()]
    expected = projection("GET", redaction[-1]["target"])[1]
    if len(redaction_rows) != 3 or any(
        row != {"status": "SCORED", "vector": expected}
        or projection(fr["method"], fr["target"])[1] != expected
        for row, fr in zip(redaction_rows, redaction, strict=True)
    ):
        raise SystemExit("Private field affected structural values")
    expected_reasons = ["INVALID_UTF8","INVALID_ENVELOPE","INVALID_ENVELOPE","INVALID_ENVELOPE",
                        "INVALID_ENVELOPE","INVALID_UTF8","INVALID_ENVELOPE","TARGET_BOUND"]
    for input_row, row, reason in zip(invalid, outcomes[len(valid):], expected_reasons, strict=True):
        if input_row["schema"] == ABI and projection(input_row["method"], input_row["target"])[0] != reason:
            raise SystemExit("Python invalid envelope disposition mismatch")
        if row != {"status":"ABSTAIN","reason":reason}:
            raise SystemExit("Rust invalid envelope disposition mismatch")
    print(json.dumps({"abi":ABI,"feature_count":len(NAMES),"benign_exact_vectors":len(valid),
                      "p07b_unicode_valid":sum(not unquote(t).isascii() for _,t in raw),
                      "invalid_fails_closed":len(invalid),"private_field_invariance":len(redaction),
                      "classifier_runs":0,"onnx_candidate":None}, indent=2))


if __name__ == "__main__":
    main()
