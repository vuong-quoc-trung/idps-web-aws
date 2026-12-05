"""Generate private Student Web benign adaptation and strict novelty controls."""

import argparse
from collections import Counter, defaultdict
import hashlib
from itertools import combinations
import json
import os
from pathlib import Path
from urllib.parse import unquote

import pyarrow.parquet as pq

from p07b_build_benign_corpus import Case, build_cases, effective, material as prior_material, query
from p08br21_audit import DATA_SHA, EXPECTED, PANEL_SHA, panel_cases, private_file
from p08br2_project import material, origin_view
from p10_fresh_benign import candidates as r3_candidates
from p10_research_checkpoint import digest, publish_file, publish_json
from p12_data_admit import privacy
from p13a_benign_contract import R3_SHA, fixture_exchange, planned_cases


ROOT = Path(__file__).resolve().parents[2]
ADAPT_ROLES = ("TRAIN", "CAL_FIT", "CAL_OP")
STUDENT_FILTERS = ("majorId", "classId", "status", "page", "size")
CLASSMATE_FILTERS = ("page", "size")
STATUSES = ("ACTIVE", "GRADUATED", "SUSPENDED", "INACTIVE")
SUBJECTS = (
    "Đồ họa kỹ thuật", "Điện toán biên", "Phân tích hệ thống", "Quản lý học liệu",
    "Lập trình nhúng", "Thiết kế vi mạch", "Dịch thuật học thuật", "Địa chất công trình",
    "Nguyên lý kế toán", "Khoa học vật liệu", "Thực hành điện tử", "Điều khiển số",
    "Mô phỏng giao thông", "Xử lý tín hiệu", "Khí tượng ứng dụng", "Phương pháp dự báo",
    "Lý thuyết thông tin", "Hóa học môi trường", "Thiết bị đo lường", "Kỹ thuật nhiệt",
    "Phân tích tài chính", "Đồ họa máy tính", "Toán rời rạc", "Tối ưu hóa tổ hợp",
    "Nghiên cứu xã hội", "Ngôn ngữ tự nhiên", "Nông nghiệp đô thị", "Địa lý kinh tế",
    "Kỹ thuật âm thanh", "Đọc hiểu văn bản", "Hệ thống điện", "Vật lý bán dẫn",
)


def subsets(fields):
    for count in range(len(fields) + 1):
        yield from combinations(fields, count)


def historical_cases(r2):
    private_file(r2, PANEL_SHA)
    p07b = list(build_cases())
    r2_cases = [case for case, _ in panel_cases(r2).values()]
    prior = [*p07b, *r2_cases]
    aliases = [set(axis) for axis in zip(*(material(c.method, c.target) for c in prior), strict=True)]
    names = {case.group for case in prior}
    templates = {prior_material(case)[1] for case in prior}
    rejected = set()
    by_group = defaultdict(dict)
    for case in r3_candidates():
        keys = material(case.method, case.target)
        if case.group in names or prior_material(case)[1] in templates or any(
            key in known for key, known in zip(keys, aliases, strict=True)
        ):
            rejected.add(case.group)
        by_group[case.group][keys[0]] = case
    # P10 recorded zero WAF removals. Recreate its retained controls and check
    # the original artifact SHA rather than assuming the reconstruction matches.
    r3 = [case for group, members in by_group.items() if group not in rejected for case in members.values()]
    rows = [dict(group=c.group, method=c.method, target=c.target, scope=c.scope) for c in r3]
    payload = (json.dumps(rows, allow_nan=False, indent=2, sort_keys=True) + "\n").encode()
    if (len(p07b), len(r2_cases), len(r3)) != (1086, 706, 1321) or hashlib.sha256(payload).hexdigest() != R3_SHA:
        raise ValueError("Historical benign denominators or R3 checksum changed")
    return {"P07B": p07b, "R2_FRESH": r2_cases, "R3_FRESH": r3}


def parameters(index):
    return {
        "majorId": 180 + index, "classId": 700 + index, "status": STATUSES[index % len(STATUSES)],
        "page": 16 + index % 13, "size": 11 + index % 27,
        "direction": ("ASC", "DESC")[index % 2],
    }


def fixture(method, target, status=200, body=None):
    return Case("v3", method, target, status, "application/json" if body is not None else "",
                json.dumps(body, ensure_ascii=False).encode() if body is not None else b"",
                "CONTROLLED_LOOPBACK")


def contract_cases():
    yield from planned_cases()
    for route, filters in (("/api/students", STUDENT_FILTERS), ("/api/me/academic/classmates", CLASSMATE_FILTERS)):
        for names in subsets(filters):
            for index, subject in enumerate(SUBJECTS):
                params = parameters(index)
                yield fixture("GET", query(route, search=subject, **{name: params[name] for name in names}))
                if names:
                    yield fixture("GET", query(route, **{name: params[name] for name in names}))
    for route in ("/api/majors", "/api/classes", "/api/faculties", "/api/training-programs", "/api/users",
                  "/api/access-logs"):
        filters = ("page", "size", "direction") if route.endswith("access-logs") else ("page", "size")
        for names in subsets(filters):
            for index in range(36):
                params = parameters(index)
                target = query(route, **{name: params[name] for name in names}) if names else route
                yield fixture("GET", target)
    for index in range(200, 232):
        for item in ("classes", "faculties", "majors", "training-programs", "students", "users", "access-logs"):
            yield fixture("GET", f"/api/{item}/{index}")
        yield fixture("GET", f"/api/students/{index}/completion")
        for item in ("addresses", "emergency-contacts", "family-members", "post-graduation-contacts"):
            for route in (f"/api/students/{index}/{item}", f"/api/me/{item}"):
                yield fixture("GET", route)
                detail = f"{route}/{index + 20}"
                yield fixture("GET", detail)
                yield fixture("DELETE", detail, 204)
            # Address fixture omits residential details and uses public type field only.
            route = f"/api/students/{index}/addresses"
            yield fixture("POST", route, 201, {"addressType": "CURRENT", "current": True})
            yield fixture("PUT", f"{route}/{index + 20}", 200, {"addressType": "CURRENT", "current": True})
    for route in ("/api/profile-options", "/api/me/completion", "/api/me/academic", "/api/me/profile"):
        yield fixture("GET", route)
    yield fixture("PUT", "/api/me/profile", body={"nationality": "Việt Nam"})
    yield fixture("POST", "/api/me/addresses", 201, {"addressType": "CURRENT", "current": True})
    yield fixture("GET", "/api/auth/csrf")
    yield fixture("GET", "/api/auth/me")
    yield fixture("POST", "/api/auth/login", body={})
    yield fixture("POST", "/api/auth/logout", 204)


def records(cases):
    result = []
    for case in cases:
        shape = material(case.method, case.target)[2].hex()
        row = dict(group=shape, template_sha256=shape, method=case.method, target=case.target,
                   scope=case.scope, unicode=not unquote(case.target, errors="strict").isascii())
        privacy(row)
        result.append(row)
    return result


def template_roles(rows):
    strata = defaultdict(set)
    for row in rows:
        strata[(row["scope"], row["method"], row["unicode"])].add(row["template_sha256"])
    roles = {}
    for shapes in strata.values():
        for index, shape in enumerate(sorted(shapes)):
            # Calibration roles get isolated groups. Sparse method strata retain training support.
            roles[shape] = ADAPT_ROLES[(0, 0, 0, 0, 1, 2)[index % 6]]
    return roles


def count(rows):
    shapes = Counter(row["template_sha256"] for row in rows)
    return {
        "rows": len(rows), "by_scope": dict(Counter(r["scope"] for r in rows)),
        "by_method": dict(Counter(r["method"] for r in rows)),
        "by_role": dict(Counter(r["role"] for r in rows if "role" in r)),
        "unicode_rows": sum(r["unicode"] for r in rows),
        "unique_templates": len(shapes), "template_kish": effective(shapes),
    }


def publish_rows(path, rows):
    def write(tmp):
        with tmp.open("w") as stream:
            for row in rows:
                stream.write(json.dumps(row, sort_keys=True, allow_nan=False) + "\n")
    publish_file(path, write)
    return digest(path)


def waf_cross_screen(waf, panels):
    """Remove whole overlapping templates before publishing the novelty controls."""
    private_file(waf, DATA_SHA)
    axes = ("exact", "canonical", "template")
    panel_keys = {}
    for name, cases in panels.items():
        table = tuple(defaultdict(set) for _ in axes)
        for case in cases:
            keys = material(case.method, case.target)
            for axis, key in enumerate(keys):
                table[axis][key].add(keys[2])
        panel_keys[name] = table

    seen_roles = Counter()
    counts = {name: {role: Counter(dict.fromkeys(axes, 0)) for role in EXPECTED} for name in panels}
    positive_counts = {name: {role: Counter(dict.fromkeys(axes, 0)) for role in EXPECTED}
                       for name in panels}
    blocked = {name: set() for name in panels}
    columns = ("role", "method", "url", "label")
    parquet = pq.ParquetFile(waf)
    for block in parquet.iter_batches(columns=columns, batch_size=8192, use_threads=False):
        batch = block.to_pydict()
        for role, method, url, label in zip(*(batch[key] for key in columns), strict=True):
            target = origin_view(url)
            if role not in EXPECTED or label not in (0, 1) or target is None:
                raise ValueError("Unexpected admitted WAF row metadata")
            seen_roles[role] += 1
            keys = material(method, target)
            for name, table in panel_keys.items():
                for axis, field, key in zip(axes, table, keys, strict=True):
                    matches = field.get(key)
                    if not matches:
                        continue
                    counts[name][role][axis] += 1
                    if label:
                        positive_counts[name][role][axis] += 1
                    # Require all-axis novelty for unseen. Adapt may reuse the
                    # WAF template contract but never its exact/canonical rows.
                    if name == "UNSEEN" or axis != "template":
                        blocked[name].update(matches)
    if seen_roles != EXPECTED:
        raise ValueError("WAF Development role support changed")

    kept = {name: [case for case in cases
                   if material(case.method, case.target)[2] not in blocked[name]]
            for name, cases in panels.items()}
    evidence = {
        "status": "VERIFIED_UNSEEN_ZERO_EXACT_CANONICAL_TEMPLATE_AFTER_SCREEN",
        "waf_sha256": DATA_SHA,
        "waf_role_support": seen_roles,
        "matches_before_filter_waf_rows": counts,
        "positive_matches_before_filter_waf_rows": positive_counts,
        "excluded_templates": {name: len(keys) for name, keys in blocked.items()},
        "excluded_benign_rows": {name: len(cases) - len(kept[name]) for name, cases in panels.items()},
        "retained_unseen_overlap_waf_rows": {
            role: dict.fromkeys(axes, 0) for role in EXPECTED
        },
    }
    return kept["ADAPT"], kept["UNSEEN"], evidence


def build(output, r2, waf):
    if output.resolve().is_relative_to(ROOT) or output.stat().st_mode & 0o777 != 0o700:
        raise ValueError("Expected private output outside Git, mode 0700")
    prior = historical_cases(r2)
    exact_seen = set()
    embargo = set()
    for cases in prior.values():
        for case in cases:
            exact, canonical, shape = material(case.method, case.target)
            exact_seen.update((exact, canonical))
            embargo.add(shape)
    # Prespecify one nested POST shape for adaptation so it learns real writes.
    # Self-service POST remains a disjoint template for the strict controls.
    reserved_adapt = {material("POST", "/api/students/1/addresses")[2]}

    adaptation, unseen = [], []
    seen = set()
    for case in contract_cases():
        exact, canonical, shape = material(case.method, case.target)
        if exact in seen or canonical in seen:
            continue
        seen.update((exact, canonical))
        if exact in exact_seen or canonical in exact_seen:
            continue
        if shape in embargo or shape in reserved_adapt:
            adaptation.append(case)
        else:
            unseen.append(case)

    adaptation, unseen, waf_evidence = waf_cross_screen(waf, {"ADAPT": adaptation, "UNSEEN": unseen})
    # Exercise parser-level HTTP and JSON format locally. DTO/business acceptance
    # is separate; the loopback is an isolated contract fixture, not Student Web.
    fixture_exchange([*adaptation, *unseen])
    adapt_rows, unseen_rows = records(adaptation), records(unseen)
    roles = template_roles(adapt_rows)
    for row in adapt_rows:
        row["role"] = roles[row["template_sha256"]]

    overlap = {}
    fresh = [material(c.method, c.target) for c in unseen]
    for name, source in dict(prior, BENIGN_ADAPT=adaptation).items():
        keys = tuple(set() for _ in range(3))
        for case in source:
            for axis, value in zip(keys, material(case.method, case.target), strict=True):
                axis.add(value)
        overlap[name] = dict(zip(("exact", "canonical", "template"),
                                 (sum(row[i] in keys[i] for row in fresh) for i in range(3)), strict=True))
    if any(any(axes.values()) for axes in overlap.values()):
        raise ValueError("Unexpected cross-panel identity overlap")

    hist_files = {}
    for name in ("P07B", "R3_FRESH"):
        filename = name.lower().replace("_", "-") + "-reference.jsonl"
        hist_files[filename] = publish_rows(output / filename, records(prior[name]))
    adapt_stats, unseen_stats = count(adapt_rows), count(unseen_rows)
    adapt_sha = publish_rows(output / "benign-adapt.jsonl", adapt_rows)
    unseen_sha = publish_rows(output / "benign-unseen-test.jsonl", unseen_rows)
    requirements = {"rows": 600, "unique_templates": 40, "unicode_rows": 250}
    deficits = {name: threshold - unseen_stats[name] for name, threshold in requirements.items()
                if unseen_stats[name] < threshold}
    evidence = {
        "state": "PARTIAL_STRICT_FRESH_NOT_QUALIFIED" if deficits else "PRELOCK_SYNTHETIC_CONTROLS",
        "gate_passed": not deficits,
        "provenance": "SYNTHETIC_STUDENT_WEB_ROUTE_CONTRACT_LOOPBACK",
        "benign_adapt": {"sha256": adapt_sha, **adapt_stats},
        "benign_unseen_test": {"sha256": unseen_sha, **unseen_stats},
        "files": {
            "adapt": {"filename": "benign-adapt.jsonl", "sha256": adapt_sha},
            "test": {"filename": "benign-unseen-test.jsonl", "sha256": unseen_sha},
            "p07b": {"filename": "p07b-reference.jsonl", "sha256": hist_files["p07b-reference.jsonl"]},
            "r3": {"filename": "r3-fresh-reference.jsonl", "sha256": hist_files["r3-fresh-reference.jsonl"]},
        },
        "reference_sha256": hist_files, "r3_reconstruction_original_sha256": R3_SHA,
        "historical_denominator": {name: len(cases) for name, cases in prior.items()},
        "unseen_cross_panel_overlap_counts": overlap, "waf_cross_screen": waf_evidence,
        "loopback_exchanges": len(adaptation) + len(unseen),
        "unicode_known_contract_templates": 2 ** len(STUDENT_FILTERS) + 2 ** len(CLASSMATE_FILTERS),
        "unicode_novel_contract_templates": len({row["template_sha256"] for row in unseen_rows if row["unicode"]}),
        "registered_requirements": requirements, "requirement_deficits": deficits,
        "independent_native_sample_claim": False, "holdout_evaluation_runs": 0,
    }
    publish_json(output / "benign-evidence.json", evidence)
    return evidence


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--r2", required=True, type=Path)
    cli.add_argument("--waf", required=True, type=Path)
    cli.add_argument("--output", required=True, type=Path)
    os.umask(0o077)
    try:
        print(json.dumps(build(**vars(cli.parse_args())), indent=2))
    except (OSError, ValueError):
        cli.exit(2, "Benign fixture generation or lineage verification failed. No request data printed.\n")


if __name__ == "__main__":
    main()
