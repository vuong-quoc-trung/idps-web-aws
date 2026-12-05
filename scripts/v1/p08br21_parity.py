"""Cross-runtime parity and privacy checks on synthetic, non-production inputs."""

import argparse
import json
from pathlib import Path
import subprocess
from urllib.parse import quote, unquote

import numpy as np

from p07_seal_holdout import ROOT
from p08br2_parity import fixture
from projector_v21 import ABI, DIM, MODE, NAMES, project


def frame(target, method="GET", **overrides):
    return dict(dict(target=target, method=method, schema=ABI, mode=MODE), **overrides)


def check(rust):
    raw, additional = fixture()
    groups = {
        "p07b": [frame(target, method) for method, target in raw],
        "previous_additional": [frame(target, method) for method, target in additional],
        "unicode_boundaries": [frame("/catalog?field=" + quote(word)) for word in (
            "Cộng", "Co\u0323\u0302ng", "たな", "\u200e", "\uf8ff", "\ufdd0", "\U0010ffff",
        )],
        "non_utf8": [frame("/catalog?field=" + encoding) for encoding in (
            "%80", "%FF", "%C3", "%E2%82", "%C3%28", "%F4%90%80%80", "%E2%82%AC%FF",
        )],
        "invalid": [
            frame(None), frame("/catalog", method=None), frame("catalog"), frame("/catalog", schema="other"),
            frame("/catalog", mode="other"), frame("/catalog\n"), frame("/" + "a" * 8192),
        ],
    }
    frames = [item for group in groups.values() for item in group]
    protected = [
        frame("/catalog?email=marker%40example.test"),
        frame("/catalog?email=second-marker%40example.test"),
        frame("/catalog?password=fixture-one"),
        frame("/catalog?password=fixture-two"),
        frame("/catalog?phone=2025550101"),
        frame("/catalog?phone=2025550102"),
    ]
    free_text = [
        frame("/catalog?search=" + quote(first)) for first in ("Nguyễn Bảo Mẫu", "Trần Hương Thí Nghiệm")
    ]
    matched_shape = [frame("/catalog?search=" + quote(word)) for word in ("Anna Cora", "Erin Jade")]
    frames += protected + free_text + matched_shape
    payload = "".join(json.dumps(row) + "\n" for row in frames)
    run = subprocess.run([rust], input=payload, text=True, capture_output=True, check=True, timeout=45)
    outputs = [json.loads(row) for row in run.stdout.splitlines()]
    if len(outputs) != len(frames):
        raise ValueError("Projector output count changed")
    python = [project(row["method"], row["target"], row["schema"], row["mode"]) for row in frames]
    first_non_utf8 = sum(len(groups[name]) for name in ("p07b", "previous_additional", "unicode_boundaries"))
    invalid_bytes = NAMES.index("query_utf8_invalid_bytes")
    flag = NAMES.index("query_has_invalid_utf8_percent_bytes")
    oracles = (1, 1, 1, 2, 1, 4, 1)
    for (_, vec), expected in zip(python[first_non_utf8:first_non_utf8 + len(oracles)], oracles, strict=True):
        if vec is None or vec[invalid_bytes] != expected or vec[flag] != 1:
            raise ValueError("Invalid UTF-8 byte oracle mismatch")

    counts = {}
    cursor = 0
    for name, cases in groups.items():
        matched = full = scored = 0
        for state, vector in python[cursor:cursor + len(cases)]:
            result = outputs[cursor]
            cursor += 1
            if vector is None:
                ok = result == {"status": "ABSTAIN", "reason": state}
                matched += ok
                full += ok
            elif result.get("status") == "SCORED":
                observed = np.asarray(result["vector"], np.float32)
                scored += 1
                if observed.shape == (DIM,) and np.isfinite(observed).all():
                    matched += np.array_equal(vector[100:], observed[100:])
                    full += np.array_equal(vector, observed)
        counts[name] = dict(inputs=len(cases), rust_scored=scored, extension_and_disposition_exact=matched,
                            full_vector_and_disposition_exact=full)

    for row in outputs:
        if row.get("status") == "SCORED":
            if set(row) != {"status", "vector"} or any(
                type(value) not in (int, float) or not np.isfinite(value) for value in row["vector"]
            ):
                raise ValueError("Unexpected research output surface")
        elif set(row) != {"status", "reason"} or row["reason"] not in (
            "INVALID_ENVELOPE", "TARGET_BOUND", "INVALID_PROJECTED_VECTOR",
        ):
            raise ValueError("Unexpected diagnostic output surface")
    protected_pairs = list(zip(python[cursor:cursor + 6:2], python[cursor + 1:cursor + 6:2], strict=True))
    a, b = python[-4][1], python[-3][1]
    c, d = python[-2][1], python[-1][1]
    variants = [row["target"] for row in protected + free_text + matched_shape]
    if any(value in run.stdout or value in run.stderr for value in variants):
        raise ValueError("Fixture content appeared in projector output")
    return dict(
        abi=ABI, dimension=DIM, cases=counts, non_utf8_oracles_matched=len(oracles),
        p07b_unicode_total=sum(not unquote(t).isascii() for _, t in raw),
        p07b_unicode_python_abstain=sum(v is None for (_, t), (_, v) in zip(raw, python[:len(raw)], strict=True)
                                      if not unquote(t).isascii()),
        p07b_unicode_rust_abstain=sum(row["status"] != "SCORED" for (_, t), row in zip(raw, outputs[:len(raw)], strict=True)
                                    if not unquote(t).isascii()),
        privacy=dict(
            concrete_uri_text_exported=False,
            protected_key_value_pairs_invariant=sum(np.array_equal(a[1], b[1]) for a, b in protected_pairs),
            protected_key_value_pairs_tested=len(protected_pairs),
            free_text_extension_invariant=bool(np.array_equal(a[100:], b[100:])),
            free_text_uri100_invariant=bool(np.array_equal(a[:100], b[:100])),
            free_text_changed_prefix_coordinates=int(np.count_nonzero(a[:100] != b[:100])),
            same_shape_free_text_extension_invariant=bool(np.array_equal(c[100:], d[100:])),
            same_shape_free_text_uri100_invariant=bool(np.array_equal(c[:100], d[:100])),
            same_shape_free_text_changed_prefix_coordinates=int(np.count_nonzero(c[:100] != d[:100])),
        ),
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("rust", type=Path)
    arg = cli.parse_args()
    schema = json.loads((ROOT / "ai-training/contracts/https-model-p08b-r2/schema.json").read_text())
    if (schema["id"], schema["dimension"], schema["columns"]) != (ABI, DIM, NAMES):
        raise SystemExit("Projector and schema differ")
    try:
        print(json.dumps(check(arg.rust), indent=2, allow_nan=False))
    except Exception as error:
        cli.exit(2, f"Fixture audit stopped ({type(error).__name__}). Input values withheld.\n")


if __name__ == "__main__":
    main()
