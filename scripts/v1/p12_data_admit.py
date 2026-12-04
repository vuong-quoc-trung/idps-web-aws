"""Validate restricted P12 metadata and move encrypted packages into private custody."""

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import fcntl
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile

from jsonschema import Draft202012Validator, FormatChecker

from p07_seal_holdout import parse_json, sha, time


ROOT = Path(__file__).resolve().parents[2]
TASKS = {
    "rule-dev": ("G03", "RULE_DETECTION", {"RULE_DEVELOPMENT"}),
    "ai-dev": ("G06", "AI_REQUEST_ANOMALY", {"TRAIN", "VALIDATION", "CAL_FIT", "CAL_OP"}),
    "g03-holdout": ("G03", "RULE_DETECTION", {"INDEPENDENT_TEST"}),
    "g06-holdout": ("G06", "AI_REQUEST_ANOMALY", {"INDEPENDENT_TEST"}),
}
HISTORICAL = {
    "WAF_DEVELOPMENT": ("3653d4bedeeb7787db8712880d942d12fcfda6ad78abf185fb282bb282b1c5cd", 405061),
    "P07B": ("2ea80f8020c3509e7b26a15c27153ea4b2d06a95482c89f74c0d39a273ec658a", 1086),
    "R2_FRESH": ("92c6c039255fd25681ba82c95762a73ef1ea30892e655971f64862b1a264dbe3", 706),
    "R3_FRESH": ("03b34612d56e23245272ad58134c58ac0412f5ef56805da6912e78a50de0e019", 1321),
}
DIGEST = re.compile(r"[a-f0-9]{64}\Z")
PRIVATE_FIELD = re.compile(r"cookie|password|authorization|credential|token|secret|email|phone|address|"
                           r"student_id|user_id|session_id|raw_|payload|http_status|detector_output", re.I)
PRIVATE_VALUE = re.compile(r"[\w.+%-]+@[\w.-]+\.[a-z]{2,}|(?:\d{1,3}\.){3}\d{1,3}|"
                           r"\b(?:bearer\s+|(?:password|token|cookie|authorization|secret)\s*[:=])|"
                           r"-----BEGIN [A-Z ]*PRIVATE KEY-----|\b(?:AKIA|ASIA)[A-Z0-9]{16}\b|"
                           r"\beyJ[\w-]+\.[\w-]+\.[\w-]+|^\+?\d[\d ()-]{7,}\d$", re.I)
METHODS = {"GET", "POST", "PUT", "DELETE"}
LABELS = ("BENIGN", "POSITIVE")
HASH_AXES = ("exact", "canonical", "template", "source", "session", "capture_group")
AGE_MAGIC = b"age-encryption.org/v1\n"


class Rejected(ValueError):
    """Only closed-vocabulary evidence codes pass this error boundary."""


class InsufficientSupport(Rejected):
    def __init__(self, deficits):
        super().__init__("INSUFFICIENT_KISH_SUPPORT")
        self.deficits = deficits


def check(ok, code):
    if not ok:
        raise Rejected(code)


def validator(name):
    return Draft202012Validator(json.loads((ROOT / "contracts" / name).read_text()),
                                format_checker=FormatChecker())


def check_path(path, directory=False):
    resolved = path.absolute().resolve(strict=True)
    check(resolved == path.absolute() and not resolved.is_relative_to(ROOT), "PRIVATE_PATH_REQUIRED")
    check(not any((parent / ".git").exists() for parent in (resolved, *resolved.parents)), "OUTSIDE_GIT_REQUIRED")
    info = resolved.stat()
    mode = 0o700 if directory else 0o600
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    check(kind(info.st_mode) and stat.S_IMODE(info.st_mode) == mode and info.st_uid == os.geteuid()
          and (directory or info.st_nlink == 1), "PRIVATE_MODE_OR_OWNER_INVALID")


def privacy(value):
    if isinstance(value, dict):
        for key, item in value.items():
            check(not PRIVATE_FIELD.search(key), "PRIVACY_REJECTED")
            privacy(item)
    elif isinstance(value, list):
        for item in value:
            privacy(item)
    elif isinstance(value, str) and not DIGEST.fullmatch(value):
        check(not PRIVATE_VALUE.search(value), "PRIVACY_REJECTED")
        if ":" in value:
            try:
                ipaddress.IPv6Address(value)
            except ValueError:
                pass
            else:
                raise Rejected("PRIVACY_REJECTED")


def lines(path, expected, schema):
    check_path(path)
    content = hashlib.sha256()
    with path.open("rb") as stream:
        while line := stream.readline(32769):
            check(len(line) <= 32768, "METADATA_RECORD_TOO_LARGE")
            content.update(line)
            row = parse_json(line)
            privacy(row)
            check(schema.is_valid(row), "METADATA_SCHEMA_INVALID")
            yield row
    check(content.hexdigest() == expected, "METADATA_SHA256_MISMATCH")


def read_manifest(path, digest, task):
    check_path(path)
    check(DIGEST.fullmatch(digest), "APPROVAL_DIGEST_INVALID")
    with path.open("rb") as file:
        manifest_bytes = file.read(32769)
    check(len(manifest_bytes) <= 32768 and hashlib.sha256(manifest_bytes).hexdigest() == digest,
          "APPROVAL_SHA256_MISMATCH")
    manifest = parse_json(manifest_bytes)
    privacy(manifest)
    check(validator("p12-intake-manifest-v1.schema.json").is_valid(manifest), "MANIFEST_SCHEMA_INVALID")
    check(manifest["task"] == manifest["rights"]["authorized_task"] == task, "TASK_RIGHT_MISMATCH")
    check(time(manifest["rights"]["retention_until"]) > datetime.now(timezone.utc), "RIGHTS_EXPIRED")
    holdout = task.endswith("holdout")
    check(manifest["exposure"] == ("UNEXPOSED_AND_ESCROWED_TO_P14" if holdout else "DEVELOPMENT_ONLY"),
          "EXPOSURE_POLICY_MISMATCH")
    gate, _, roles = TASKS[task]
    check(manifest["artifact"]["dataset_kind"] == ("APPROVED_FULL_HTTP" if gate == "G03" else "APPROVED_NATIVE_DISPATCH"),
          "DATASET_KIND_MISMATCH")
    check(all(manifest["artifact"]["source_sha256"] != pin for pin, _ in HISTORICAL.values()),
          "HISTORICAL_ARTIFACT_REUSE")
    check(not holdout or manifest["evaluation_unit"] == "REQUEST", "HOLDOUT_REQUEST_UNIT_REQUIRED")
    check(gate != "G06" or manifest["evaluation_unit"] == "REQUEST", "AI_REQUEST_UNIT_REQUIRED")
    check(manifest["minimum_effective"].keys() == roles, "PREREGISTERED_SUPPORT_REQUIRED")
    if holdout:
        required = manifest["minimum_effective"]["INDEPENDENT_TEST"]
        check(required["BENIGN"] >= 1000 and required["POSITIVE"] >= 500, "HOLDOUT_MINIMUM_SUPPORT_INVALID")
    return manifest


def candidate_rows(path, manifest):
    validate = validator("evaluation-lineage-v2.schema.json")
    schema = validator("p12-intake-projection-v1.schema.json")
    gate, task, roles = TASKS[manifest["task"]]
    for row in lines(path, manifest["projection_sha256"], schema):
        lineage = row["lineage"]
        check(validate.is_valid(lineage), "LINEAGE_SCHEMA_INVALID")
        check(lineage["gate"] == gate and lineage["task"] == task and lineage["role"] in roles,
              "LINEAGE_TASK_OR_ROLE_MISMATCH")
        check(lineage["source_artifact_sha256"] == manifest["artifact"]["source_sha256"] and
              lineage["permission_ref"] == manifest["rights"]["authority_ref"] and
              lineage["fingerprints"]["namespace"] == manifest["namespace"], "LINEAGE_PROVENANCE_MISMATCH")
        check(lineage["research_label"] in LABELS and lineage["label_basis"] == "INDEPENDENT_ADJUDICATION" and
              lineage["independent_review"] and len(lineage["reviewer_refs"]) >= 2, "ADJUDICATION_REQUIRED")
        if lineage["unit"] == "REQUEST":
            check(len(row["methods"]) == 1, "REQUEST_METHOD_AMBIGUOUS")
        if gate == "G06":
            check(lineage["source_kind"] == "INDEPENDENT_APPROVED", "NATIVE_SOURCE_REQUIRED")
            if lineage["in_scope"] == "IN_SCOPE":
                check(lineage["fingerprints"]["vector"] and row["observation"] in ("SIGNED", "DIRECT"),
                      "AI_SCOPE_OR_COMPARABLE_VECTOR_MISSING")
        yield row


def fingerprints(row):
    """Yield namespace- and ABI-specific keys without joining on raw content."""
    for axis in HASH_AXES:
        yield axis, row[axis]
    for index, value in enumerate(row["near_bands"]):
        yield "near_duplicate", (index, value)
    for abi, value in row["feature_vectors"].items():
        yield "feature_vector", (abi, value)


def projection(row):
    lineage = row["lineage"]
    f = lineage["fingerprints"]
    return dict(f, canonical=row["canonical"], **lineage["collection_window"],
                feature_vectors={lineage["feature_abi"]: f["vector"]} if f["vector"] else {})


def interval(row):
    start, end = time(row["from"]), time(row["until"])
    check(start < end, "INVALID_COLLECTION_INTERVAL")
    return start, end


def merge_windows(windows):
    merged = []
    for start, end in sorted(windows):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(end, merged[-1][1]))
        else:
            merged.append((start, end))
    return merged


def overlaps(left, right):
    a = b = 0
    while a < len(left) and b < len(right):
        x, y = left[a], right[b]
        if x[0] < y[1] and y[0] < x[1]:
            return True
        if x[1] <= y[1]:
            a += 1
        else:
            b += 1
    return False


def plan_support(rows, manifest):
    owners = {}
    roots = list(range(len(rows)))
    duplicates = {"unit": set(), "sample": set(), "exact": set()}
    windows_by_role = defaultdict(set)
    keys = set()

    def root(i):
        while roots[i] != i:
            roots[i] = roots[roots[i]]
            i = roots[i]
        return i

    for i, row in enumerate(rows):
        lineage = row["lineage"]
        role = lineage["role"]
        f = projection(row)
        windows_by_role[role].add(interval(f))
        for axis, value in (("unit", (lineage["unit"], lineage["unit_id"])), ("sample", lineage["sample_id"]),
                            ("exact", (lineage["unit"], f["exact"]))):
            check(value not in duplicates[axis], "DUPLICATE_EVALUATION_UNIT_OR_CONTENT")
            duplicates[axis].add(value)
        for key in fingerprints(f):
            keys.add(key)
            previous = owners.setdefault(key, i)
            check(rows[previous]["lineage"]["role"] == role, "CROSS_SPLIT_LEAKAGE")
            if key[0] not in ("source", "feature_vector"):
                roots[root(i)] = root(previous)
    windows = {role: merge_windows(periods) for role, periods in windows_by_role.items()}
    for i, left in enumerate(windows):
        for right in list(windows)[i+1:]:
            check(not overlaps(windows[left], windows[right]), "CROSS_SPLIT_TIME_LEAKAGE")

    scope = Counter(row["lineage"]["in_scope"] for row in rows)
    primary = []
    unit_support = defaultdict(Counter)
    for i, row in enumerate(rows):
        l = row["lineage"]
        if l["in_scope"] == "IN_SCOPE":
            unit_support[l["unit"], l["role"], l["research_label"]][root(i)] += 1
            if l["unit"] == manifest["evaluation_unit"]:
                primary.append((i, row))

    def kish(groups):
        n = sum(groups.values())
        return {"units": n, "independent_components": len(groups),
                "effective": n * n / sum(size * size for size in groups.values()) if n else 0}

    support = defaultdict(dict)
    for (unit, role, label), groups in sorted(unit_support.items()):
        support[unit].setdefault(role, {})[label] = kish(groups)
    deficits = {}
    for role, thresholds in manifest["minimum_effective"].items():
        for label, minimum in thresholds.items():
            groups = unit_support[manifest["evaluation_unit"], role, label]
            n = sum(groups.values())
            if not n or n*n < minimum * sum(size*size for size in groups.values()):
                stats = kish(groups)
                deficits[f"{role}/{label}"] = dict(stats, required=minimum, shortfall=minimum-stats["effective"])
    if deficits:
        raise InsufficientSupport(deficits)
    primary_rows = [r for _, r in primary]
    method_count = Counter(m for r in primary_rows for m in r["methods"])
    check(METHODS <= set(method_count), "METHOD_REPRESENTATION_MISSING")
    gate = TASKS[manifest["task"]][0]
    bucket = Counter((r["observation"], r["lineage"]["research_label"]) for r in primary_rows)
    unicode_count = sum(r["utf8"] == "VIETNAMESE_UTF8" and r["observation"] == "DIRECT" and
                        r["lineage"]["research_label"] == "BENIGN" for r in primary_rows)
    if gate == "G06":
        check(unicode_count and all(bucket[leg, label] for leg in ("SIGNED", "DIRECT") for label in LABELS),
              "NATIVE_LEG_OR_UNICODE_REPRESENTATION_MISSING")
    else:
        check(all(any(r["http_fields"][field] == "AVAILABLE" for r in primary_rows)
                  for field in ("uri", "headers", "body")), "FULL_HTTP_REPRESENTATION_MISSING")
    stratum_support = defaultdict(Counter)
    for i, row in primary:
        l = row["lineage"]
        for method in row["methods"]:
            name = "/".join((l["role"], l["research_label"], row["observation"], method, row["utf8"]))
            stratum_support[name][root(i)] += 1
    return keys, merge_windows({v for group in windows_by_role.values() for v in group}), {
        "scope_counts": dict(scope), "support_by_unit_role_label": dict(support), "primary_methods": dict(method_count),
        "primary_leg_by_label": {f"{leg}/{label}": n for (leg, label), n in sorted(bucket.items())},
        "primary_direct_benign_vietnamese_utf8": unicode_count,
        "primary_support_by_role_label_leg_method_utf8": {k: kish(v) for k, v in sorted(stratum_support.items())},
    }


def audit_reference(path, manifest, keys, candidate_windows):
    schema = validator("p12-exposure-reference-v1.schema.json")
    counts = Counter()
    hits = Counter()
    abis = {key[1][0] for key in keys if key[0] == "feature_vector"}
    observed_abis = defaultdict(Counter)
    windows = set()
    for row in lines(path, manifest["references_sha256"], schema):
        panel, pinned = row["panel"], row["artifact_sha256"]
        check(manifest["namespace"] == row["namespace"], "REFERENCE_NAMESPACE_MISMATCH")
        check(panel not in HISTORICAL or pinned == HISTORICAL[panel][0], "REFERENCE_ARTIFACT_MISMATCH")
        counts[panel, pinned] += 1
        check(counts[panel, pinned] == row["ordinal"], "INCOMPLETE_REFERENCE_ORDINALS")
        windows.add(interval(row))
        observed_abis[panel].update(row["feature_vectors"].keys())
        for key in fingerprints(row):
            if key in keys:
                hits[key[0]] += 1
    check(all(counts[panel, pin] == n for panel, (pin, n) in HISTORICAL.items()), "REQUIRED_EXPOSURE_REFERENCE_MISSING")
    check(all(abis <= observed_abis[panel].keys() for panel in HISTORICAL), "REFERENCE_FEATURE_ABI_MISSING")
    check(not hits and not overlaps(candidate_windows, merge_windows(windows)), "HISTORICAL_EXPOSURE_LEAKAGE")
    totals = Counter()
    for (panel, _), n in counts.items():
        totals[panel] += n
    return dict(totals), {panel: {abi: count for abi, count in values.items() if abi in abis}
                          for panel, values in observed_abis.items() if abis}


def audit_peers(state, task, manifest, keys, windows):
    schema = validator("p12-intake-projection-v1.schema.json")
    peers = []
    for peer in TASKS.keys() - {task}:
        folder = state / peer
        if not folder.exists():
            continue
        check_path(folder, directory=True)
        peer_manifest = folder / "manifest.json"
        policy = read_manifest(peer_manifest, sha(peer_manifest), peer)
        check(policy["namespace"] == manifest["namespace"], "PEER_NAMESPACE_MISMATCH")
        check(policy["artifact"]["source_sha256"] != manifest["artifact"]["source_sha256"], "PEER_ARTIFACT_REUSE")
        periods = set()
        for row in lines(folder / "projection.jsonl", policy["projection_sha256"], schema):
            f = projection(row)
            check(keys.isdisjoint(fingerprints(f)), "PEER_PACKAGE_LEAKAGE")
            periods.add(interval(f))
        check(not overlaps(windows, merge_windows(periods)), "PEER_COLLECTION_TIME_LEAKAGE")
        peers.append(peer)
    return sorted(peers)


def copy_pinned(source, destination, digest, encrypted=False):
    check_path(source)
    with source.open("rb") as src, destination.open("xb") as dst:
        if encrypted:
            check(src.read(len(AGE_MAGIC)) == AGE_MAGIC, "ENCRYPTED_ARTIFACT_FORMAT_REQUIRED")
            check(src.seek(0, os.SEEK_END) > len(AGE_MAGIC), "EMPTY_ENCRYPTED_ARTIFACT")
            src.seek(0)
        shutil.copyfileobj(src, dst)
        dst.flush()
        os.fsync(dst.fileno())
    check(sha(destination) == digest, "CUSTODY_COPY_SHA256_MISMATCH")


def admit(task, intake, references, state, approved_sha):
    check_path(intake, directory=True)
    check_path(state, directory=True)
    intake, state = intake.absolute(), state.absolute()
    check(not state.is_relative_to(intake) and not intake.is_relative_to(state), "SEPARATE_CUSTODY_DIRECTORIES_REQUIRED")
    manifest = read_manifest(intake / "manifest.json", approved_sha, task)
    target = state / task
    lock = os.open(state / ".admission.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(lock, fcntl.LOCK_EX)
        check(not target.exists(), "PACKAGE_ALREADY_COMMITTED")
        rows = list(candidate_rows(intake / "projection.jsonl", manifest))
        keys, windows, support = plan_support(rows, manifest)
        compared, vector_counts = audit_reference(references, manifest, keys, windows)
        peers = audit_peers(state, task, manifest, keys, windows)
        report = {
            "task": task, "status": "SEALED_UNTIL_P14" if task.endswith("holdout") else "DEVELOPMENT_ADMITTED",
            "manifest_sha256": approved_sha, "encrypted_artifact_sha256": manifest["artifact"]["encrypted_sha256"],
            "projection_sha256": manifest["projection_sha256"], "exposure_reference_sha256": manifest["references_sha256"],
            "registered_exposure_units_checked": compared, "admitted_peer_checks": peers,
            "comparable_reference_vectors_by_abi": vector_counts,
            "remaining_peer_checks": sorted(TASKS.keys() - {task, *peers}),
            "privacy_status": "STRICT_METADATA_PASSED_SOURCE_ATTESTED",
            "holdout_evaluation_runs": 0, "support": support,
        }
        with tempfile.TemporaryDirectory(prefix=".receiving-", dir=state) as scratch:
            stage = Path(scratch) / "package"
            stage.mkdir(mode=0o700)
            copy_pinned(intake / "manifest.json", stage / "manifest.json", approved_sha)
            copy_pinned(intake / "projection.jsonl", stage / "projection.jsonl", manifest["projection_sha256"])
            copy_pinned(intake / "corpus.age", stage / "corpus.age", manifest["artifact"]["encrypted_sha256"], encrypted=True)
            with (stage / "admission.json").open("x") as stream:
                json.dump(report, stream, indent=2)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            for folder in (stage, state):
                fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                try:
                    if folder == state:
                        stage.rename(target)
                    os.fsync(fd)
                finally:
                    os.close(fd)
        return {"task": task, "status": report["status"], "compared_panels": compared,
                "admitted_peer_checks": peers, "holdout_evaluation_runs": 0}
    finally:
        os.close(lock)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--task", choices=TASKS, required=True)
    p.add_argument("--intake", type=Path, required=True)
    p.add_argument("--references", type=Path, required=True)
    p.add_argument("--state", type=Path, required=True)
    p.add_argument("--approval-sha256", help="digest supplied via the trusted Owner/Custodian channel")
    p.add_argument("--preflight", action="store_true", help="report private-file presence without opening input data")
    args = p.parse_args()
    os.umask(0o077)
    try:
        if args.preflight:
            check_path(args.intake, directory=True)
            check_path(args.state, directory=True)
            required = {"manifest": args.intake / "manifest.json", "projection": args.intake / "projection.jsonl",
                        "ciphertext": args.intake / "corpus.age", "exposure": args.references}
            missing = sorted(key for key, path in required.items() if not path.exists())
            for key, path in required.items():
                if key not in missing:
                    check_path(path)
            print(json.dumps({"task": args.task, "status": "BLOCKED_MISSING_INPUT" if missing else "INPUT_PRESENT_UNVALIDATED",
                              "missing": missing, "admission_executed": False, "holdout_evaluation_runs": 0}))
            return 2 if missing else 0
        if args.approval_sha256 is None:
            p.error("--approval-sha256 is required for admission")
        print(json.dumps(admit(args.task, args.intake, args.references, args.state, args.approval_sha256)))
    except InsufficientSupport as error:
        print(json.dumps({"task": args.task, "status": "BLOCKED", "effective_deficits": error.deficits}))
        p.exit(2, f"ADMISSION_BLOCKED {error}\n")
    except Rejected as error:
        p.exit(2, f"ADMISSION_BLOCKED {error}\n")
    except (OSError, ValueError, TypeError, KeyError):
        p.exit(2, "ADMISSION_BLOCKED INVALID_INPUT_OR_CUSTODY_IO\n")


if __name__ == "__main__":
    raise SystemExit(main())
