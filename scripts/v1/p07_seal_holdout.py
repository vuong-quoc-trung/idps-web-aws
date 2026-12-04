"""Custodian CLI for aggregate-only privacy, leakage and support checks."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re

from jsonschema import Draft202012Validator, FormatChecker

ROOT = Path(__file__).resolve().parents[2]
PINNED_PROTOCOL = ROOT / "release/v1/p07-dataset-manifest.json"
SCHEMA = ROOT / "contracts/evaluation-lineage-v2.schema.json"
DIGEST = re.compile("[0-9a-f]{64}")
MINIMUM = {"BENIGN": 1000, "POSITIVE": 500}
AXES = ("exact", "near_duplicate", "feature_vector", "source", "session",
        "capture_group", "template", "collection_window")


def sha(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def parse_json(text):
    def unique(pairs):
        ret = dict(pairs)
        if len(ret) != len(pairs):
            raise ValueError("duplicate JSON field")
        return ret
    return json.loads(text, object_pairs_hook=unique)


def digest(s):
    return sha256(s.encode()).hexdigest()


def time(s):
    stamp = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if stamp.utcoffset() is None:
        raise ValueError("collection time requires an explicit offset")
    return stamp


def read_rows(path, expected_sha256=None):
    validate = Draft202012Validator(json.loads(SCHEMA.read_text()), format_checker=FormatChecker())
    ret = []
    content = sha256()
    with path.open("rb") as stream:
        for i, line in enumerate(stream, 1):
            try:
                content.update(line)
                row = parse_json(line)
                if not validate.is_valid(row):
                    raise ValueError("schema")
                w = row["collection_window"]
                if time(w["from"]) >= time(w["until"]):
                    raise ValueError("time")
                if row["role"] == "INDEPENDENT_TEST":
                    expected_task = "RULE_DETECTION" if row["gate"] == "G03" else "AI_REQUEST_ANOMALY"
                    if row["task"] != expected_task or row["research_label"] == "INDETERMINATE":
                        raise ValueError("holdout label task")
                    if row["gate"] == "G06" and row["in_scope"] == "IN_SCOPE" and not row["fingerprints"]["vector"]:
                        raise ValueError("missing comparable feature")
                ret.append(row)
            except (ValueError, TypeError, KeyError, OverflowError):
                raise ValueError(f"lineage row {i}: schema, time or eligibility validation failed") from None
    if expected_sha256 is not None and content.hexdigest() != expected_sha256:
        raise ValueError("lineage changed during intake")
    return ret


def leakage(rows):
    """Cross-role checks, returning only counts. Equal periods touch only if they overlap."""
    counts = {k: 0 for k in AXES}
    by_role = defaultdict(list)
    namespaces = {r["fingerprints"]["namespace"] for r in rows}
    if len(namespaces) > 1:
        raise ValueError("fingerprints must share one reviewed comparison namespace")
    for row in rows:
        by_role[row["role"]].append(row)
    indexes = {k: defaultdict(set) for k in AXES if k != "collection_window"}
    for row in rows:
        f, role = row["fingerprints"], row["role"]
        for key in ("exact", "source", "session", "capture_group", "template"):
            indexes[key][f[key]].add(role)
        if f["vector"]:
            indexes["feature_vector"][row["feature_abi"], f["vector"]].add(role)
        for i, band in enumerate(f["near_bands"]):
            indexes["near_duplicate"][i, band].add(role)
    for axis, index in indexes.items():
        counts[axis] = sum(len(roles) > 1 for roles in index.values())
    windows = {}
    for role, members in by_role.items():
        intervals = sorted({(time(r["collection_window"]["from"]), time(r["collection_window"]["until"])) for r in members})
        merged = []
        for start, end in intervals:
            if merged and start <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
            else:
                merged.append((start, end))
        windows[role] = merged
    for i, left in enumerate(windows):
        for right in list(windows)[i + 1:]:
            a = b = 0
            while a < len(windows[left]) and b < len(windows[right]):
                x, y = windows[left][a], windows[right][b]
                counts["collection_window"] += x[0] < y[1] and y[0] < x[1]
                if x[1] <= y[1]:
                    a += 1
                else:
                    b += 1
    return counts


def support(rows):
    """Conservative fully correlated-group planning, one estimate per gate and label."""
    result = {}
    for gate in ("G03", "G06"):
        result[gate] = {}
        for label, required in MINIMUM.items():
            groups = Counter(r["fingerprints"]["capture_group"] for r in rows
                             if r["gate"] == gate and r["research_label"] == label and r["in_scope"] == "IN_SCOPE")
            n = sum(groups.values())
            effective = n * n / sum(c * c for c in groups.values()) if n else 0
            result[gate][label] = {"raw_in_scope": n, "capture_groups": len(groups), "effective": effective,
                                   "required": required, "effective_shortfall": max(required - effective, 0)}
    return result


def holdout_report(reference, rows):
    if any(r["role"] != "EXCLUDED" for r in reference):
        raise ValueError("exposure index rows must use EXCLUDED to mark all known prior exposure")
    if any(r["role"] != "INDEPENDENT_TEST" for r in rows):
        raise ValueError("holdout batch may contain only independent-test records")
    keys = [(r["gate"], r["unit"], r["unit_id"]) for r in rows]
    if len(keys) != len(set(keys)) or len({r["sample_id"] for r in rows}) != len(rows):
        raise ValueError("duplicate evaluation unit/Sample ID in candidate holdout")
    checks = leakage(reference + rows)
    within_gate_exact = [(r["gate"], r["unit"], r["fingerprints"]["exact"]) for r in rows]
    within_axis = len(within_gate_exact) - len(set(within_gate_exact))
    occurrences = defaultdict(set)
    for row in rows:
        f = row["fingerprints"]
        for axis in ("session", "template"):
            occurrences[row["gate"], row["unit"], axis, f[axis]].add(f["capture_group"])
    unresolved_group_bridges = sum(len(groups) > 1 for groups in occurrences.values())
    counts = support(rows)
    support_by_unit = {unit: support([r for r in rows if r["unit"] == unit])
                       for unit in sorted({r["unit"] for r in rows})}
    comparison_abis = {r["feature_abi"] for r in reference if r["fingerprints"]["vector"]}
    target_abis = {r["feature_abi"] for r in rows if r["gate"] == "G06" and r["in_scope"] == "IN_SCOPE"}
    for gate in counts.values():
        n = gate["BENIGN"]["effective"]
        gate["BENIGN"]["planning_best_case_upper_fpr_at_floor_effective_n"] = (
            1 - .025 ** (1 / int(n)) if n >= 1 else None)
    blockers = []
    if not rows:
        blockers.append("NO_ADMITTED_INDEPENDENT_ROWS")
    if not reference:
        blockers.append("NO_COMPARABLE_EXPOSURE_ROWS")
    if within_axis or any(checks.values()):
        blockers.append("LEAKAGE_OR_DUPLICATE")
    if unresolved_group_bridges:
        blockers.append("SHARED_SESSION_OR_TEMPLATE_ACROSS_CAPTURE_GROUPS")
    if not target_abis <= comparison_abis:
        blockers.append("FEATURE_ABI_REFERENCE_MISSING")
    requests = support_by_unit.get("REQUEST", support([]))
    if any(s["effective_shortfall"] > 0 for v in requests.values() for s in v.values()):
        blockers.append("INSUFFICIENT_EFFECTIVE_SUPPORT")
    return {"rows": len(rows), "leakage_cross_role": checks, "within_holdout_exact_duplicates": within_axis,
            "within_holdout_unresolved_group_bridges": unresolved_group_bridges,
            "support": counts, "support_by_unit": support_by_unit, "primary_unit_required": "REQUEST",
            "blockers": blockers}


def approved(path, reference, rows, reference_sha, batch_sha):
    content = path.read_bytes()
    a = parse_json(content)
    keys = {"exposure_reference_sha256", "holdout_lineage_sha256", "raw_corpus_commitment",
            "namespace", "permissions", "adjudications", "exposure_artifact_sha256",
            "scope_review_ref", "near_method_ref", "privacy_review_ref", "representativeness_review_ref"}
    if not isinstance(a, dict) or a.keys() != keys:
        raise ValueError("approval must provide all named review references")
    vectors = {"permissions", "adjudications", "exposure_artifact_sha256"}
    for key, val in a.items():
        if key in vectors and not isinstance(val, list):
            raise ValueError("approval reference lists must be arrays")
        values = val if key in vectors else [val]
        if not values or any(not isinstance(v, str) or not DIGEST.fullmatch(v) for v in values):
            raise ValueError("approval refers to SHA-256 digests only")
        if len(set(values)) != len(values):
            raise ValueError("approval reference lists must contain unique digests")
    if a["exposure_reference_sha256"] != reference_sha or a["holdout_lineage_sha256"] != batch_sha:
        raise ValueError("approval does not bind both exact input files")
    protocol = PINNED_PROTOCOL.read_bytes()
    registered = set(parse_json(protocol)["registered_exposure_artifact_sha256"])
    present = {r["source_artifact_sha256"] for r in reference}
    if not registered or not registered <= present or not registered <= set(a["exposure_artifact_sha256"]):
        raise ValueError("exposure reference misses at least one registered artifact")
    if any(r["permission_ref"] not in a["permissions"] or r["adjudication_ref"] not in a["adjudications"]
           or r["fingerprints"]["namespace"] != a["namespace"] for r in rows):
        raise ValueError("holdout row lacks matching custodian evidence or namespace")
    return a["raw_corpus_commitment"], sha256(content).hexdigest(), sha256(protocol).hexdigest()


def outside_repo(path):
    if path.resolve().is_relative_to(ROOT):
        raise ValueError("private custody inputs must stay outside Git workspace")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("audit", "seal"))
    parser.add_argument("--reference", type=Path, required=True, help="private JSONL with complete registered exposure metadata")
    parser.add_argument("--holdout", type=Path, help="private, already adjudicated v2 JSONL; no payloads")
    parser.add_argument("--approval", type=Path, help="custodian approval containing private dossier digests")
    parser.add_argument("--out", type=Path, help="JSON commitment output (seal mode)")
    args = parser.parse_args()
    try:
        for p in (args.reference, args.holdout, args.approval):
            if p:
                outside_repo(p)
        reference_sha = sha(args.reference)
        batch_sha = sha(args.holdout) if args.holdout else None
        reference = read_rows(args.reference, reference_sha)
        rows = read_rows(args.holdout, batch_sha) if args.holdout else []
        report = holdout_report(reference, rows)
        if args.operation == "seal":
            if not all((args.holdout, args.approval, args.out)):
                raise ValueError("seal requires --holdout, --approval and --out")
            if report["blockers"]:
                print(json.dumps(report, indent=2))
                raise ValueError("holdout is not eligible for seal")
            raw_commitment, approval_sha, protocol_sha = approved(
                args.approval, reference, rows, reference_sha, batch_sha)
            report.update(status="SEALED_INDEPENDENT", holdout_evaluation_runs=0,
                          lineage_sha256=batch_sha, approval_sha256=approval_sha,
                          raw_corpus_commitment=raw_commitment,
                          exposure_sha256=reference_sha, protocol_sha256=protocol_sha)
            if args.out.resolve() in {args.holdout.resolve(), args.reference.resolve(), args.approval.resolve()}:
                raise ValueError("seal output must be separate from custody files")
            with args.out.open("x") as file:
                json.dump(report, file, indent=2)
                file.write("\n")
        else:
            report["status"] = "AUDIT_ONLY_NO_SEAL"
        print(json.dumps(report, indent=2))
    except (ValueError, OSError) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    main()
