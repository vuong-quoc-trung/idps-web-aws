"""Check the scoped offline privacy contract using only synthetic sensitive values."""

import argparse
import json
from pathlib import Path
from secrets import token_hex
import subprocess
from urllib.parse import quote

import numpy as np

from p08br21_parity import frame, project

GROUPS = (
    "password", "passwd", "pwd", "token", "access_token", "secret", "cookie",
    "auth", "authorization", "session", "csrf", "hmac", "email", "phone", "credential", "otp",
    "proof", "api_key", "signature", "jwt",
)
MARKERS = tuple(f"{word}-{token_hex(3)}" for word in ("orchid", "jade-petal", "fern", "violet-leaf"))


def no_material(value):
    if isinstance(value, dict):
        return all(no_material(v) for v in value.values())
    if isinstance(value, list):
        if len(value) == 136 and all(type(n) in (float, int) for n in value):
            return False
        return all(no_material(v) for v in value)
    return not isinstance(value, str) or not any(marker in value for marker in MARKERS)


def verify(rust, report_files):
    layouts = {}
    for key in GROUPS:
        layouts[key] = [f"/catalog?page=1&{key}={quote(marker)}" for marker in MARKERS[:2]]
    layouts["encoded_hmac"] = [f"/catalog?page=1&%2568mac={quote(marker)}" for marker in MARKERS[:2]]
    layouts["free_text"] = [f"/catalog?page=1&search={quote(marker)}" for marker in MARKERS[2:]]
    frames = [frame(target) for cases in layouts.values() for target in cases]
    run = subprocess.run([rust], input="".join(json.dumps(item) + "\n" for item in frames),
                         text=True, capture_output=True, check=True, timeout=45)
    if any(marker in run.stdout or marker in run.stderr for marker in MARKERS):
        raise ValueError("A synthetic private value appeared in a projector response")
    results = [json.loads(line) for line in run.stdout.splitlines()]
    if len(results) != len(frames):
        raise ValueError("Incomplete privacy fixture output")
    data = iter(results)
    protected = 0
    mismatches = []
    cross_runtime_exact = 0
    free_text_difference = 0
    for name, variants in layouts.items():
        a, b = (project("GET", uri)[1] for uri in variants)
        r1, r2 = next(data), next(data)
        rows = [r1, r2]
        if any(row.get("status") != "SCORED" for row in rows):
            raise ValueError("Privacy case did not produce its projected vector")
        if np.array_equal(a,np.asarray(r1["vector"],np.float32)) and np.array_equal(b,np.asarray(r2["vector"],np.float32)):
            cross_runtime_exact += 1
        if name == "free_text":
            free_text_difference = int(np.count_nonzero(a[:100] != b[:100]))
        elif np.array_equal(a,b):
            protected += 1
        else:
            mismatches.append(name)
    for path in report_files:
        text = path.read_text()
        if any(marker in text for marker in MARKERS) or (path.suffix == ".json" and not no_material(json.loads(text))):
            raise ValueError("Private research material in aggregate report")
    return dict(protected_cases=len(layouts)-1, protected_invariant=protected,
                cross_runtime_exact_cases=cross_runtime_exact, cross_runtime_total_cases=len(layouts),
                sensitive_alias_mismatches=mismatches, residual_free_text_prefix_coordinates=free_text_difference,
                report_files_scanned=len(report_files), synthetic_markers_in_reports=0,
                full_candidate_vectors_in_reports=0, raw_input_saved_by_this_tool=False)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("rust", type=Path)
    cli.add_argument("report", type=Path, nargs="*")
    args = cli.parse_args()
    try:
        print(json.dumps(verify(args.rust,args.report), indent=2))
    except Exception as error:
        cli.exit(2, f"Privacy verification stopped ({type(error).__name__}). Input values withheld.\n")


if __name__ == "__main__":
    main()
