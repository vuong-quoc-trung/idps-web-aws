"""Locked V3 research on admitted WAF Development and generated Student controls."""

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import tempfile
import time

import joblib
import numpy as np
import onnx
import pyarrow.parquet as pq
from sklearn.ensemble import HistGradientBoostingClassifier

from p07_evaluate import calibration, exact, stats
from p08b_research import cgroup_readback, cohort, onnx_estimator, predict
from p08br21_audit import DATA_SHA, EXPECTED, private_file
from p08br2_post_lock import rust_project
from p08br2_project import ROOT, origin_view
from p08br2_train import operating_threshold, ort_session, weighted_fpr
from p10_research_checkpoint import arm_checkpoint, digest, exclusive_run, publish_file, publish_json

ABI_ROOT = ROOT / "ai-training/contracts/https-model-vnext-v3"
sys.path.insert(0, str(ABI_ROOT))
from projector_v3 import ABI, DIM, MODE, project

SEED = 70437
FPR_MAX = .01
RECIPES = {
    "HGB_BALANCED": dict(max_iter=120, max_leaf_nodes=31, learning_rate=.085,
                         min_samples_leaf=35, l2_regularization=2., adapt_weight=6.),
    "HGB_FINE": dict(max_iter=230, max_leaf_nodes=63, learning_rate=.075,
                     min_samples_leaf=25, l2_regularization=4., adapt_weight=12.),
}


def project_batch(items):
    features, labels, groups, states = [], [], [], Counter()
    for method, target, label, group in items:
        state, vector = project(method, target)
        states[state] += 1
        if vector is not None:
            features.append(vector)
            labels.append(label)
            groups.append(group)
    return np.asarray(features, np.float32).reshape((-1, DIM)), labels, groups, states


def waf_panels(path):
    """Project known Development roles only, without exporting text or vectors."""
    private_file(path, DATA_SHA)
    panels = {role: [np.empty((n, DIM), np.float32), np.empty(n, np.int8),
                     np.empty(n, np.int64), Counter(), Counter()]
              for role, n in EXPECTED.items()}
    offsets, observed = Counter(), Counter()
    parquet = pq.ParquetFile(path)
    if set(parquet.schema_arrow.names) != {"role", "row_coord_id", "method", "url",
                                          "label", "component_id", "protocol"}:
        raise ValueError("Unexpected WAF Development schema")
    with ProcessPoolExecutor(max_workers=2) as pool:
        for block in parquet.iter_batches(
            batch_size=8192, use_threads=False,
            columns=["role", "method", "url", "label", "component_id"],
        ):
            batch = block.to_pydict()
            chunks = {role: [] for role in EXPECTED}
            for role, method, url, label, group in zip(*batch.values(), strict=True):
                if role not in EXPECTED or label not in (0, 1):
                    raise ValueError("Unauthorized split or label")
                chunks[role].append((method, origin_view(url), label, group))
                observed[role] += 1
                panels[role][4][label] += 1
            for role, rows in chunks.items():
                if not rows:
                    continue
                x, y, groups, states, _ = panels[role]
                pieces = (rows[i:i+1024] for i in range(0, len(rows), 1024))
                for block_x, block_y, block_groups, block_states in pool.map(project_batch, pieces):
                    start, end = offsets[role], offsets[role] + len(block_y)
                    x[start:end], y[start:end], groups[start:end] = block_x, block_y, block_groups
                    offsets[role] = end
                    states.update(block_states)
    if observed != EXPECTED:
        raise ValueError("WAF Development split denominator changed")
    return {r: (p[0][:offsets[r]], p[1][:offsets[r]], p[2][:offsets[r]], p[3], p[4])
            for r, p in panels.items()}


def read_benign(path, pin):
    private_file(path, pin)
    with path.open() as stream:
        return [json.loads(line) for line in stream]


def benign_vectors(rows):
    outcomes = [project(row["method"], row["target"]) for row in rows]
    valid = [i for i, (_, vector) in enumerate(outcomes) if vector is not None]
    vectors = np.asarray([outcomes[i][1] for i in valid], np.float32).reshape((-1, DIM))
    return outcomes, valid, vectors


def panel_scores(session, rows):
    outcomes, valid, vectors = benign_vectors(rows)
    lookup = dict(zip(valid, predict(session, vectors)[0], strict=True)) if valid else {}
    return outcomes, vectors, lookup


def student_metrics(rows, outcomes, scores, cut):
    filters = {"SIGNED": lambda row: row["scope"] == "SIGNED",
               "DIRECT": lambda row: row["scope"] == "DIRECT",
               "UNICODE": lambda row: row["unicode"],
               "EDGE_NON_API": lambda row: row["scope"] == "EDGE_NON_API"}
    result = {}
    for name, include in filters.items():
        ids = [idx for idx, row in enumerate(rows) if include(row)]
        valid = [idx for idx in ids if idx in scores]
        fp = sum(scores[idx] > cut for idx in valid)
        result[name] = dict(requests=len(ids), scored=len(valid), fp=fp,
                            fpr=fp/len(valid) if valid else None,
                            fpr_exact_ci95=exact(fp, len(valid)),
                            abstain=dict(Counter(outcomes[idx][0] for idx in ids if idx not in scores)))
    return result


def waf_metrics(panel, scores, probabilities, cut):
    _, y, groups, states, labels = panel
    alert = scores > cut
    tp, fp = int(np.sum(alert & (y == 1))), int(np.sum(alert & (y == 0)))
    n0, n1 = labels[0], labels[1]
    cm = dict(tp=tp, fp=fp, tn=n0-fp, fn=n1-tp)
    return dict(counts=cm, **stats(cm), projected=len(y), labels=dict(labels),
                projection_dispositions=dict(states),
                recall_ci95=exact(tp, n1), fpr_ci95=exact(fp, n0),
                accuracy_ci95=exact(tp+n0-fp, n0+n1),
                calibration=calibration([dict(probability=float(v),
                    label="POSITIVE" if label else "BENIGN")
                    for v, label in zip(probabilities, y, strict=True)]),
                projected_component_weighted_fpr=weighted_fpr(scores,y,groups,cut))


def calc_threshold(panel, scores, benign, benign_scores):
    _, y, groups, _, _ = panel
    cuts = [operating_threshold(scores, y, groups)]
    for include in (lambda row: row["scope"] == "SIGNED",
                    lambda row: row["scope"] == "DIRECT", lambda row: row["unicode"]):
        negative = np.sort([benign_scores[i] for i, row in enumerate(benign)
                            if i in benign_scores and include(row)])
        cap = int(FPR_MAX * len(negative))
        if len(negative):
            cuts.append(float(negative[len(negative)-cap-1]))
    minimum = max(cuts)
    valid = [*scores[scores > minimum], *(s for s in benign_scores.values() if s > minimum)]
    return (minimum + min(valid)) / 2 if valid else minimum


def fit_model(arm, recipe, panel, adapt):
    train_x, train_y = panel[:2]
    _, _, benign_x = benign_vectors(adapt)
    x = np.concatenate([train_x, benign_x])
    y = np.r_[train_y, np.zeros(len(benign_x), np.int8)]
    mix = np.r_[np.ones(len(train_x)), np.full(len(benign_x), recipe["adapt_weight"])]
    cfg = {key: value for key, value in recipe.items() if key != "adapt_weight"}
    model = HistGradientBoostingClassifier(**cfg, early_stopping=False, random_state=SEED)
    start, cpu = time.monotonic(), time.process_time()
    model.fit(x, y, sample_weight=mix)
    if list(model.classes_) != [0, 1] or model.n_features_in_ != DIM:
        raise ValueError("Estimator ABI/class mismatch")
    return model, dict(arm=arm, wall_seconds=time.monotonic()-start,
                       cpu_seconds=time.process_time()-cpu, waf_rows=len(train_y), benign_rows=len(benign_x),
                       maxrss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


def score_in_rust(path, args, vectors):
    # The numeric worker and timing report never receive URI text.
    with tempfile.TemporaryDirectory(dir=args.directory) as work:
        rss_path = Path(work)/"rss-kib"
        runtime = subprocess.run(
            ["/usr/bin/time", "-o", str(rss_path), "-f", "%M", str(args.rust_score), str(path),
             digest(path), str(args.ort), str(DIM)],
            input="".join(json.dumps(row.tolist(), allow_nan=False)+"\n" for row in vectors),
            capture_output=True, text=True, check=True, timeout=120,
        )
        peak_rss_mib = int(rss_path.read_text())/1024
    rows = [json.loads(line) for line in runtime.stdout.splitlines()]
    if len(rows) != len(vectors):
        raise ValueError("Numeric parity did not account for all rows")
    return (np.asarray([row["score"] for row in rows], np.float32),
            [row["latency_ns"]/1e6 for row in rows[32:]], peak_rss_mib)


def post_lock(model, path, cut, validation, manifest, args):
    session = ort_session(onnx.load(path))
    x = validation[0]
    scores, prob = predict(session, x, True)
    metrics = waf_metrics(validation, scores, prob, cut)
    sources = {
        "UNSEEN": ("benign-unseen-test.jsonl", manifest["files"]["test"]["sha256"]),
        "P07B": ("p07b-reference.jsonl", manifest["files"]["p07b"]["sha256"]),
        "R3_FRESH": ("r3-fresh-reference.jsonl", manifest["files"]["r3"]["sha256"]),
    }
    comparisons, probes, matrices = {}, [], [x]
    for name, (filename, checksum) in sources.items():
        rows = read_benign(args.directory / filename, checksum)
        outcomes, vectors, lookup = panel_scores(session, rows)
        comparisons[name] = student_metrics(rows, outcomes, lookup, cut)
        probes.extend((row, outcome) for row, outcome in zip(rows, outcomes, strict=True))
        matrices.append(vectors)
    if not probes:
        raise ValueError("No benign probes for serving parity")

    frames = [dict(schema=ABI, mode=MODE, method=row["method"], target=row["target"]) for row, _ in probes]
    rust = rust_project(args.rust_project, frames)
    projection_mismatches = 0
    for (_, (status, vector)), actual in zip(probes, rust, strict=True):
        got = actual.get("vector")
        disposition = actual.get("reason") if actual["status"] == "ABSTAIN" else actual["status"]
        projection_mismatches += (disposition != status or
                                  (vector is None and got is not None) or
                                  (vector is not None and (got is None or not np.array_equal(vector, np.asarray(got, np.float32)))))
    matrix = np.concatenate(matrices)
    python_scores = predict(session, matrix)[0]
    checkpoint_scores = model.predict_proba(matrix)[:, 1]
    rust_scores, timings, rust_peak_mib = score_in_rust(path, args, matrix)
    parity = dict(projection_rows=len(probes), projection_mismatches=projection_mismatches,
                  score_rows=len(matrix),
                  python_onnx_vs_rust_onnx_score_mismatches=int(np.count_nonzero(python_scores != rust_scores)),
                  threshold_decision_mismatches=int(np.count_nonzero((python_scores > cut) != (np.asarray(rust_scores, dtype=np.float64) > cut))),
                  sklearn_vs_onnx_max_delta=float(np.max(np.abs(checkpoint_scores-python_scores))),
                  sklearn_vs_onnx_threshold_decision_mismatches=int(np.count_nonzero((checkpoint_scores > cut) != (python_scores > cut))),
                  isolated_rust_scorer_peak_rss_mib=rust_peak_mib,
                  latency_ms={f"p{int(p*100)}": float(np.quantile(timings,p)) for p in (.50,.95,.99)})
    return metrics, comparisons, parity


def study(args):
    directory = args.directory
    if directory.resolve().is_relative_to(ROOT) or directory.stat().st_mode & 0o777 != 0o700:
        raise ValueError("Use a private research directory")
    limits = cgroup_readback()
    quota, period = map(int, limits["cpu.max"].split())
    if quota > 2*period or int(limits["memory.max"]) > 4*2**30 or limits["memory.swap.max"] != "0":
        raise ValueError("Run with the registered cgroup limits")
    manifest = json.loads((directory / "benign-evidence.json").read_bytes())
    adapt = read_benign(directory / "benign-adapt.jsonl", manifest["files"]["adapt"]["sha256"])
    rules = dict(abi=ABI, width=DIM, seed=SEED, recipes=RECIPES, operator=">",
                 feature_sha256=digest(ABI_ROOT/"projector_v3.py"), study_sha256=digest(Path(__file__)),
                 feature_schema_sha256=digest(ABI_ROOT/"schema.json"),
                 rust_projector_sha256=digest(args.rust_project), rust_score_sha256=digest(args.rust_score),
                 onnxruntime_library_sha256=digest(args.ort),
                 benign_manifest_sha256=digest(directory/"benign-evidence.json"), waf_sha256=DATA_SHA,
                 release_targets=dict(recall=.85, accuracy=.85, fpr=FPR_MAX, unicode_abstain=0,
                                      candidate_ram_mib_lt=150, candidate_latency_ms_lt=25),
                 selection="CAL_OP only before frozen model; blind single VALIDATION and benign test evaluation",
                 packages={p:version(p) for p in ("scikit-learn","numpy","onnx","onnxruntime","pyarrow")})
    publish_json(directory/"v3-fit-protocol.json", rules, verify_existing=True)
    waf = waf_panels(args.waf)
    arms = {}
    for arm, recipe in RECIPES.items():
        binding = dict(arm=arm, protocol_sha256=digest(directory/"v3-fit-protocol.json"))
        learner, timing = arm_checkpoint(directory, arm, binding,
            lambda: fit_model(arm, recipe, waf["TRAIN"], [r for r in adapt if r["role"]=="TRAIN"]),
            lambda fitted, path: joblib.dump(fitted,path,compress=3), joblib.load)
        raw = onnx_estimator(learner)
        raw.graph.input[0].type.tensor_type.shape.dim[1].dim_value = DIM
        session = ort_session(raw)
        bx, by = waf["CAL_FIT"][:2]
        _, _, extra = benign_vectors([r for r in adapt if r["role"]=="CAL_FIT"])
        cx = np.concatenate([bx, extra])
        cy = np.r_[by, np.zeros(len(extra),np.int8)]
        calibration_path = directory/f"{arm}.platt.json"
        if calibration_path.exists():
            slope, intercept = json.loads(calibration_path.read_bytes())
        else:
            publish_json(directory/f"{arm}.platt-started.json", binding)
            slope, intercept = cohort.r36.calibrate(predict(session,cx)[0],cy)
            publish_json(calibration_path, [slope, intercept])
        calibrated = cohort.r36.calibrated_model(raw, slope, intercept)
        onnx.checker.check_model(calibrated)
        session = ort_session(calibrated)
        op = waf["CAL_OP"]
        oscore, probability = predict(session,op[0],True)
        benign = [row for row in adapt if row["role"]=="CAL_OP"]
        outcome, _, obs = panel_scores(session,benign)
        cut = calc_threshold(op, oscore, benign, obs)
        metrics = waf_metrics(op, oscore, probability, cut)
        student = student_metrics(benign,outcome,obs,cut)
        evidence = dict(timing=timing, threshold=cut, platt=[slope,intercept],
                        waf_cal_op=metrics, adapted_cal_op=student)
        publish_json(directory/f"{arm}.calibration.json",evidence,verify_existing=True)
        arms[arm] = learner, calibrated, evidence
    winner = max(arms, key=lambda arm: (arms[arm][2]["waf_cal_op"]["recall"], arms[arm][2]["waf_cal_op"]["accuracy"]))
    model, graph, record = arms[winner]
    output = directory/"v3-candidate.onnx"
    serialized = graph.SerializeToString(deterministic=True)
    if not output.exists():
        publish_file(output, lambda path: path.write_bytes(serialized))
    elif digest(output) != hashlib.sha256(serialized).hexdigest():
        raise ValueError("Existing ONNX candidate differs from locked selection")
    lock = dict(model=winner, threshold=record["threshold"], operator=">", abi=ABI, width=DIM,
                model_sha256=digest(output), protocol_sha256=digest(directory/"v3-fit-protocol.json"),
                platt=record["platt"])
    publish_json(directory/"v3-candidate-lock.json",lock,verify_existing=True)
    # Write the attempt marker before the only post-lock inference on the test panels.
    if (directory/"v3-result.json").exists():
        return
    publish_json(directory/"v3-post-lock-attempt.json", {"model_sha256":lock["model_sha256"]})
    validation, benign, parity = post_lock(model, output, lock["threshold"], waf["VALIDATION"], manifest, args)
    checks = dict(waf_recall=validation["recall"] >= .85, waf_accuracy=validation["accuracy"] >= .85,
                  waf_fpr=validation["fpr"] <= FPR_MAX, cal_op_fpr=record["waf_cal_op"]["fpr"] <= FPR_MAX,
                  benign_unseen_eligible=manifest["gate_passed"],
                  benign_unseen_fpr=all((b:=benign["UNSEEN"][scope])["scored"] > 0
                      and b["scored"] == b["requests"] and b["fpr"] <= FPR_MAX
                      for scope in ("SIGNED","DIRECT","UNICODE")),
                  projection_and_onnx_parity=all(parity[key] == 0 for key in (
                      "projection_mismatches","python_onnx_vs_rust_onnx_score_mismatches",
                      "threshold_decision_mismatches","sklearn_vs_onnx_threshold_decision_mismatches")),
                  latency=parity["latency_ms"]["p99"] < 25,
                  rss=parity["isolated_rust_scorer_peak_rss_mib"] < 150)
    result = dict(lock=lock, calibration_by_arm={arm: entry[2] for arm,entry in arms.items()},
                  training_runs=len(arms), platt_fits=len(arms), holdout_evaluation_runs=0,
                  post_lock_benign_staging_evaluation_runs=1,
                  validation=validation, benign=benign, parity=parity, checks=checks,
                  model_bytes=output.stat().st_size, resources=cgroup_readback(),
                  model_research_gate=all(checks.values()))
    publish_json(directory/"v3-result.json",result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("directory","waf","rust-project","rust-score","ort"):
        parser.add_argument("--"+name, type=Path, required=True)
    try:
        os.umask(0o077)
        args = parser.parse_args()
        with exclusive_run(args.directory):
            study(args)
    except (ValueError, subprocess.SubprocessError) as error:
        raise SystemExit(f"AI-FIX-V3 research halted: {type(error).__name__}")


if __name__ == "__main__":
    main()
