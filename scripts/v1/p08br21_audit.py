"""Audit a locked Development artifact and benign panel without exporting vectors."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
import json
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

from p07_seal_holdout import digest
from p08b_isolate_raw_development import ROOT, path_sha
from p08b_diagnostics import ABI as R37_ABI, CONTROL, native, summarize
from p08b_research import protocol, train_inputs
from p08br2_fresh_benign import fixtures, material as fixture_material
from p08br2_project import collision, material, origin_view, signature
from projector_v21 import DIM, project

DATA_SHA = "3653d4bedeeb7787db8712880d942d12fcfda6ad78abf185fb282bb282b1c5cd"
PANEL_SHA = "92c6c039255fd25681ba82c95762a73ef1ea30892e655971f64862b1a264dbe3"
ROLES = ("TRAIN", "VALIDATION", "CAL_FIT", "CAL_OP")
EXPECTED = {role: count for role, count in zip(ROLES, (399019, 1325, 3627, 1090), strict=True)}


def private_file(path, pin):
    if (
        path.resolve().is_relative_to(ROOT) or path.stat().st_mode & 0o777 != 0o600
        or path_sha(path) != pin
    ):
        raise ValueError("A locked private research input does not match")


def project_batch(batch):
    output = []
    for role, component, label, method, url in batch:
        target = origin_view(url)
        state, vector = project(method, target)
        row = (role, component, label, state)
        if vector is None:
            output.append((*row, None, None))
            continue
        canonical = material(method, target)[0] if role == "TRAIN" else None
        output.append((*row, signature(vector), canonical))
    return output


def panel_cases(panel):
    catalog = {digest(fixture_material(case)[0]): case for case in fixtures()}
    loaded = {}
    for item in map(json.loads, panel.read_text().splitlines()):
        index = item["id"]
        case = catalog[index]
        if index in loaded or (
            (case.group, case.scope, case.method, digest(fixture_material(case)[1]))
            != (item["workflow"], item["scope"], item["method"], item["template_sha256"])
        ):
            raise ValueError("Pinned benign panel does not match its committed builder")
        loaded[index] = (case, item)
    if len(loaded) != 706 or len({case.group for case, _ in loaded.values()}) != 50:
        raise ValueError("Unexpected benign panel support")
    return loaded


def prefixed_counts(panels):
    counts = Counter()
    for role, panel in panels.items():
        for v, g, classes in zip(panel.x, panel.group, panel.counts, strict=True):
            prefix = signature(v)
            for label, n in enumerate(classes):
                if n:
                    counts[role, int(g), label, prefix] += int(n)
    return counts


def audit(data, publisher, panel, baseline, scorer, ort, output):
    private_file(data, DATA_SHA)
    private_file(panel, PANEL_SHA)
    plan = protocol()
    historical, _ = train_inputs(publisher, plan)
    expected = prefixed_counts(historical)
    previous_panel = panel_cases(panel)
    cases = [(case, record) for case, record in previous_panel.values()]
    fresh_pins = defaultdict(set)
    fresh_canonical = defaultdict(set)
    fresh_abstain = Counter()
    for case, record in cases:
        state, vector = project(case.method, case.target)
        if vector is None:
            fresh_abstain[state] += 1
        else:
            fresh_pins[signature(vector)].add(case.group)
        fresh_canonical[material(case.method, case.target)[0]].add(case.group)

    signatures = {role: set() for role in ROLES}
    train_tallies = defaultdict(lambda: [0, 0])
    covered, total, prefixes = Counter(), Counter(), Counter()
    refused = defaultdict(Counter)
    fresh_overlaps = set()
    coordinate = -1
    with ProcessPoolExecutor(max_workers=2) as pool:
        parquet = pq.ParquetFile(data)
        cols = ["row_coord_id", "role", "component_id", "label", "method", "url"]
        for batch in parquet.iter_batches(columns=cols, batch_size=8192, use_threads=False):
            values = batch.to_pydict()
            coordinates = values.pop("row_coord_id")
            if coordinates[0] <= coordinate or any(x >= y for x, y in zip(coordinates, coordinates[1:])):
                raise ValueError("Development coordinates changed")
            coordinate = coordinates[-1]
            rows = list(zip(*(values[col] for col in cols[1:]), strict=True))
            if any(row[0] not in ROLES or row[2] not in (0, 1) for row in rows):
                raise ValueError("Unexpected role or source label")
            for result in pool.map(project_batch, (rows[i:i + 1024] for i in range(0, len(rows), 1024))):
                for role, component, label, state, vec, key in result:
                    total[role] += 1
                    if vec is None:
                        refused[role][state] += 1
                        continue
                    covered[role] += 1
                    prefixes[role, component, label, vec[:400]] += 1
                    signatures[role].add(vec)
                    if role == "TRAIN":
                        train_tallies[vec][label] += 1
                        fresh_overlaps.update(fresh_pins.get(vec, ()))
                        fresh_overlaps.update(fresh_canonical.get(key, ()))
    if total != EXPECTED:
        raise ValueError("Cohort denominator changed")
    keep = [(case, rec) for case, rec in cases if case.group not in fresh_overlaps]
    scopes = Counter(case.scope for case, _ in keep)
    scope_groups = len({case.group for case, _ in keep})
    unicode_count = sum(rec["unicode"] for _, rec in keep)
    panel_passing = (
        len(keep) >= 500 and scope_groups >= 30 and unicode_count >= 150 and not fresh_abstain
        and set(scopes) == {"SIGNED", "DIRECT", "EDGE_NON_API"}
    )
    r37 = None
    if not fresh_overlaps:
        prior_baseline = json.loads(baseline.read_text())
        if prior_baseline["panel_sha256"] != PANEL_SHA:
            raise ValueError("R37 baseline uses another panel")
        r37 = prior_baseline["r37_baseline"]
    elif panel_passing:
        frames = [dict(schema=R37_ABI, mode="HTTPS_EDGE_SHADOW", method=c.method, target=c.target) for c, _ in keep]
        outcomes = native(CONTROL, scorer, ort, frames)
        r37 = {}
        for scope in (*sorted(scopes), "UNICODE"):
            ix = [i for i, (case, rec) in enumerate(keep) if case.scope == scope or (scope == "UNICODE" and rec["unicode"])]
            r37[scope] = summarize(
                [keep[i][0] for i in ix], [outcomes[i] for i in ix], plan["ai_control"]["threshold"],
            )

    report = dict(
        data_sha256=DATA_SHA, dimension=DIM, rows_by_role=total, projected_by_role=covered,
        refusals_by_role=refused, frozen_uri100_prefix_exact=prefixes == expected,
        overlap={f"{a}|{b}": len(signatures[a] & signatures[b]) for a, b in combinations(ROLES, 2)},
        train=collision(train_tallies), holdout_evaluation_runs=0, new_model_training_runs=0,
        fresh=dict(
            source_panel_sha256=PANEL_SHA, groups_embargoed=len(fresh_overlaps), rows=len(keep),
            groups=scope_groups, unicode=unicode_count, scopes=scopes, abstain=fresh_abstain,
            passed=panel_passing, r37_baseline=r37,
            retained_ids_sha256=digest(json.dumps(sorted(rec["id"] for _, rec in keep))),
        ),
    )
    with output.open("x") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
        stream.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("data", "publisher", "panel", "baseline", "scorer", "ort", "output"):
        parser.add_argument(name, type=Path)
    try:
        audit(**vars(parser.parse_args()))
    except Exception as error:
        parser.exit(2, f"Private Development audit stopped ({type(error).__name__}). Input values withheld.\n")


if __name__ == "__main__":
    main()
