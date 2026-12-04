"""Build private benign controls and document template collisions before evaluation."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
import json
import os
from pathlib import Path
from urllib.parse import unquote

import pyarrow.parquet as pq

from p07b_build_benign_corpus import Case, build_cases, effective, material, query, summarized_scores
from p08b_diagnostics import ABI, CONTROL, native
from p08br21_audit import DATA_SHA, PANEL_SHA, panel_cases, private_file
from p08br2_project import material as wire_keys, origin_view, signature
from p10_research_checkpoint import publish_json
from projector_v21 import project

TERMS = (
    "Giáo trình thực hành", "Hướng dẫn nhập học", "Lịch thực tập", "Đề cương học phần",
    "Kết quả nghiên cứu", "Chương trình đào tạo", "Cơ khí ứng dụng", "Đồ án tốt nghiệp",
    "Kiến thức cơ sở", "Môi trường và xã hội", "Điện tử công suất", "Truyền thông số",
    "Học bổng khuyến học", "Quản lý dự án", "Mô hình dữ liệu", "Hệ thống nhúng",
    "Kinh tế tuần hoàn", "Quy hoạch đô thị", "Phương pháp định lượng", "Dự báo thời tiết",
    "Giao thông bền vững", "Phát triển phần mềm", "Bản đồ học tập", "Ngôn ngữ học",
    "Mạng máy tính", "An toàn lao động", "Kiểm thử phần mềm", "Năng lượng sạch",
    "Công nghệ vật liệu", "Mỹ thuật ứng dụng", "Sinh thái học", "Quản trị chất lượng",
)
FIELDS = {"majorId": 31, "classId": 44, "status": "ACTIVE", "page": 3, "size": 8}


def candidates():
    for count in range(len(FIELDS) + 1):
        for keys in combinations(FIELDS, count):
            namespace = "student-search-" + ("-".join(keys) or "plain")
            for text in TERMS:
                yield Case(namespace, "GET", query("/api/students", search=text, **{k:FIELDS[k] for k in keys}))
    for fields in ((), ("page",), ("size",), ("page","size")):
        for text in TERMS:
            yield Case("classmates-search-" + "-".join(fields), "GET",
                       query("/api/me/academic/classmates", search=text, **{k:FIELDS[k] for k in fields}))
    # Real public route templates have limited support after the prior runs.
    # These are considered even if the overlap checks ultimately exclude all of them.
    for resource in ("classes", "faculties", "majors", "training-programs"):
        for i in range(47,79):
            yield Case("catalog-"+resource+"-one-key", "GET", query("/api/"+resource,size=i))
            yield Case("catalog-"+resource+"-bare", "GET", "/api/"+resource)
    for route in ("/academic","/profile","/account","/catalog","/faculty","/programs","/login","/students"):
        for filter_key in ("","section","offset","tab"):
            for value in range(8,24):
                target=query(route,**{filter_key:value}) if filter_key else route
                yield Case("navigation-"+route+"-"+filter_key, "GET", target)


def alias_keys(case):
    return wire_keys(case.method, case.target)


def overlap_batch(arg):
    rows, exact, template, vectors = arg
    contaminated = set()
    for method, url in rows:
        target = origin_view(url)
        if target is None:
            raise ValueError("Admitted TRAIN target could not be projected")
        key, near, shape = wire_keys(method, target)
        contaminated.update(exact.get(key, ()))
        contaminated.update(exact.get(near, ()))
        contaminated.update(template.get(shape, ()))
        state, vector = project(method, target)
        if state != "SCORED":
            raise ValueError("Unexpected projection abstention in registered TRAIN")
        contaminated.update(vectors.get(signature(vector), ()))
    return contaminated


def build(train, r2_panel, scorer, ort, output, evidence):
    if output.parent.resolve().is_relative_to(Path(__file__).resolve().parents[2]):
        raise ValueError("Private panel must remain outside Git")
    if output.parent.stat().st_mode & 0o777 != 0o700:
        raise ValueError("Private panel directory must have mode 0700")
    private_file(train, DATA_SHA)
    private_file(r2_panel, PANEL_SHA)
    prior = list(build_cases()) + [case for case, _ in panel_cases(r2_panel).values()]
    seen_workflows = {case.group for case in prior}
    old_aliases = [set(xs) for xs in zip(*(alias_keys(case) for case in prior), strict=True)]
    old_templates = {material(case)[1] for case in prior}
    rejected = set()
    groups = defaultdict(dict)
    for case in candidates():
        keys = alias_keys(case)
        if case.group in seen_workflows or material(case)[1] in old_templates or any(
            key in seen for key,seen in zip(keys,old_aliases,strict=True)
        ):
            rejected.add(case.group)
        groups[case.group][keys[0]] = case
    exact, template, vectors = (defaultdict(set) for _ in range(3))
    for group,members in groups.items():
        if group in rejected:
            continue
        for case in members.values():
            key, near, shape = alias_keys(case)
            state, vector = project(case.method,case.target)
            if state != "SCORED":
                raise ValueError("New case is outside the frozen projector contract")
            exact[key].add(group)
            exact[near].add(group)
            template[shape].add(group)
            vectors[signature(vector)].add(group)
    overlaps=set()
    train_count=0
    with ProcessPoolExecutor(max_workers=2) as workers:
        for block in pq.ParquetFile(train).iter_batches(columns=["role","method","url"],batch_size=8192,use_threads=False):
            data=block.to_pydict()
            selected=[(m,u) for r,m,u in zip(data["role"],data["method"],data["url"],strict=True) if r=="TRAIN"]
            train_count+=len(selected)
            for groups_hit in workers.map(overlap_batch,(
                (selected[offset:offset+4096],exact,template,vectors) for offset in range(0,len(selected),4096)
            )):
                overlaps.update(groups_hit)
    if train_count != 399019:
        raise ValueError("Frozen TRAIN denominator differs")
    keep=[case for g,members in groups.items() if g not in rejected|overlaps for case in members.values()]
    identities = [alias_keys(c)[0] for c in keep]
    if len(set(identities)) != len(identities):
        raise ValueError("Duplicate retained request")
    # Statistical groups use route/method/keys, never the arbitrary group name.
    by_scope=Counter(c.scope for c in keep)
    templates=Counter(alias_keys(c)[2] for c in keep)
    unicode_count=sum(not unquote(c.target).isascii() for c in keep)
    ready=(len(keep)>=600 and effective(templates)>=40 and unicode_count>=200 and
           set(by_scope)=={"SIGNED","DIRECT","EDGE_NON_API"})
    frames=[dict(schema=ABI,mode="HTTPS_EDGE_SHADOW",method=c.method,target=c.target) for c in keep]
    baseline=native(CONTROL,scorer,ort,frames) if frames else []
    paired=list(zip(keep,baseline,strict=True))
    report={
        "status":"SEALED_SYNTHETIC_CONTROLS" if ready else "PARTIAL_SYNTHETIC_CONTROLS_BELOW_GATE",
        "prior_panels":{"p07b":len(prior)-706,"r2":706},"train_rows_checked":train_count,
        "candidate_rows":sum(map(len,groups.values())),"retained_rows":len(keep),
        "distinct_templates":len(templates),"effective_template_groups":effective(templates),
        "unicode_rows":unicode_count,"observation_scopes":by_scope,
        "workflows_removed_prior_panel":len(rejected),
        "workflows_removed_waf_train":len(overlaps),
        "retained_overlap_exact_near_template_or_abi_vector":0,
        "r37_baseline":{scope:summarized_scores([(c,s) for c,s in paired if c.scope==scope],.7664756774902344)
                        for scope in by_scope},
        "source":"New synthetic benign request control. Independent native generalization remains unverified.",
        "new_model_training_runs":0,"holdout_evaluation_runs":0,
    }
    from p10_research_checkpoint import digest
    publish_json(output,[dict(group=c.group,method=c.method,target=c.target,scope=c.scope) for c in keep])
    report["private_panel_sha256"]=digest(output)
    publish_json(evidence,report)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    for name in ("train","r2_panel","scorer","ort","output","evidence"):
        cli.add_argument(name,type=Path)
    build(**vars(cli.parse_args()))
