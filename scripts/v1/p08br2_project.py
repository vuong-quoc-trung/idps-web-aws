"""Validate admitted Development rows against URI100 and audit an offline ABI."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
from pathlib import Path
import sys
from urllib.parse import urlsplit, unquote
import re

import numpy as np
import pyarrow.parquet as pq

from p08b_isolate_raw_development import ROOT, ROLES, path_sha, load_roster
from p08b_diagnostics import python_projector
from p08b_research import protocol, train_inputs

sys.path.insert(0, str(ROOT / "ai-training/contracts/https-model-p08b-r2"))
from projector import projection


def origin_view(url):
    """Apply the historical R19 origin/absolute-form projection without authority data."""
    if url.startswith("/"):
        return url
    if not url.lower().startswith(("http://", "https://")) or "#" in url:
        return None
    try:
        parts = urlsplit(url)
        if not parts.hostname or parts.username is not None or "\\" in parts.netloc:
            return None
        _ = parts.port
    except ValueError:
        return None
    hostname = parts.hostname.rstrip(".")
    if not hostname or "%" in hostname or not hostname.isascii():
        return None
    suffix = url[len(parts.scheme) + 3 + len(parts.netloc):]
    return suffix if suffix.startswith("/") else "/" + suffix


def material(method, target):
    target = re.sub("%[a-fA-F0-9]{2}", lambda m: m[0].upper(), target)
    path, sep, query = target.partition("?")
    template = re.sub(r"/[0-9]+(?=/|$)", "/[id]", path)
    keys = sorted(field.partition("=")[0] for field in query.split("&")) if sep else []
    # Hash-sensitive inputs remain in private memory. Only overlap counts are published.
    return [
        hashlib.sha256(json.dumps((method,target)).encode()).digest(),
        hashlib.sha256(json.dumps((method,unquote(path),unquote(query))).encode()).digest(),
        hashlib.sha256(json.dumps((method,template,keys)).encode()).digest(),
    ]


def signature(row):
    row = np.asarray(row, dtype="<f4").copy()
    row[row == 0] = 0
    return row.tobytes()


extract_uri100 = None


def project_rows(rows):
    global extract_uri100
    if extract_uri100 is None:
        extract_uri100 = python_projector()
    numerical, legacy, digests, states = [], [], [], []
    for method, url in rows:
        target = origin_view(url)
        if target is None:
            raise ValueError("Admitted row violates the origin-target contract")
        legacy.append(extract_uri100(target, method))
        state, vector = projection(method, target)
        numerical.append(vector)
        states.append(state)
        digests.append(material(method, target))
    return np.asarray(legacy, dtype=np.float32), numerical, digests, states


def collision(tallies):
    return {"distinct_vectors": len(tallies), "mixed_label_vectors": sum(min(c) > 0 for c in tallies.values()),
            "minority_conflict_floor": sum(min(c) for c in tallies.values())}


def audit(archive, publisher, private, intake, output):
    plan = protocol()
    old, checks = train_inputs(publisher, plan)
    roster, _, _ = load_roster(archive, publisher)
    allowed = roster.select(roster.roles < 4)
    receipt = json.loads(intake.read_text())
    if (receipt["state"] != "EXPORTED_CP1_ONLY" or receipt["custodian_index_verified"] is not True
        or receipt["output"]["rows"] != len(allowed.coordinates)
        or receipt["output"]["sha256"] != path_sha(private)
        or private.stat().st_mode & 0o777 != 0o600
        or private.resolve().is_relative_to(ROOT)):
        raise ValueError("Private projection input does not match custody intake")
    used = {name: {axis: set() for axis in ("canonical", "decoded_near", "template", "abi_v2")} for name in ROLES[:4]}
    legacy_counts = Counter()
    expected_counts = Counter()
    for role, panel in old.items():
        for vector, counts, group in zip(panel.x, panel.counts, panel.group, strict=True):
            pin = signature(vector)
            for label, weight in enumerate(counts):
                if weight:
                    expected_counts[role, int(group), label, pin] += int(weight)
    mixed = defaultdict(lambda: [0, 0])
    matched_legacy_train = defaultdict(lambda: [0, 0])
    invalid = {role: Counter() for role in ROLES[:4]}
    matched = Counter()
    data = pq.ParquetFile(private)
    offset = 0
    with ProcessPoolExecutor(max_workers=2) as workers:
        for batch in data.iter_batches(batch_size=4096, use_threads=False):
            values = batch.to_pydict()
            n = len(batch)
            sl = slice(offset, offset + n)
            if not np.array_equal(values["row_coord_id"], allowed.coordinates[sl]) or not np.array_equal(
                values["component_id"], allowed.groups[sl]
            ) or not np.array_equal(values["label"], allowed.labels[sl]) or any(
                name != ROLES[index] for name, index in zip(values["role"], allowed.roles[sl], strict=True)
            ):
                raise ValueError("Admitted Development artifact metadata changed")
            entries = list(zip(values["method"], values["url"], strict=True))
            for start, (base, new, keys, states) in zip(
                range(0, n, 1024), workers.map(project_rows, (entries[i:i+1024] for i in range(0,n,1024))),
                strict=True,
            ):
                for i, (old_vec, v2, hashes, state) in enumerate(zip(base, new, keys, states, strict=True), start=start):
                    name, group, label = (values[key][i] for key in ("role", "component_id", "label"))
                    key = (name, group, label, signature(old_vec))
                    legacy_counts[key] += 1
                    matched[name] += legacy_counts[key] <= expected_counts[key]
                    for axis, value in zip(("canonical","decoded_near","template"), hashes, strict=True):
                        used[name][axis].add(value)
                    if v2 is None:
                        invalid[name][state] += 1
                        continue
                    new_key = signature(v2)
                    used[name]["abi_v2"].add(new_key)
                    if name == "TRAIN":
                        mixed[new_key][label] += 1
                        matched_legacy_train[key[-1]][label] += 1
            offset += n
    if offset != len(allowed.coordinates):
        raise ValueError("Incomplete raw audit")
    overlaps = {}
    for i, role in enumerate(ROLES[:4]):
        for other in ROLES[:i]:
            overlaps[f"{other}|{role}"] = {name: len(used[role][name] & used[other][name]) for name in used[role]}
    summary = {
        "data_sha256": path_sha(private), "p07_numeric_sha256": path_sha(publisher),
        "decoded_development_rows": offset, "exact_legacy_rows_matched_by_role": matched,
        "exact_legacy_multiset_equality": legacy_counts == expected_counts,
        "legacy_comparison_basis": "Exact URI100 float32 by frozen role, component, class and multiplicity",
        "abi_v2_train": collision(mixed), "uri100_train_on_abi_v2_projectable_rows": collision(matched_legacy_train),
        "abi_v2_abstain_by_role": invalid,
        "cross_role_unique_intersections": overlaps,
        "cross_role_inputs": checks, "holdout_evaluation_runs": 0,
    }
    with output.open("x") as report:
        json.dump(summary, report, indent=2, allow_nan=False)
        report.write("\n")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("archive", "publisher", "private", "intake", "output"):
        cli.add_argument(name, type=Path)
    args = cli.parse_args()
    try:
        audit(**vars(args))
    except Exception as error:
        cli.exit(2, f"Projection or lineage audit failed ({type(error).__name__}). Request contents withheld.\n")


if __name__ == "__main__":
    main()
