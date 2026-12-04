"""Build and prove separation of a new offline benign control panel."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
from urllib.parse import unquote

import pyarrow.parquet as pq

from p07_seal_holdout import ROOT, digest, sha
from p07b_build_benign_corpus import Case, material, query, effective
from p08b_diagnostics import ABI as R37_ABI, CONTROL, benign_cases, native, summarize
from p08b_research import protocol
from p08br2_project import material as request_keys, origin_view, projection, signature

SCOPES = {"SIGNED", "DIRECT", "EDGE_NON_API"}
TERMS = ("Phương pháp nghiên cứu", "Tổng quan công nghệ", "Kỹ thuật mô phỏng", "Thông tin học phần",
         "Hệ thống phân tán", "Dữ liệu giáo dục", "Kiến trúc phần mềm", "Mạng và truyền thông",
         "Kinh tế học", "Lý thuyết đồ thị", "Phát triển bền vững", "Thống kê ứng dụng")


def fixtures():
    for resource in ("classes", "faculties", "majors", "training-programs"):
        for key in ("page","size"):
            for i in range(7, 33):
                yield Case(f"r2-signed-{resource}-{key}", "GET", query(f"/api/{resource}", **{key:i}))
    for role in ("ACTIVE","GRADUATED","SUSPENDED","INACTIVE"):
        for extra in ("majorId","classId"):
            for i, topic in enumerate(TERMS):
                for phase, page in (("buổi chiều",4), ("học kỳ mới",7)):
                    text = topic + " " + phase + " " + " ".join(["chuyên đề thực hành"] * (i % 3))
                    yield Case(f"r2-student-filter-{role.lower()}-{extra}", "GET",
                               query("/api/students", status=role, search=text, page=page, size=15,
                                     **{extra:11+i}))
    for path in ("/api/students", "/api/me/academic/classmates"):
        for mechanic in ("advanced-phrase","utf8-with-offset","compact-filters","maximum-size"):
            for i, topic in enumerate(TERMS, start=1):
                stem = topic + " " + "thực hành nâng cao " * i
                yield Case(f"r2-{path.split('/')[-1]}-{mechanic}", "GET",
                           query(path, search=f"{stem}{mechanic.replace('-', ' ')}", page=i+10, size=10+i))
    for resource in ("addresses","emergency-contacts","family-members","post-graduation-contacts"):
        for target in ("self","student"):
            for i in range(13, 35):
                path=f"/api/me/{resource}/{i}" if target=="self" else f"/api/students/{i}/{resource}/{i+3}"
                yield Case(f"r2-{target}-{resource}-detail", "GET", path)
    for action in ("HEAD","OPTIONS"):
        for resource in ("students","majors","faculties","training-programs","classes","users"):
            yield Case(f"r2-{action.lower()}-api-{resource}", action, f"/api/{resource}")
    for page in ("admin","forgot-password","change-password","activate"):
        yield Case(f"r2-portal-{page}", "GET", f"/{page}")
        yield Case(f"r2-portal-head-{page}", "HEAD", f"/{page}")
    for i in range(31,48):
        yield Case("r2-portal-student-detail","GET",f"/students/{i}")


def check_batch(job):
    rows, has_canonical, features = job
    overlaps = set()
    for method,url in rows:
        target = origin_view(url)
        exact = request_keys(method,target)[0]
        if exact in has_canonical:
            overlaps.update(has_canonical[exact])
        _, vector = projection(method,target)
        if vector is not None:
            overlap = features.get(signature(vector))
            if overlap:
                overlaps.update(overlap)
    return overlaps


def build(data, candidate_manifest, scorer, ort, output, checkpoint):
    if output.resolve().is_relative_to(ROOT) or output.parent.stat().st_mode & 0o777 != 0o700:
        raise ValueError("Output must stay in a private local research directory")
    audited = json.loads(candidate_manifest.read_text())
    if not audited["exact_legacy_multiset_equality"] or sha(data) != audited["data_sha256"]:
        raise ValueError("Expected audited Development data")
    previous = benign_cases()
    old_groups = {c.group for c in previous}
    old_keys = [set(x) for x in zip(*(material(c) for c in previous), strict=True)]
    cases = list(fixtures())
    grouped = defaultdict(list)
    for case in cases:
        grouped[case.group].append(case)
    overlap_p07b = {g for g, members in grouped.items() if g in old_groups or any(
        any(key in old_keys[i] for i,key in enumerate(material(case)[:2])) for case in members)}
    canonical, features = defaultdict(set), defaultdict(set)
    for case in cases:
        if case.group in overlap_p07b:
            continue
        canonical[request_keys(case.method,case.target)[0]].add(case.group)
        state, vector = projection(case.method,case.target)
        if vector is None:
            raise ValueError("Fresh fixture is outside the research ABI")
        features[signature(vector)].add(case.group)
    overlaps_waf = set()
    with ProcessPoolExecutor(max_workers=2) as workers:
        parquet = pq.ParquetFile(data)
        for batch in parquet.iter_batches(columns=["role","method","url"],batch_size=8192,use_threads=False):
            fields = batch.to_pydict()
            entries = [(m,url) for role,m,url in zip(fields["role"],fields["method"],fields["url"],strict=True) if role=="TRAIN"]
            for found in workers.map(check_batch, ((entries[i:i+4096],canonical,features) for i in range(0,len(entries),4096))):
                overlaps_waf.update(found)
    kept = [case for case in cases if case.group not in overlap_p07b | overlaps_waf]
    counts = Counter(c.scope for c in kept)
    groups = Counter(c.group for c in kept)
    unicode_count = sum(not unquote(c.target).isascii() for c in kept)
    if len({material(c)[0] for c in kept}) != len(kept):
        raise ValueError("Duplicate fixture identities")
    valid = len(kept) >= 500 and len(groups) >= 30 and unicode_count >= 150 and counts.keys() == SCOPES
    summary = {"verified_private_fixture_rows":len(kept),"workflow_groups":len(groups),"scope":counts,
               "effective_synthetic_workflow_support":effective(groups),"unicode_rows":unicode_count,
               "entire_workflows_excluded_p07b":len(overlap_p07b),"entire_workflows_excluded_waf":len(overlaps_waf),
               "fixture_origin":"Synthetic benign route-based controls. No independence claim.",
               "status":"PINNED_FOR_POST_LOCK_CANDIDATE_ONLY" if valid else "INSUFFICIENT_SCOPE_OR_SUPPORT_AFTER_EMBARGO"}
    if valid:
        control = protocol()["ai_control"]
        rows = native(CONTROL, scorer, ort, [
            dict(schema=R37_ABI, mode="HTTPS_EDGE_SHADOW", method=case.method, target=case.target)
            for case in kept
        ])
        with output.open("x") as file:
            for case in kept:
                keys = material(case)
                row = {"id":digest(keys[0]),"workflow":case.group,"template_sha256":digest(keys[1]),"method":case.method,
                       "scope":case.scope,"unicode":not unquote(case.target).isascii(),"research_label":"BENIGN"}
                file.write(json.dumps(row,sort_keys=True)+"\n")
        summary["panel_sha256"] = sha(output)
        summary["r37_baseline"] = {}
        for name in (*sorted(SCOPES),"UNICODE"):
            ix = [i for i,case in enumerate(kept) if (case.scope == name or
                  (name == "UNICODE" and not unquote(case.target).isascii()))]
            summary["r37_baseline"][name] = summarize([kept[i] for i in ix], [rows[i] for i in ix], control["threshold"])
    with checkpoint.open("x") as file:
        json.dump(summary,file,indent=2,allow_nan=False)
        file.write("\n")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("data","candidate_manifest","scorer","ort","output","checkpoint"):
        cli.add_argument(name,type=Path)
    args = cli.parse_args()
    try:
        build(**vars(args))
    except Exception:
        cli.exit(2,"Fresh benign separation or baseline check failed. No request content reported.\n")


if __name__ == "__main__":
    main()
