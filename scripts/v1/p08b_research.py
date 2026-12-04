"""Run the frozen P08B experiment using admitted URI100 development tensors only."""
import argparse
from dataclasses import dataclass
import importlib.metadata
import json
from pathlib import Path
import resource
import sys
import time

import joblib
import numpy as np
import onnx
from onnx import TensorProto, helper, numpy_helper
import onnxruntime as ort
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, balanced_accuracy_score
from sklearn.neural_network import MLPClassifier

from p07_evaluate import calibration, evaluate
from p07_seal_holdout import ROOT, sha

sys.path.insert(0, str(ROOT / "ai-training/contracts/quality-freeze-r37"))
from experiment import threshold
import cohort

PROTOCOL = ROOT / "release/v1/p08b-experiment-protocol.json"
PROTOCOL_PIN = "6d9931b4ecbac12a90fbcacaed2e000ec57677ee4f6aa90f730e5a94535ec1f4"
CONTROL = ROOT / "ai-training/contracts/quality-freeze-r37/release/finalist.onnx"
SCHEMA = ROOT / "ai-training/contracts/https-shadow-r35/schema.json"
ROLES = ("TRAIN", "VALIDATION", "CAL_FIT", "CAL_OP")
SEED = 70437
RECIPES = {
    "HGB_SCREEN": dict(max_iter=80, max_leaf_nodes=15, learning_rate=.08,
                       l2_regularization=2., early_stopping=False, random_state=SEED),
    "HGB_FULL": dict(max_iter=140, max_leaf_nodes=15, learning_rate=.08,
                     l2_regularization=2., early_stopping=False, random_state=SEED),
    "MLP_SCREEN": dict(hidden_layer_sizes=(48,), activation="relu", alpha=.001, batch_size=256,
                       learning_rate_init=.003, max_iter=36, early_stopping=False, tol=0.,
                       n_iter_no_change=36, random_state=SEED),
    "MLP_FULL": dict(hidden_layer_sizes=(48,), activation="relu", alpha=.001, batch_size=256,
                     learning_rate_init=.003, max_iter=72, early_stopping=False, tol=0.,
                     n_iter_no_change=72, random_state=SEED),
}


@dataclass(frozen=True)
class Panel:
    x: np.ndarray
    counts: np.ndarray
    group: np.ndarray

    @property
    def labels(self):
        if not np.all(self.counts.sum(axis=1) == 1):
            raise ValueError("A scored development panel requires one label per request")
        return self.counts[:, 1]


def read(path):
    return json.loads(path.read_text())


def write(path, value):
    with path.open("x") as file:
        json.dump(value, file, indent=2, sort_keys=True, allow_nan=False)
        file.write("\n")


def pinned(path, expected):
    if sha(path) != expected:
        raise ValueError(f"Changed pin: {path.name}")


def protocol():
    pinned(PROTOCOL, PROTOCOL_PIN)
    plan = read(PROTOCOL)
    pinned(SCHEMA, plan["ai_control"]["schema_sha256"])
    pinned(CONTROL, plan["ai_control"]["model_sha256"])
    return plan


def raw_audit(archive, output):
    """Read archive metadata and coordinate columns without reading raw request values."""
    import pyarrow.parquet as pq

    manifest = read(ROOT / "release/v1/p06-rca-evidence.json")
    history = manifest["historical_reproduction"]
    origin = history["original_waf_sources"]
    raw = archive / "autonomous_research_20261104/waf_v2/train.parquet"
    r19 = archive / "t09-r19-waf-vhrrfJw8/waf-r19.npz"
    lineage = archive / "t09-r26-acceleration-zfyPqyt3/data-v2/waf-r26.npz"
    cells = archive / "t09-r24-readiness-msurbJkS/publisher-r24-uri100.npz"
    for path, pin in ((raw, origin["waf_train_sha256"]), (r19, origin["r19_npz_sha256"]),
                      (lineage, history["cohort_checksums"]["waf_lineage_sha256"]),
                      (cells, history["cohort_checksums"]["waf_cells_sha256"])):
        pinned(path, pin)
    with np.load(r19, allow_pickle=False) as meta:
        coord = np.r_[meta["fit_row"], meta["tuning_row"]]
        labels = np.r_[meta["fit_label"], meta["tuning_label"]]
        parent = np.r_[meta["fit_index"], meta["tuning_index"]]
        family = meta["component"][parent]
        nfit = len(meta["fit_row"])
    with np.load(lineage, allow_pickle=False) as meta:
        for key, values in (("coordinates", coord), ("y",labels), ("parent",parent), ("component",family)):
            if not np.array_equal(meta[key], values):
                raise ValueError("R19 to R26 metadata map mismatch")
    with np.load(cells, allow_pickle=False) as meta:
        tune_group = meta["tune_groups"]
        if not np.array_equal(meta["tune_y"], labels[nfit:]):
            raise ValueError("Tuning metadata map mismatch")
    held = cohort.r36.buckets(family[:nfit], "r36-holdout", 10) == 0
    tune = cohort.r36.buckets(tune_group, "r36-select", 4)
    parts = {"TRAIN":np.flatnonzero(~held), "EXPOSED_HOLDOUT":np.flatnonzero(held),
             "VALIDATION":nfit + np.flatnonzero(tune < 2), "CAL_FIT":nfit + np.flatnonzero(tune == 2),
             "CAL_OP":nfit + np.flatnonzero(tune == 3)}
    observed = {role:np.bincount(labels[positions],minlength=2).tolist() for role,positions in parts.items()}
    full_roles = dict(zip(ROLES, ("FIT","SELECT","CAL_FIT","CAL_OP"),strict=True))
    full_roles["EXPOSED_HOLDOUT"] = "WAF_EXPOSED_HOLDOUT"
    if len(np.unique(coord)) != len(coord) or sum(map(len,parts.values())) != len(coord):
        raise ValueError("Coordinates are not one-to-one with frozen roles")
    if any(history["roles"][name]["originals_by_label_0_1"] != observed[role]
           for role,name in full_roles.items()):
        raise ValueError("Raw coordinate role count differs from frozen manifest")
    parquet = pq.ParquetFile(raw)
    ends = np.cumsum([parquet.metadata.row_group(i).num_rows for i in range(parquet.num_row_groups)])
    chunks = np.searchsorted(ends,coord,side="right")
    exposed = set(chunks[parts["EXPOSED_HOLDOUT"]])
    overlap = {role:int(np.isin(chunks[parts[role]], list(exposed)).sum()) for role in ROLES}
    write(output, {"role_counts_metadata_only":observed,"raw_parquet_row_groups":len(ends),
                   "raw_chunks_with_exposed_coordinates":len(exposed),"dev_coordinates_in_those_chunks":overlap,
                   "raw_reader_status":"FALLBACK_NO_CUSTODIAN_ISOLATED_RAW_EXPORT",
                   "archive_coordinate_linkage":"VERIFIED_R19_R26_R37_METADATA_ONLY",
                   "raw_values_read":0,"holdout_evaluation_runs":0})


def train_inputs(publisher, plan):
    pinned(publisher, plan["panels"]["waf_dev_sha256"])
    names = {f"{role}_{attr}" for role in ROLES for attr in ("features","label_counts","component")}
    expected = read(ROOT / "release/v1/p07-dataset-manifest.json")["artifacts"]["publisher_dev"]["roles"]
    with np.load(publisher,allow_pickle=False) as file:
        if set(file.files) != names:
            raise ValueError("Data must be the four development roles only")
        panels = {role:Panel(file[f"{role}_features"],file[f"{role}_label_counts"],file[f"{role}_component"])
                  for role in ROLES}
    seen_groups, seen_vectors = set(), set()
    checks = {}
    for role,p in panels.items():
        if p.x.shape != (len(p.group),100) or p.x.dtype != np.float32 or not np.isfinite(p.x).all():
            raise ValueError("Invalid float32 URI100 panel")
        if p.counts.shape != (len(p.group),2) or np.any(p.counts < 0) or not np.issubdtype(p.counts.dtype, np.integer):
            raise ValueError("Invalid class counts")
        positive_zero = p.x.copy()
        positive_zero[positive_zero == 0] = 0
        vectors = set(cohort.r36.signatures(positive_zero))
        groups = set(p.group.tolist())
        if seen_groups & groups or seen_vectors & vectors:
            raise ValueError("Cross-role lineage or vector leakage")
        result = dict(groups=len(groups), label_counts_benign_positive=p.counts.sum(axis=0).tolist())
        if result != expected[role]:
            raise ValueError("Role content disagrees with P07")
        checks[role] = {**result,"features":len(p.x),"distinct_vectors":len(vectors)}
        seen_groups.update(groups)
        seen_vectors.update(vectors)
    return panels,checks


def ort_session(path):
    settings = ort.SessionOptions()
    settings.intra_op_num_threads = settings.inter_op_num_threads = 1
    session = ort.InferenceSession(str(path), settings, providers=["CPUExecutionProvider"])
    spec = session.get_inputs()
    if len(spec) != 1 or spec[0].name != "input" or spec[0].type != "tensor(float)" or spec[0].shape[1:] != [100]:
        raise ValueError("Incorrect ONNX float32 input ABI")
    return session


def predict(session, p, calibrated=False):
    request = ["score","publisher_probability"] if calibrated else ["score"]
    outputs = session.run(request,{"input":p})
    if any(v.shape != (len(p),) or not np.isfinite(v).all() or np.any((v < 0) | (v > 1)) for v in outputs):
        raise ValueError("Incomplete scores")
    return tuple(v.astype(np.float64) for v in outputs)


def onnx_estimator(model):
    if isinstance(model,HistGradientBoostingClassifier):
        return cohort.r36.export(model)
    ops, weights = [], []
    previous = "input"
    for i, (weight,bias) in enumerate(zip(model.coefs_,model.intercepts_,strict=True)):
        w,b = f"w{i}",f"b{i}"
        weights += [numpy_helper.from_array(np.asarray(weight,dtype=np.float32),w),
                    numpy_helper.from_array(np.asarray(bias,dtype=np.float32),b)]
        gemm,out = f"gemm{i}",f"activation{i}"
        ops += [helper.make_node("Gemm",[previous,w,b],[gemm]),
                helper.make_node("Relu" if i == 0 else "Sigmoid",[gemm],[out])]
        previous = out
    weights.append(numpy_helper.from_array(np.asarray([1],dtype=np.int64),"axis"))
    ops.append(helper.make_node("Squeeze",[previous,"axis"],["score"]))
    graph=helper.make_graph(ops,"p08b-uri100",
                            [helper.make_tensor_value_info("input",TensorProto.FLOAT,[None,100])],
                            [helper.make_tensor_value_info("score",TensorProto.FLOAT,[None])],weights)
    result=helper.make_model(graph,ir_version=9,opset_imports=[helper.make_opsetid("",17)])
    onnx.checker.check_model(result)
    return result


def cgroup_readback():
    group = next(line.split(":",2)[2] for line in Path("/proc/self/cgroup").read_text().splitlines()
                 if line.startswith("0::"))
    controller = Path("/sys/fs/cgroup") / group.lstrip("/")
    return {name:(controller / name).read_text().strip() for name in
            ("cpu.max","memory.max","memory.high","memory.peak","memory.swap.max")}


def fit_one(arm, p):
    model = (HistGradientBoostingClassifier if arm.startswith("HGB") else MLPClassifier)(**RECIPES[arm])
    i, label = np.where(p.counts > 0)
    request_mass = p.counts.sum(axis=1)
    weight = p.counts[i,label] * np.minimum(8.,np.sqrt(request_mass[i])) / request_mass[i]
    weight *= weight.sum() / (2. * np.bincount(label,weights=weight)[label])
    clock,cpu=time.monotonic(),time.process_time()
    model.fit(p.x[i],label,sample_weight=weight)
    if model.classes_.tolist() != [0,1] or model.n_features_in_ != 100:
        raise ValueError("Estimator ABI or class order mismatch")
    return model, {"arm":arm,"training_cells":len(label),"training_originals":int(p.counts.sum()),
                   "wall_seconds":time.monotonic()-clock,"cpu_seconds":time.process_time()-cpu,
                   "iterations":int(model.n_iter_),"maxrss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}


def report(p, score, prob, operating):
    rows = [dict(label="POSITIVE" if y else "BENIGN",group=int(group),scope="IN_SCOPE", observed=True,
                 status="SCORED",predicted=bool(s > operating),probability=float(pr),target=True)
            for y,group,s,pr in zip(p.labels,p.group,score,prob,strict=True)]
    result = evaluate(rows,"G06")
    result["abstain_rate"] = 0.
    result["calibration_raw_score"] = calibration([{"probability":s,"label":r["label"]}
                                                   for s,r in zip(score,rows,strict=True)])
    return result


def fit_study(publisher, admission, directory):
    if directory.resolve().is_relative_to(ROOT):
        raise ValueError("Checkpoint and model outputs must stay outside Git")
    plan=protocol()
    manifest=read(admission)
    if manifest["raw_reader_status"] != "FALLBACK_NO_CUSTODIAN_ISOLATED_RAW_EXPORT" or manifest["raw_values_read"] != 0:
        raise ValueError("Expected completed CP1 fail-closed admission audit")
    panels,checks=train_inputs(publisher,plan)
    limits=cgroup_readback()
    quota,period = limits["cpu.max"].split()
    if quota == "max" or int(quota) / int(period) > 2. or limits["memory.max"] == "max" or int(limits["memory.max"]) > 4*2**30:
        raise ValueError("Offline run requires CPU and memory cgroup limits")
    directory.mkdir(mode=0o700,parents=True,exist_ok=True)
    train=panels["TRAIN"]
    registration = {"protocol_sha256":PROTOCOL_PIN,"admission_sha256":sha(admission),"source_sha256":sha(publisher),
                    "schema_sha256":sha(SCHEMA),"research_script_sha256":sha(Path(__file__)),
                    "pinned_runtime":{p:importlib.metadata.version(p) for p in
                                      ("numpy","scipy","scikit-learn","joblib","onnx","onnxruntime")},
                    "recipes":RECIPES,"panel_admission":checks,"cgroup":limits,
                    "weighting":"Symmetric class totals after per-vector sqrt original-mass cap 8",
                    "score_contract":"Raw positive-class probability > IEEE754 threshold. Monotone Platt is diagnostic.",
                    "seed":SEED,"ablation":"SKIPPED_IDENTICAL_URI100_FALLBACK",
                    "cluster_negative_cap":8}
    write(directory/"pre-fit-lock.json",registration)
    mixed = train.counts.min(axis=1)
    write(directory/"feature-check.json", {"abi":plan["ai_control"]["feature_abi"],"width":100,
                                          "mixed_label_vectors":int(np.count_nonzero(mixed)),
                                          "minority_conflict_floor":int(mixed.sum()),
                                          "fallback":True,"new_abi_comparison":"NOT_ADMITTED"})
    arms={}
    validation=panels["VALIDATION"]
    for family in ("HGB","MLP"):
        model,result=fit_one(family+"_SCREEN",train)
        score=model.predict_proba(validation.x)[:,1]
        result.update(average_precision=float(average_precision_score(validation.labels,score)),
                      balanced_accuracy_at_0_5=float(balanced_accuracy_score(validation.labels,score>.5)))
        write(directory/(family.lower()+"-screen.json"), result)
        arms[family]=result
    winner=max(arms,key=lambda family:(arms[family]["average_precision"],arms[family]["balanced_accuracy_at_0_5"],
                                       -arms[family]["cpu_seconds"]))
    model,full=fit_one(winner+"_FULL",train)
    write(directory/"full-fit.json",full)
    checkpoint=directory/"checkpoint.joblib"
    joblib.dump(model,checkpoint,compress=3)
    raw=directory/"raw.onnx"
    onnx.save(onnx_estimator(model),raw)
    estimator=ort_session(raw)
    fit=panels["CAL_FIT"]
    fit_scores,=predict(estimator,fit.x)
    slope,bias=cohort.r36.calibrate(fit_scores,fit.labels)
    candidate=directory/"candidate.onnx"
    fitted=cohort.r36.calibrated_model(onnx.load(raw),slope,bias)
    onnx.checker.check_model(fitted)
    onnx.save(fitted,candidate)
    session=ort_session(candidate)
    op=panels["CAL_OP"]
    op_scores,op_prob=predict(session,op.x,calibrated=True)
    negative=op.labels==0
    operating=threshold(op_scores[negative],op.group[negative])
    weights=np.minimum(1.,8./np.unique(op.group[negative],return_inverse=True,return_counts=True)[2])
    indexes=np.unique(op.group[negative],return_inverse=True)[1]
    capped=float(np.average(op_scores[negative]>operating,weights=weights[indexes]))
    lock={"family":winner,"checkpoint_sha256":sha(checkpoint),"onnx_sha256":sha(candidate),"schema_sha256":sha(SCHEMA),
          "threshold":operating,"operator":">","decision_output":"score","probability_output":"publisher_probability",
          "slope":slope,"bias":bias,"class_order":[0,1],"training_lock_sha256":sha(directory/"pre-fit-lock.json"),
          "cal_op_group_capped_fpr":capped,"admitted_roles":list(ROLES),"holdout_evaluation_runs":0}
    write(directory/"candidate-lock.json",lock)
    reference=ort_session(CONTROL)
    reports={}
    for name,p in [("VALIDATION",validation),("CAL_FIT",fit),("CAL_OP",op)]:
        score,prob=predict(session,p.x,calibrated=True)
        comp,prior=predict(reference,p.x,calibrated=True)
        reports[name]={"candidate":report(p,score,prob,operating),
                       "R37":report(p,comp,prior,plan["ai_control"]["threshold"])}
    write(directory/"development-evaluation.json",reports)


def cli():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    audit=sub.add_parser("audit-raw")
    for name in ("archive","output"):
        audit.add_argument(name,type=Path)
    train=sub.add_parser("fit")
    for name in ("publisher","admission","directory"):
        train.add_argument(name,type=Path)
    args=parser.parse_args()
    protocol()
    if args.command=="audit-raw":
        raw_audit(args.archive,args.output)
    else:
        fit_study(args.publisher,args.admission,args.directory)


if __name__ == "__main__":
    cli()
