"""Fit and score V4 on pinned WAF Development and frozen benign artifacts offline."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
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
import pyarrow.parquet as pq
from sklearn.ensemble import HistGradientBoostingClassifier

from ai_fix_v3_train import read_benign, student_metrics, waf_metrics
from p08b_research import cgroup_readback, cohort, onnx_estimator, predict
from p08br21_audit import DATA_SHA, EXPECTED, private_file
from p08br2_post_lock import rust_project
from p08br2_project import ROOT, origin_view
from p08br2_train import ort_session
from p10_research_checkpoint import arm_checkpoint, digest, exclusive_run, publish_file, publish_json

CONTRACT = ROOT / "ai-training/contracts/https-model-vnext-v4"
sys.path.insert(0, str(CONTRACT))
from projector_v4 import ABI, DIM, MODE, project

WEIGHTS = (2, 8, 24)
RECIPE = dict(max_iter=160, max_leaf_nodes=31, learning_rate=.08, min_samples_leaf=35,
              l2_regularization=3., early_stopping=False, random_state=70437)
FPR_CAPS = (.008, .005)


def project_batch(rows):
    projected = [project(method, target) for method, target in rows]
    matrix = np.asarray([vector for _, vector in projected if vector is not None], dtype=np.float32).reshape(-1, DIM)
    return projected, matrix


def project_development(path):
    private_file(path, DATA_SHA)
    vectors = {r: np.empty((n, DIM), np.float32) for r, n in EXPECTED.items()}
    labels = {r: np.empty(n, np.int8) for r, n in EXPECTED.items()}
    components = {r: np.empty(n, np.int64) for r, n in EXPECTED.items()}
    states = {r: Counter() for r in EXPECTED}
    support = {r: Counter() for r in EXPECTED}
    rows, offset = Counter(), Counter()
    parquet = pq.ParquetFile(path)
    if set(parquet.schema_arrow.names) != {"row_coord_id", "role", "method", "url", "label", "component_id", "protocol"}:
        raise ValueError("Unexpected Development schema")
    with ProcessPoolExecutor(max_workers=2) as workers:
        for block in parquet.iter_batches(columns=["role", "method", "url", "label", "component_id"],
                                                  batch_size=4096, use_threads=False):
            incoming = {r: [] for r in EXPECTED}
            for role, method, url, label, group in zip(*block.to_pydict().values(), strict=True):
                if role not in incoming or label not in (0, 1):
                    raise ValueError("Unregistered Development role or label")
                incoming[role].append((method, origin_view(url), label, group))
                rows[role] += 1
                support[role][label] += 1
            for role, entries in incoming.items():
                chunks = [entries[i:i+512] for i in range(0, len(entries), 512)]
                blocks = (list(zip(*chunk, strict=True)) for chunk in chunks)
                for items, (projected, matrix) in zip(chunks, workers.map(project_batch, (
                    list(zip(fields[0], fields[1], strict=True)) for fields in blocks
                )), strict=True):
                    valid = [entry for entry, (state, vector) in zip(items, projected, strict=True)
                             if vector is not None]
                    beginning, end = offset[role], offset[role] + len(valid)
                    vectors[role][beginning:end] = matrix
                    labels[role][beginning:end] = [entry[2] for entry in valid]
                    components[role][beginning:end] = [entry[3] for entry in valid]
                    states[role].update(state for state, _ in projected)
                    offset[role] = end
    if rows != EXPECTED:
        raise ValueError("Development denominator changed")
    return {r: (vectors[r][:offset[r]], labels[r][:offset[r]], components[r][:offset[r]], states[r], support[r])
            for r in EXPECTED}


def benign_data(records):
    return project_batch([(row["method"], row["target"]) for row in records])


def score_benign(session, records, cut):
    outcomes, matrix = benign_data(records)
    valid = [idx for idx, (_, vector) in enumerate(outcomes) if vector is not None]
    scores = dict(zip(valid, predict(session, matrix)[0], strict=True))
    return student_metrics(records, outcomes, scores, cut), outcomes, matrix


def cutoff_optimum(waf_scores, adapt_scores):
    arrays = [np.sort(scores) for scores in (waf_scores, adapt_scores)]
    if not all(len(scores) for scores in arrays):
        raise ValueError("Both threshold populations need scored negatives")
    cut = max(float(scores[-1-int(len(scores)*cap)]) for scores, cap in zip(arrays, FPR_CAPS, strict=True))
    # The lowest feasible cut maximizes recall, so do not widen into a gap
    # found only in negatives. Strict > handles tied negative scores.
    assert all(np.mean(scores > cut) <= cap for scores, cap in zip(arrays, FPR_CAPS, strict=True))
    return cut


def fit(weight, waf, benign):
    x, y = waf[:2]
    _, extra = benign_data(benign)
    mix = np.r_[np.ones(len(y)), np.full(len(extra), weight)]
    begin = time.monotonic()
    candidate = HistGradientBoostingClassifier(**RECIPE)
    candidate.fit(np.concatenate([x, extra]), np.r_[y, np.zeros(len(extra), np.int8)], sample_weight=mix)
    if candidate.n_features_in_ != DIM or list(candidate.classes_) != [0, 1]:
        raise ValueError("Unexpected ABI or classes")
    return candidate, {"seconds": time.monotonic()-begin, "peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                       "development_rows":len(y), "adapt_rows":len(extra)}


def run(args):
    out = args.output
    if out.resolve().is_relative_to(ROOT) or out.stat().st_mode & 0o777 != 0o700:
        raise ValueError("Expected a mode-0700 research directory outside Git")
    limits = cgroup_readback()
    quota, period = map(int, limits["cpu.max"].split())
    if quota > period*2 or int(limits["memory.max"]) > 4*2**30 or limits["memory.swap.max"] != "0":
        raise ValueError("Research budget not in force")
    manifest = json.loads((args.benign/"benign-evidence.json").read_bytes())
    def panel(file):
        meta = manifest["files"][file]
        return read_benign(args.benign/meta["filename"], meta["sha256"])
    adapt = panel("adapt")
    roles = {role: [row for row in adapt if row["role"] == role] for role in ("TRAIN", "CAL_FIT", "CAL_OP")}
    if {r: len(v) for r, v in roles.items()} != {"TRAIN":1333,"CAL_FIT":235,"CAL_OP":308}:
        raise ValueError("Adapt denominator changed")
    protocol = dict(abi=ABI, dimension=DIM, waf_sha256=DATA_SHA, source=digest(Path(__file__)),
                    projector=digest(CONTRACT/"projector_v4.py"), schema=digest(CONTRACT/"schema.json"),
                    rust_project=digest(args.rust_project), rust_score=digest(args.rust_score),
                    ort=digest(args.ort), benign_manifest=digest(args.benign/"benign-evidence.json"),
                    weights=WEIGHTS, recipe=RECIPE, threshold_caps=FPR_CAPS,
                    selection="CAL_OP constrained recall; validation and references evaluated after lock",
                    packages={p:version(p) for p in ("scikit-learn","numpy","pyarrow","onnx","onnxruntime")})
    publish_json(out/"protocol.json",protocol,verify_existing=True)
    waf = project_development(args.waf)
    entries = []
    for weight in WEIGHTS:
        binding = dict(protocol=digest(out/"protocol.json"), weight=weight)
        model, timing = arm_checkpoint(out, f"hgb-{weight}", binding,
            lambda: fit(weight,waf["TRAIN"],roles["TRAIN"]),
            lambda fitted,p:joblib.dump(fitted,p,compress=3), joblib.load)
        raw = onnx_estimator(model)
        raw.graph.input[0].type.tensor_type.shape.dim[1].dim_value = DIM
        session = ort_session(raw)
        fit_x, fit_y = waf["CAL_FIT"][:2]
        _, extra = benign_data(roles["CAL_FIT"])
        platt = out/f"platt-{weight}.json"
        if platt.exists():
            slope,bias = json.loads(platt.read_bytes())
        else:
            publish_json(out/f"platt-{weight}.started.json", binding)
            slope,bias=cohort.r36.calibrate(predict(session,np.concatenate([fit_x,extra]))[0],
                                           np.r_[fit_y,np.zeros(len(extra),np.int8)])
            publish_json(platt,[slope,bias])
        graph = cohort.r36.calibrated_model(raw,slope,bias)
        session = ort_session(graph)
        op = waf["CAL_OP"]
        scores, probs = predict(session,op[0],True)
        _, adapted = benign_data(roles["CAL_OP"])
        bscore = predict(session,adapted)[0]
        cut = cutoff_optimum(scores[op[1]==0],bscore)
        info = dict(weight=weight,threshold=cut,platt=[slope,bias],timing=timing,
                    waf_cal_op=waf_metrics(op,scores,probs,cut),
                    benign_cal_op_fp=int((bscore>cut).sum()),benign_cal_op_total=len(bscore))
        publish_json(out/f"arm-{weight}.json",info,verify_existing=True)
        entries.append((model,graph,info))
    model,graph,winner = max(entries,key=lambda e:(e[2]["waf_cal_op"]["recall"],
                                                   e[2]["waf_cal_op"]["accuracy"],-e[2]["weight"]))
    selected = out/"candidate.onnx"
    if not selected.exists():
        publish_file(selected,lambda p:p.write_bytes(graph.SerializeToString(deterministic=True)))
    lock=dict(model_sha256=digest(selected), protocol_sha256=digest(out/"protocol.json"),
              estimator_sha256=digest(out/f"hgb-{winner['weight']}.joblib"),
              threshold=winner["threshold"], operator=">", weight=winner["weight"], platt=winner["platt"])
    publish_json(out/"candidate-lock.json",lock,verify_existing=True)
    if (out/"result.json").exists():
        return
    publish_json(out/"post-lock-attempt.json",lock)
    validation = waf["VALIDATION"]
    session = ort_session(graph)
    scores, probs = predict(session, validation[0], True)
    cut = lock["threshold"]
    diagnostic = waf_metrics(validation,scores,probs,cut)
    tests, matrices, frames, vectors = {}, [validation[0]], [], []
    for key in ("test", "p07b", "r3"):
        records=panel(key)
        tests[key], states, data=score_benign(session,records,cut)
        matrices.append(data)
        frames.extend(dict(schema=ABI,mode=MODE,method=row["method"],target=row["target"]) for row in records)
        vectors.extend(states)
    rust = rust_project(args.rust_project,frames)
    project_errors=0
    for (state,vector), val in zip(vectors,rust,strict=True):
        if vector is None:
            project_errors += val.get("reason") != state
        else:
            project_errors += val["status"]!="SCORED" or not np.array_equal(vector,np.asarray(val.get("vector"),np.float32))
    matrix=np.concatenate(matrices)
    with tempfile.TemporaryDirectory(dir=out) as temp:
        rss=Path(temp)/"rss"
        process=subprocess.run(["/usr/bin/time","-o",str(rss),"-f","%M",str(args.rust_score),str(selected),
                                lock["model_sha256"],str(args.ort),str(DIM)],
            input="".join(json.dumps(row.tolist(),allow_nan=False)+"\n" for row in matrix),
            check=True,capture_output=True,text=True,timeout=120)
        rss_mib=int(rss.read_text())/1024
    metrics=[json.loads(line) for line in process.stdout.splitlines()]
    rust_scores=np.asarray([m["score"] for m in metrics],np.float32).astype(np.float64)
    py_scores=predict(session,matrix)[0]
    sk=model.predict_proba(matrix)[:,1]
    latency=np.array([m["latency_ns"] for m in metrics[32:]])/1e6
    parity=dict(projected=len(vectors),projector_mismatches=int(project_errors),score_rows=len(matrix),
                onnx_mismatches=int(np.count_nonzero(py_scores!=rust_scores)),
                onnx_decision_mismatches=int(np.count_nonzero((py_scores>cut)!=(rust_scores>cut))),
                sklearn_decision_mismatches=int(np.count_nonzero((py_scores>cut)!=(sk>cut))),
                max_sklearn_delta=float(np.max(np.abs(py_scores-sk))),peak_rss_mib=rss_mib,
                p99_ms=float(np.quantile(latency,.99)))
    subgroups=[tests[key][scope] for key,scope in (("test","DIRECT"),("p07b","SIGNED"),("p07b","DIRECT"),("r3","UNICODE"))]
    checks = dict(waf_recall=diagnostic["recall"]>=.85,waf_accuracy=diagnostic["accuracy"]>=.85,
                  waf_fpr=diagnostic["fpr"]<=.01,
                  benign_fpr=all(r["scored"]==r["requests"] and r["scored"]>0 and r["fpr"]<=.01 for r in subgroups),
                  unicode_coverage=all(tests[k]["UNICODE"]["scored"]==tests[k]["UNICODE"]["requests"] for k in tests),
                  parity=all(parity[k]==0 for k in ("projector_mismatches","onnx_mismatches",
                                                     "onnx_decision_mismatches","sklearn_decision_mismatches")),
                  resource=rss_mib<150 and parity["p99_ms"]<25)
    publish_json(out/"result.json",dict(training_runs=len(entries),platt_fits=len(entries),post_lock_runs=1,
        holdout_runs=0,lock=lock,validation=diagnostic,benign=tests,parity=parity,checks=checks,
        all_gates=all(checks.values()),limits=cgroup_readback(),arms=[e[2] for e in entries]))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("output","waf","benign","rust-project","rust-score","ort"):
        parser.add_argument("--"+name,required=True,type=Path)
    args=parser.parse_args()
    os.umask(0o077)
    try:
        with exclusive_run(args.output):
            run(args)
    except (ValueError, subprocess.SubprocessError, OSError) as error:
        parser.exit(2,f"V4 study stopped ({type(error).__name__}); private values withheld.\n")


if __name__=="__main__":
    main()
