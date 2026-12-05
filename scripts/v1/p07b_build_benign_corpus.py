"""Build and measure a deterministic Student Web benign panel completely offline."""
import argparse
from collections import Counter
from dataclasses import dataclass
import gzip
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import re
import sys
from urllib.parse import parse_qsl, unquote, urlencode, urlsplit

import numpy as np

from p07_build_panels import ABI, canonical, native_score, scenarios
from p07_evaluate import exact as exact_interval, matrix
from p07_seal_holdout import ROOT, digest, read_rows, sha

sys.path.insert(0, str(ROOT / "security-web/deploy/aws-r48"))
from gateway import observed_label

PROVENANCE = "SYNTHETIC_LAB_BENIGN_CONFIRMED"
PURPOSE = "REGRESSION_AND_FP_CONTROL"
ROLE = "BENIGN_HARD_NEGATIVE"
CATALOG = ("classes", "faculties", "majors", "training-programs")
LIMITS = (1, 5, 10, 15, 20, 25, 50, 100)
WINDOW = {"from": "2026-12-04T05:00:00Z", "until": "2026-12-04T05:01:00Z"}
SEARCHES = (
    ("engineering", ("Khoa Công nghệ", "Kỹ thuật phần mềm", "Cơ sở dữ liệu", "Mạng máy tính")),
    ("languages", ("Tiếng Việt", "Ngôn ngữ Anh", "Giao tiếp quốc tế", "Biên phiên dịch")),
    ("semester", ("Đợt bổ sung", "Học kỳ mùa hè", "Lớp buổi tối", "Ôn tập giữa kỳ")),
    ("writing", ("O'Neil", "Jean-Luc", "Lớp ghép A-B", "Bài viết định hướng")),
    ("electives", ("select an elective", "student union", "course update", "drop a course")),
    ("workshop", ("script writing", "design or practice", "reading and writing", "./tai-lieu/de-cuong.pdf")),
    ("long-label", tuple(" ".join([topic] * size) for topic, size in product(
        ("Phương pháp nghiên cứu", "Quản trị học thuật"), (5, 8)))),
)
SEARCH_CONTEXT = ("", " nhóm A", " thực hành", " cơ bản", " nâng cao", " buổi sáng")


@dataclass(frozen=True)
class Case:
    group: str
    method: str
    target: str
    status: int = 200
    media: str = ""
    body: bytes = b""
    session: str = "SIGNED_IN_ROLE"
    parser_only: bool = False

    @property
    def scope(self):
        if observed_label(self.method, self.target):
            return "SIGNED"
        return "DIRECT" if self.target.startswith("/api/") else "EDGE_NON_API"


def query(path, **params):
    return path + "?" + urlencode(params)


def course_body(collection, index, update):
    labels = ("Chương trình liên ngành", "Học phần nhập môn", "Học phần tự chọn", "Khối thực hành")
    label = f"{labels[index % len(labels)]} {index + 1}"
    active = not update or index % 3 != 0
    if collection == "classes":
        payload = dict(name=label, programId=index + 1, academicYear=f"{2024 + index % 3}-{2025 + index % 3}",
                       active=active)
    else:
        payload = dict(name=label, description="Nhóm kỹ năng và kiến thức cơ bản", active=active)
        if collection in ("faculties", "majors"):
            payload["shortCode"] = f"LAB{index + 1:03d}"
        if collection == "majors":
            payload["facultyId"] = index % 5 + 1
        if collection == "training-programs":
            del payload["description"]
            payload.update(majorId=index % 5 + 1, cohort=2024 + index // 5, degreeType="BACHELOR",
                           numberOfSemesters=8, totalCredits=120, requiredCredits=108, electiveCredits=12)
    return canonical(payload).encode()


def build_cases():
    for collection in CATALOG:
        path = "/api/" + collection
        for index, (page, size) in enumerate(product((0, 1, 3), LIMITS)):
            yield Case(f"{collection}-page-first", "GET", query(path, page=page, size=size))
            yield Case(f"{collection}-size-first", "GET", query(path, size=size, page=page + 4))
            yield Case(f"{collection}-detail", "GET", f"{path}/{index + 1}")
            yield Case(f"{collection}-create", "POST", path, 201, "application/json",
                       course_body(collection, index, False))
            yield Case(f"{collection}-edit", "PUT", f"{path}/{index + 1}", 200, "application/json",
                       course_body(collection, index, True))
            yield Case(f"{collection}-remove", "DELETE", f"{path}/{index + 1}", 204)
    for family, base in SEARCHES:
        for term, context in product(base, SEARCH_CONTEXT):
            term += context
            yield Case(f"student-search-{family}", "GET", query("/api/students", search=term, page=0))
            yield Case(f"classmate-search-{family}", "GET", query("/api/me/academic/classmates", search=term, size=20))
    for status in ("ACTIVE", "GRADUATED", "SUSPENDED", "INACTIVE"):
        for major, size, page in product((1, 2, 8, 9), (10, 20, 50), (0, 2)):
            yield Case(f"student-roster-{status.lower()}", "GET",
                       query("/api/students", status=status, majorId=major, page=page, size=size))
    for direction, page, size in product(("ASC", "DESC"), (0, 2, 4), LIMITS):
        yield Case(f"audit-sort-{direction.lower()}", "GET",
                   query("/api/access-logs", page=page, size=size, direction=direction))
    for root in ("profile", "academic", "addresses", "emergency-contacts", "family-members",
                 "post-graduation-contacts"):
        yield Case("self-service-" + root, "GET", "/api/me/" + root)
    yield from (
        Case("session-bootstrap", "GET", "/api/auth/csrf", session="ANONYMOUS"),
        Case("session-bootstrap", "GET", "/api/auth/me", 401, session="ANONYMOUS"),
        Case("session-login-mock", "POST", "/api/auth/login", 200, "application/json", b"{}",
             session="ANONYMOUS_MOCK_LOGIN"),
        Case("session-active", "GET", "/api/auth/me"),
        Case("session-active", "GET", "/api/me/completion"),
        Case("session-logout-mock", "POST", "/api/auth/logout", 204),
        Case("session-logout-mock", "GET", "/api/auth/me", 401, session="SIGNED_OUT"),
        Case("session-expected-denial", "GET", "/api/users", 403, session="STUDENT_ROLE"),
        Case("session-expected-denial", "GET", "/api/access-logs", 403, session="STUDENT_ROLE"),
        Case("api-method-semantics", "HEAD", "/api/classes"),
        Case("api-method-semantics", "OPTIONS", "/api/auth/csrf"),
        Case("profile-edit", "PUT", "/api/me/profile", 200, "application/json",
             canonical({"nationality": "Việt Nam", "placeOfBirth": "Đà Nẵng"}).encode())
    )
    for path in ("/", "/index.html", "/catalog", "/catalog?tab=program", "/students",
                 "/profile?tab=addresses", "/login"):
        yield Case("browser-navigation" if path != "/index.html" else "static-document", "GET", path)
    yield Case("static-document", "HEAD", "/index.html")
    for field, value in (("topic", "Cơ sở dữ liệu"), ("format", "academic notes")):
        yield Case("valid-form-format", "POST", "/lab/catalog-preview", 200,
                   "application/x-www-form-urlencoded", urlencode({field:value}).encode(), parser_only=True)
        boundary = "LabFormBoundary"
        body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"\r\n\r\n{value}"
                f"\r\n--{boundary}--\r\n").encode()
        yield Case("valid-multipart-format", "POST", "/lab/catalog-preview", 200,
                   f"multipart/form-data; boundary={boundary}", body, parser_only=True)


def material(case):
    parts = urlsplit(case.target)
    route = re.sub(r"/[0-9]+(?=/|$)", "/[id]", parts.path)
    fields = sorted(parse_qsl(parts.query, keep_blank_values=True))
    template = canonical((case.method, route, sorted(key for key, _ in fields), case.media.split(";")[0]))
    exact = canonical((case.method, parts.path, fields, case.media, sha256(case.body).hexdigest(), case.session))
    word_shape = tuple((key, re.sub(r"\s+", " ", value.lower().strip())) for key, value in fields)
    near = canonical((case.method, route, word_shape, case.media, case.session,
                      sha256(case.body).hexdigest() if case.body else None))
    return exact, template, near


def lineage_and_catalog(cases, scores):
    source = sha(Path(__file__))
    for case, score in zip(cases, scores, strict=True):
        exact, template, near = material(case)
        unit_id = digest("p07b-call:" + exact)
        group = digest("p07b-workflow:" + case.group)
        unicode_uri = not unquote(case.target).isascii()
        for gate in ("G03", "G06"):
            sample_id = digest(gate + unit_id)
            fingerprints = {"namespace": digest("p07b-public-synthetic-v1"), "exact": digest(exact),
                            "source": source, "session": group, "capture_group": group,
                            "template": digest(template),
                            "near_bands": [digest(f"{i}:{near}") for i in range(4)],
                            "vector": score.get("vector_digest") if gate == "G06" else None}
            in_scope = case.scope != "EDGE_NON_API" if gate == "G03" else case.scope == "SIGNED"
            row = dict(schema_version="evaluation-lineage-2", sample_id=sample_id, source_artifact_sha256=source,
                       gate=gate, unit="REQUEST", unit_id=unit_id,
                       task="RULE_DETECTION" if gate == "G03" else "AI_REQUEST_ANOMALY",
                       feature_abi=ABI if gate == "G06" else None, source_label="BENIGN",
                       research_label="BENIGN", label_basis="CONTROLLED_FIXTURE",
                       permission_ref=digest("P07B-owner-approved-isolated-benign-panel"),
                       adjudication_ref=digest(PROVENANCE + unit_id), reviewer_refs=[], independent_review=False,
                       role=ROLE, source_kind="CONTROLLED", collection_window=WINDOW,
                       fingerprints=fingerprints, in_scope="IN_SCOPE" if in_scope else "OUTSIDE_SCOPE",
                       observable_at="AT_DISPATCH" if gate == "G06" else "AFTER_REQUEST",
                       admission_reason="CONTROLLED_BENIGN_REGRESSION")
            catalog = dict(sample_id=sample_id, group_id=group, template_family=digest(template),
                           workflow=case.group, method=case.method, observation_scope=case.scope,
                           provenance=PROVENANCE, purpose=PURPOSE, mock_status=case.status,
                           media_group=case.media.split(";")[0] or "NONE",
                           parser_only=case.parser_only, auth_mock_only=case.session == "ANONYMOUS_MOCK_LOGIN",
                           percent_encoded_unicode_uri=unicode_uri,
                           utf8_body=not case.body.isascii())
            yield row, catalog


def write_lines(path, rows):
    with path.open("wb") as stream, gzip.GzipFile(filename="", fileobj=stream, mode="wb", mtime=0) as zipped:
        for row in rows:
            zipped.write((canonical(row) + "\n").encode())


def effective(groups):
    n = sum(groups.values())
    return n * n / sum(v * v for v in groups.values()) if n else 0


def summarized_scores(pairs, threshold):
    scored = [(case, s["score"]) for case, s in pairs if s["status"] == "SCORED"]
    abstained = Counter(s.get("reason", "UNKNOWN") for _, s in pairs if s["status"] == "ABSTAIN")
    rows = [dict(label="BENIGN", group=case.group, predicted=value > threshold) for case, value in scored]
    metrics = matrix(rows, False, 2000, 70437)
    values = [value for _, value in scored]
    flagged_groups = {case.group for case, value in scored if value > threshold}
    return {"requests": len(pairs), "scored": len(scored), "abstain": dict(abstained),
            "other": dict(Counter(s["status"] for _, s in pairs if s["status"] not in {"SCORED", "ABSTAIN"})),
            "fp": metrics["counts"]["fp"], "groups_scored": metrics["groups"],
            "exact_fpr_ci95": metrics["intervals_95"]["exact_binomial"]["fpr"],
            "cluster_fpr_ci95": metrics["intervals_95"]["cluster_bootstrap"]["fpr"],
            "any_fp_per_group_exact_ci95": exact_interval(len(flagged_groups), metrics["groups"]),
            "score_summary": dict(zip(("min","p50","p95","max"),np.quantile(values,[0,.5,.95,1]).tolist()))
            if values else None}


def rule_replay(cases, binary, support):
    from check_rule_quality_benign import replay

    summary = {}
    for name, cohort in (("POST_TLS_API", [case for case in cases if case.scope != "EDGE_NON_API"]),
                         ("PARSER_ONLY_EDGE_FIXTURE", [case for case in cases if case.parser_only])):
        captures = [(str(i), c.method, c.target, c.status, c.media, c.body) for i, c in enumerate(cohort)]
        seen = replay(binary, support, captures,
                      signed_indices={i for i, case in enumerate(cohort) if case.scope == "SIGNED"},
                      require_alert_free=False)
        flagged = set(seen.pop("alerted_cases"))
        seen.pop("cases")
        seen["flagged_requests"] = len(flagged)
        seen["flagged_by_scope"] = dict(Counter(case.scope for i, case in enumerate(cohort) if str(i) in flagged))
        summary[name] = seen
    return summary


def vector_pins(rows):
    x = np.asarray(rows, dtype="<f4").copy()
    x[x == 0] = 0
    return {sha256(row.tobytes()).hexdigest() for row in x}


def overlap(cases, outcomes, publisher, transfer):
    pins = json.loads((ROOT / "release/v1/p07-dataset-manifest.json").read_text())["artifacts"]["publisher_dev"]
    if sha(publisher) != pins["sha256"]:
        raise ValueError("P07 publisher development artifact checksum changed")
    panels = {}
    with np.load(publisher, allow_pickle=False) as data:
        for role in ("TRAIN", "VALIDATION", "CAL_FIT", "CAL_OP"):
            panels["WAF_" + role] = vector_pins(data[role + "_features"])
    evidence = json.loads((ROOT / "release/v1/p06-rca-evidence.json").read_text())
    for source, expected in evidence["historical_reproduction"]["cohort_checksums"]["transfer_sha256"].items():
        path = transfer / (source + ".npz")
        if sha(path) != expected:
            raise ValueError("transfer artifact checksum changed")
        with np.load(path, allow_pickle=False) as data:
            panels[source] = vector_pins(data["x"])
    numeric = {}
    for a, name in enumerate(panels):
        earlier = list(panels)[:a]
        numeric[name] = {other: len(panels[name] & panels[other]) for other in earlier}
    exposed = set().union(*panels.values())
    previous = [Case("p07-old", m, target, status) for _, m, target, _, status in scenarios()]
    previous_keys = [set(k) for k in zip(*(material(case) for case in previous))]
    test = [material(case) for case in cases]
    vector = [score.get("vector_digest") for score in outcomes]
    overlapping_groups = {case.group for case, keys, pin in zip(cases, test, vector, strict=True)
                          if pin in exposed or any(key in old for key, old in zip(keys, previous_keys, strict=True))}
    unseen = [case for case in cases if case.group not in overlapping_groups]
    return {"cross_publisher_exact_vector_collisions": numeric,
            "p07b_vs_publisher_scored_comparable":sum(v is not None for v in vector),
            "p07b_vs_publisher_vector_rows": {name:sum(v in pins for v in vector) for name,pins in panels.items()},
            "p07b_vs_previous_p07_overlap_rows":
                {name:sum(k[i] in previous_keys[i] for k in test)
                 for i,name in enumerate(("exact", "template", "near"))},
            "prior_control_history_check": "P07 URI/shape comparison uses default mock body/session for legacy descriptors",
            "preexisting_exposure_embargo_workflows": sorted(overlapping_groups),
            "preexisting_exposure_disjoint_workflows": len({c.group for c in cases} - overlapping_groups),
            "preexisting_exposure_disjoint_rows_by_scope": dict(Counter(case.scope for case in unseen)),
            "cross_publisher_raw_axes_status": "UNVERIFIED_INCOMPARABLE_LINEAGE_AND_RIGHTS",
            "p07b_fit_rows": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("out","scorer","ort_library","suricata","suricata_support","publisher","transfer"):
        parser.add_argument("--" + name.replace("_","-"), type=Path, required=True)
    args = parser.parse_args()
    cases = list(build_cases())
    exact, templates, near = (list(ids) for ids in zip(*(material(c) for c in cases)))
    if len(exact) != len(set(exact)):
        raise ValueError("duplicate canonical request material")
    scoped = Counter(case.scope for case in cases)
    unicode_scope = Counter(c.scope for c in cases if not unquote(c.target).isascii())
    workflow = Counter(c.group for c in cases if not c.parser_only and c.session != "ANONYMOUS_MOCK_LOGIN")
    if sum(workflow.values()) < 1000 or len(workflow) < 40 or sum(unicode_scope.values()) < 100:
        raise ValueError("benign corpus coverage floor not met")
    frames = [(c.group, c.method, c.target, "NONE", c.status) for c in cases]
    observations, threshold = native_score(frames, args.scorer, args.ort_library)
    if not all(s["status"] in {"SCORED","ABSTAIN"} for s in observations):
        raise ValueError("unexpected native scorer disposition")
    rows, catalog = zip(*lineage_and_catalog(cases, observations), strict=True)
    args.out.mkdir(parents=True, exist_ok=True)
    lineage_path = args.out / "benign-lineage.jsonl.gz"
    catalog_path = args.out / "benign-catalog.jsonl.gz"
    write_lines(lineage_path, rows)
    write_lines(catalog_path, catalog)
    cohorts = {leg: [(c, result) for c, result in zip(cases, observations, strict=True) if c.scope == leg]
               for leg in scoped}
    rule = rule_replay(cases, args.suricata, args.suricata_support)
    report = {"dataset": {"requests":len(cases), "student_contract_controls_excluding_parser_and_auth_mock":sum(workflow.values()),
                          "workflow_groups":len(workflow), "groups_all":len({c.group for c in cases}),
                          "effective_workflow_support":effective(workflow),
                          "effective_template_support":effective(Counter(templates)),
                          "group_class":"DESIGN_GROUPS_NOT_INDEPENDENT_PRODUCTION_SAMPLING",
                          "exact_duplicates":len(exact)-len(set(exact)), "unique_templates":len(set(templates)),
                          "unique_near_keys":len(set(near)),
                          "repeated_template_share":1-len(set(templates))/len(templates),
                          "methods":dict(Counter(c.method for c in cases)), "scope":dict(scoped),
                          "unicode_uri_by_scope":dict(unicode_scope),
                          "signed_unicode_uri_feasibility":"BLOCKED_CURRENT_GATEWAY_ALLOWLIST",
                          "lineage_rows":len(rows),
                          "files":{path.name:sha(path) for path in (catalog_path,lineage_path)}},
              "frozen_r37": {"threshold":threshold,"operator":">","production_scope_counts":{
                  leg: {"eligible":len(cohort) if leg == "SIGNED" else 0,
                        "out_of_scope":0 if leg == "SIGNED" else len(cohort),
                        "scored":sum(s["status"] == "SCORED" for _,s in cohort) if leg == "SIGNED" else 0}
                  for leg,cohort in cohorts.items()},
                  "offline_projector_by_leg":{leg:summarized_scores(cohort,threshold) for leg,cohort in cohorts.items()}},
              "rule":rule, "leakage":overlap(cases, observations, args.publisher, args.transfer)}
    print(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
