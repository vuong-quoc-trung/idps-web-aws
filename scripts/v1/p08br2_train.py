"""Train the scoped, pre-registered R2 study. Outputs contain no per-row vectors."""

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from importlib.metadata import version
import json
from pathlib import Path
import resource
import time

import joblib
import numpy as np
import onnx
import onnxruntime as ort
import pyarrow.parquet as pq
from onnx import helper, numpy_helper
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from p07_evaluate import calibration, stats
from p08b_research import CONTROL, cgroup_readback, cohort, onnx_estimator, predict, report, threshold
from p08br21_audit import DATA_SHA, EXPECTED, ROLES, private_file
from p08br2_project import ROOT, origin_view, path_sha
from p10_research_checkpoint import arm_checkpoint, exclusive_run, publish_file, publish_json
from projector_v21 import ABI, DIM, project

SEED = 70437
RECIPES = {
    "HGB": dict(max_iter=100, max_leaf_nodes=15, learning_rate=.08, l2_regularization=2.,
                early_stopping=False, random_state=SEED),
    "MLP": dict(hidden_layer_sizes=(32,), activation="relu", alpha=.001, batch_size=512,
                learning_rate_init=.002, max_iter=28, early_stopping=False, tol=0.,
                n_iter_no_change=28, random_state=SEED),
}
FLOORS = {"recall": .85, "accuracy": .85, "fpr_max": .01, "scoring_coverage": .99}
METHOD_WEIGHT_CAP = 8


def project_batch(rows):
    result = []
    for method, uri in rows:
        state, vector = project(method, origin_view(uri))
        if state != "SCORED":
            raise ValueError("Locked development projection no longer covers the cohort")
        result.append(vector)
    return np.asarray(result, dtype=np.float32)


def panels(path):
    private_file(path, DATA_SHA)
    vectors = {role: np.empty((size, DIM), np.float32) for role, size in EXPECTED.items()}
    labels = {role: np.empty(size, np.int8) for role, size in EXPECTED.items()}
    groups = {role: np.empty(size, np.int64) for role, size in EXPECTED.items()}
    methods = np.empty(EXPECTED["TRAIN"], dtype=np.bool_)
    offset = Counter()
    cols = ["role", "method", "url", "label", "component_id"]
    with ProcessPoolExecutor(max_workers=2) as pool:
        for raw in pq.ParquetFile(path).iter_batches(columns=cols,batch_size=8192,use_threads=False):
            batch = raw.to_pydict()
            if set(batch["role"]) - set(ROLES):
                raise ValueError("Unauthorized split present")
            for role in dict.fromkeys(batch["role"]):
                take = [i for i,r in enumerate(batch["role"]) if r == role]
                items = [(batch["method"][i],batch["url"][i]) for i in take]
                count = len(take)
                lo, hi = offset[role], offset[role] + count
                combined = np.concatenate(list(pool.map(project_batch, (items[i:i+1024] for i in range(0,count,1024)))))
                vectors[role][lo:hi] = combined
                labels[role][lo:hi] = [batch["label"][i] for i in take]
                groups[role][lo:hi] = [batch["component_id"][i] for i in take]
                if role == "TRAIN":
                    methods[lo:hi] = [method=="GET" for method,_ in items]
                offset[role] = hi
    if offset != EXPECTED or any(set(y) != {0,1} for y in labels.values()):
        raise ValueError("Frozen development denominator or labels changed")
    return {role:(vectors[role],labels[role],groups[role]) for role in ROLES}, methods


def ort_session(model):
    config=ort.SessionOptions()
    config.intra_op_num_threads = config.inter_op_num_threads = 1
    config.log_severity_level=3
    return ort.InferenceSession(model.SerializeToString(), sess_options=config, providers=["CPUExecutionProvider"])


def export(model):
    if isinstance(model, HistGradientBoostingClassifier):
        graph = onnx_estimator(model)
    else:
        learner = model.named_steps["mlpclassifier"]
        if learner.classes_.tolist() != [0,1]:
            raise ValueError("Wrong positive-class order")
        graph = onnx_estimator(learner)
        scaler = model.named_steps["standardscaler"]
        for name, value in (("center",scaler.mean_),("scale",scaler.scale_)):
            graph.graph.initializer.append(numpy_helper.from_array(np.asarray(value,np.float32),name))
        graph.graph.node[0].input[0]="scaled"
        graph.graph.node.insert(0,helper.make_node("Div",["centered","scale"],["scaled"]))
        graph.graph.node.insert(0,helper.make_node("Sub",["input","center"],["centered"]))
    graph.graph.input[0].type.tensor_type.shape.dim[1].dim_value=DIM
    graph.graph.name="r2-uri-superset-v2-1"
    onnx.checker.check_model(graph)
    return graph


def weighted_fpr(scores, y, groups, cut):
    negatives = y == 0
    _, inverse, counts = np.unique(groups[negatives],return_inverse=True,return_counts=True)
    weight = np.minimum(1.,8./counts)[inverse]
    return float(np.average(scores[negatives] > cut, weights=weight))


def operating_threshold(raw, y, g):
    negatives = y == 0
    minimum = threshold(raw[negatives], g[negatives])
    # Select a deterministic gap midpoint, preserving every CAL_OP decision.
    higher = raw[raw > minimum]
    cut = (minimum + float(higher.min())) / 2 if len(higher) else minimum
    assert np.array_equal(raw > minimum,raw > cut)
    return cut


def diagnostic(y, scores, prob, cut):
    decision = scores>cut
    cm = dict(tp=int(sum(decision & (y==1))),fp=int(sum(decision & (y==0))),
              tn=int(sum(~decision & (y==0))),fn=int(sum(~decision & (y==1))))
    return dict(counts=cm, **stats(cm), coverage=1.,
                calibration=calibration([dict(probability=float(v),label="POSITIVE" if label else "BENIGN")
                                        for v,label in zip(prob,y,strict=True)]))


def try_arm(family, x, y, weights):
    if family=="HGB":
        model = HistGradientBoostingClassifier(**RECIPES[family])
        kwargs={"sample_weight":weights} if weights is not None else {}
    else:
        model = make_pipeline(StandardScaler(),MLPClassifier(**RECIPES[family]))
        kwargs={"mlpclassifier__sample_weight":weights} if weights is not None else {}
    wall, cpu = time.monotonic(), time.process_time()
    model.fit(x,y,**kwargs)
    if list(model.classes_) != [0,1] or model.n_features_in_ != DIM:
        raise ValueError("Candidate class or width mismatch")
    measured = dict(family=family, seconds=time.monotonic()-wall,cpu_seconds=time.process_time()-cpu,
                    maxrss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,train_requests=len(y))
    return model,measured


def fit(directory, raw, registration_digest):
    if directory.stat().st_mode & 0o777 != 0o700 or directory.resolve().is_relative_to(ROOT):
        raise ValueError("Restricted model output directory required")
    with exclusive_run(directory):
        fit_locked(directory, raw, registration_digest)


def fit_locked(directory, raw, registration_digest):
    reg = ROOT/"release/v1/p08b-r2-experiment-protocol.json"
    if path_sha(reg)!=registration_digest:
        raise ValueError("Protocol is not the requested locked digest")
    locked=json.loads(reg.read_text())
    if (
        locked["status"]!="LOCKED_CONJUNCTIVE_GATE_PASSED" or locked["fit_authorized"] is not True
        or locked["prefit_gate"]["passed"] is not True or not all(locked["prefit_gate"]["checks"].values())
        or locked["research_privacy_gate"]!="PASS_SCOPED_MIT_WAF_RESEARCH"
        or locked["implementation"]["sha256"]!=path_sha(Path(__file__))
        or any(path_sha(ROOT/value["path"])!=value["sha256"] for value in locked["feature_abi"].values()
               if isinstance(value,dict) and {"path","sha256"}<=value.keys())
        or any(path_sha(ROOT/locked[key]["path"])!=locked[key]["sha256"] for key in ("scope_privacy","p09a_pipeline"))
        or locked["proposed_budget"]["fit_count_max"]!=4
        or locked["registered_r2"]["model_recipes"]!=json.loads(json.dumps(RECIPES))
        or path_sha(CONTROL)!=locked["frozen_r37_sha256"]
    ):
        raise ValueError("Full Owner-approved pre-fit gate and component pins required")
    recovery = locked.get("operational_recovery")
    fits_used_before = recovery["consumed_fit_attempts"] if recovery else 0
    if fits_used_before not in (0, 1):
        raise ValueError("Study no longer has budget for the three registered arms")
    limit=cgroup_readback()
    quota,period=map(int,limit["cpu.max"].split())
    if quota>2*period or int(limit["memory.max"])>4*2**30 or limit["memory.swap.max"]!="0":
        raise ValueError("Research cgroup limits do not match the registration")
    publish_json(directory/"fit-lock.json",dict(protocol_sha256=registration_digest, abi=ABI, seed=SEED,
        limits=limit, dependencies={p:version(p) for p in ("numpy","scikit-learn","scipy","onnx","onnxruntime","joblib")},
        authorized_rows=EXPECTED, consumed_fit_attempts_before_run=fits_used_before, holdout_evaluation_runs=0), verify_existing=True)
    data,is_get=panels(raw)
    reference=ort_session(onnx.load(CONTROL))
    controls={}
    for role in ("VALIDATION","CAL_OP"):
        x,y,g=data[role]
        rs,rp=predict(reference,x[:,:100],True)
        controls[role]=diagnostic(y,rs,rp,locked["frozen_r37_threshold"])
    x,y,_=data["TRAIN"]
    bx,by,_=data["CAL_FIT"]
    ox,oy,og=data["CAL_OP"]
    v = {}
    best = None
    for arm in ("HGB","MLP","DEBIASED"):
        family = arm if arm!="DEBIASED" else max(v,key=lambda key:tuple(v[key]["rank"]))
        mix = None
        if arm=="DEBIASED":
            mix=np.ones(len(y))
            for cls in (0,1):
                present=y==cls
                for get in (False,True):
                    mask=present & (is_get==get)
                    if mask.any():
                        mix[mask]=min(METHOD_WEIGHT_CAP,present.sum()/(2*mask.sum()))
                mix[present] *= present.sum()/mix[present].sum()
        binding = dict(arm=arm, family=family, train_rows=len(y), seed=SEED,
                       protocol_sha256=registration_digest)
        model, elapsed = arm_checkpoint(
            directory, arm, binding, lambda: try_arm(family, x, y, mix),
            lambda fitted, path: joblib.dump(fitted, path, compress=3),
            joblib.load,
        )
        estimator=export(model)
        session=ort_session(estimator)
        slope,bias=cohort.r36.calibrate(predict(session,bx)[0],by)
        calibrated=cohort.r36.calibrated_model(estimator,slope,bias)
        session=ort_session(calibrated)
        oscore, _=predict(session,ox,True)
        cut=operating_threshold(oscore,oy,og)
        metrics={}
        checks={}
        for role in ("VALIDATION","CAL_OP"):
            z,label,group=data[role]
            scores,prob=predict(session,z,True)
            metrics[role]=diagnostic(label,scores,prob,cut)
            checks[role]={
                "recall": metrics[role]["recall"]>=FLOORS["recall"],
                "accuracy": metrics[role]["accuracy"]>=FLOORS["accuracy"],
                "fpr": metrics[role]["fpr"]<=FLOORS["fpr_max"],
                "balanced_accuracy": metrics[role]["balanced_accuracy"]>=controls[role]["balanced_accuracy"],
                "coverage": metrics[role]["coverage"]>=FLOORS["scoring_coverage"],
                "brier": metrics[role]["calibration"]["brier"]<=controls[role]["calibration"]["brier"]+.01,
                "ece": metrics[role]["calibration"]["ece_10_bins"]<=controls[role]["calibration"]["ece_10_bins"]+.02,
            }
        capped = weighted_fpr(oscore,oy,og,cut)
        checks["CAL_OP"]["component_weighted_fpr"] = capped<=.01
        gates=[test for role in checks.values() for test in role.values()]
        rank=[int(all(gates)), sum(map(bool,gates)), min(m["balanced_accuracy"] for m in metrics.values()),
              min(m["recall"] for m in metrics.values()),-metrics["VALIDATION"]["calibration"]["brier"],
              -elapsed["cpu_seconds"]]
        result={**elapsed,"arm":arm,"point_metrics":metrics,"paired_r37":controls,"checks":{role:{k:bool(v) for k,v in result.items()} for role,result in checks.items()},
                "eligible":bool(all(gates)),"rank":rank,"cal_op_component_capped_fpr":capped,
                "threshold":cut,"operator":">","slope":slope,"bias":bias}
        publish_json(directory/f"{arm}.result.json", result, verify_existing=True)
        v[arm]=result
        if best is None or rank>best[0]:
            best=(rank,result,model,calibrated)
    _, selected, model, graph=best
    path=directory/"checkpoint.joblib"
    onnx_path=directory/"candidate.onnx"
    candidate_bytes = graph.SerializeToString(deterministic=True)
    if path.exists():
        # The selected arm is the source of the attested checkpoint, so a
        # resume checks bytes before trusting a pre-existing export.
        selected_path = directory/f"{selected['arm']}.joblib"
        if path_sha(path) != path_sha(selected_path):
            raise ValueError("Existing candidate checkpoint differs from the selected arm")
    else:
        publish_file(path, lambda tmp: tmp.write_bytes((directory/f"{selected['arm']}.joblib").read_bytes()))
    if onnx_path.exists():
        if onnx_path.read_bytes() != candidate_bytes:
            raise ValueError("Existing ONNX export differs from the selected arm")
    else:
        publish_file(onnx_path, lambda tmp: tmp.write_bytes(candidate_bytes))
    lock=dict(arm=selected["arm"],family=selected["family"],model_fits=3+fits_used_before,
              completed_reportable_arms=3,
              fourth_fit="SKIPPED_DUPLICATE_ALL_ARMS_ALREADY_USED_FULL_TRAIN" if not fits_used_before
              else "BUDGET_USED_BY_REPORTING_RECOVERY_NO_REDUNDANT_FULL_REFIT",
              eligible_on_development=selected["eligible"],operator=">",threshold=selected["threshold"],
              slope=selected["slope"],bias=selected["bias"],class_order=[0,1],
              checkpoint_sha256=path_sha(path),onnx_sha256=path_sha(onnx_path),
              protocol_sha256=registration_digest,schema_sha256=locked["feature_abi"]["schema"]["sha256"],
              holdout_evaluation_runs=0)
    publish_json(directory/"candidate-lock.json", lock, verify_existing=True)
    # Start paired evaluation only after the immutable candidate lock exists.
    tested=ort_session(graph)
    development={}
    for role in ("VALIDATION","CAL_FIT","CAL_OP"):
        features, labels, groups=data[role]
        pred,p=predict(tested,features,True)
        rs,rp=predict(reference,features[:,:100],True)
        adapter=type("Panel",(),dict(labels=labels,group=groups))
        native=model.predict_proba(features)[:,1].astype(np.float64)
        development[role]=dict(R2=report(adapter,pred,p,lock["threshold"]),
                               R37=report(adapter,rs,rp,locked["frozen_r37_threshold"]),
                               max_checkpoint_onnx_score_difference=float(np.max(np.abs(native-pred))),
                               checkpoint_onnx_decision_mismatches=int(np.count_nonzero((native>lock["threshold"])!=(pred>lock["threshold"]))))
    publish_json(directory/"development-evaluation.json", development, verify_existing=True)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory",type=Path)
    cli.add_argument("raw",type=Path)
    cli.add_argument("registration_digest")
    try:
        fit(**vars(cli.parse_args()))
    except Exception as error:
        cli.exit(2,f"R2 research run stopped ({type(error).__name__}). Per-row material withheld.\n")


if __name__=="__main__":
    main()
