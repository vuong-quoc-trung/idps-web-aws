"""Post-lock comparisons for an unpublished URI100 research candidate."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import resource
import subprocess
import sys
import time

import joblib
import numpy as np

from p07_evaluate import exact, matrix
from p07_seal_holdout import ROOT, digest, sha
from p07b_build_benign_corpus import build_cases, material, vector_pins
from p08b_research import (CONTROL, PROTOCOL_PIN, SCHEMA, Panel, cgroup_readback,
                           ort_session, pinned, predict, protocol, read, report,
                           train_inputs, write)

ABI = "idps-uri100-raw-ascii-r26-v1"
EXPECTED = {"SIGNED":168,"DIRECT":754,"EDGE_NON_API":12}


def locked(directory):
    if directory.resolve().is_relative_to(ROOT):
        raise ValueError("Study files must remain outside Git")
    expected=read(directory/"candidate-lock.json")
    registration=directory/"pre-fit-lock.json"
    pinned(registration,expected["training_lock_sha256"])
    if read(registration)["protocol_sha256"] != PROTOCOL_PIN:
        raise ValueError("Unrecognized registered run")
    if expected["admitted_roles"] != ["TRAIN","VALIDATION","CAL_FIT","CAL_OP"] or expected["holdout_evaluation_runs"]:
        raise ValueError("Invalid admission")
    for file,key in (("checkpoint.joblib","checkpoint_sha256"),("candidate.onnx","onnx_sha256")):
        pinned(directory/file,expected[key])
    pinned(SCHEMA,expected["schema_sha256"])
    if expected["operator"] != ">" or expected["decision_output"] != "score":
        raise ValueError("Unknown operating decision contract")
    return expected


def benign_cases():
    evidence=read(ROOT/"release/v1/p07b-feature-data-evidence.json")
    archive=ROOT/"release/v1/fixtures/p07b/benign-catalog.jsonl.gz"
    pinned(archive,evidence["measurements"]["dataset"]["files"][archive.name])
    excluded=set(evidence["measurements"]["leakage"]["preexisting_exposure_embargo_workflows"])
    if len(excluded) != 11:
        raise ValueError("Wrong P07B workflow embargo")
    records=set()
    with gzip.open(archive,"rt") as file:
        for line in file:
            item=json.loads(line)
            records.add((item["sample_id"],item["workflow"],item["observation_scope"]))
    keep=[]
    for case in build_cases():
        exact_key=material(case)[0]
        key=digest("G06"+digest("p07b-call:"+exact_key))
        if (key,case.group,case.scope) not in records:
            raise ValueError("Rebuilt case differs from pinned P07B catalog")
        if case.group not in excluded:
            keep.append(case)
    if Counter(c.scope for c in keep) != EXPECTED or len({c.group for c in keep}) != 50:
        raise ValueError("Wrong P07B matched benign cohort")
    return keep


def native(model, command, library, frames):
    checked=read(ROOT/"release/v1/p06-rca-evidence.json")["parity"]["pin"]
    pinned(command,checked["local_extractor"])
    pinned(library,checked["native_ort_library"])
    args=[command,"--https-shadow",model,sha(model),library]
    payload="".join(json.dumps(row)+"\n" for row in frames)
    run=subprocess.run(args,input=payload,capture_output=True,text=True,check=True,timeout=45)
    rows=[json.loads(line) for line in run.stdout.splitlines()]
    if len(rows) != len(frames):
        raise ValueError("Native scoring did not account for every frame")
    return rows


def physical_panels(transfer, panels, models):
    exposed_dev=set().union(*(vector_pins(p.x) for p in panels.values()))
    history=read(ROOT/"release/v1/p06-rca-evidence.json")["historical_reproduction"]
    values={}
    all_foreign=set()
    for source,pin in history["cohort_checksums"]["transfer_sha256"].items():
        path=transfer/(source+".npz")
        pinned(path,pin)
        with np.load(path,allow_pickle=False) as archive:
            x,y,g,n=(archive[k] for k in ("x","y","group","nfit"))
        if x.dtype != np.float32 or x.shape != (len(y),100) or not np.isfinite(x).all():
            raise ValueError("Transfer ABI mismatch")
        if set(g[:n]) & set(g[n:]):
            raise ValueError("Transfer source groups span protected analysis roles")
        normalized=x.copy()
        normalized[normalized==0]=0
        fingerprints=[hashlib.sha256(row.astype("<f4",copy=False).tobytes()).hexdigest() for row in normalized]
        all_foreign |= set(fingerprints)
        touched={group for group, pin in zip(g,fingerprints,strict=True) if pin in exposed_dev}
        eligible=~np.isin(g,list(touched))
        for role,mask in (("FIT",np.arange(len(y))<n),("TUNING",np.arange(len(y))>=n)):
            key=source+"_"+role
            i=eligible & mask
            if int(i.sum()) != history["cross_source"][key]["n"] or not np.isin(y[i],(0,1)).all():
                raise ValueError("Historical foreign scope differs from archived post-lock evidence")
            sample=Panel(x[i],np.eye(2,dtype=np.int64)[y[i]],g[i])
            outcomes={}
            for label,(session,cut) in models.items():
                scores,prob=predict(session,sample.x,calibrated=True)
                outcomes[label]=report(sample,scores,prob,cut)
            values[key]={"data_role":"TRANSFER_DIAGNOSTIC","rows":int(i.sum()),
                         "development_embargoed":int((mask&~eligible).sum()),"models":outcomes}
    return values,exposed_dev | all_foreign


def summarize(cases, rows, threshold):
    measured=[(c,r) for c,r in zip(cases,rows,strict=True) if r["status"]=="SCORED"]
    judged=[dict(label="BENIGN",group=c.group,predicted=float(r["score"])>threshold)
            for c,r in measured]
    quality=matrix(judged,False,2000,70437)
    n=len(cases)
    flags=quality["counts"]["fp"]
    grouping={row["group"] for row in judged}
    flagged={row["group"] for row in judged if row["predicted"]}
    return {"requests":n,"scored":len(judged),"scoring_coverage":len(judged)/n,
            "inference_availability":len(judged)/n,
            "abstain":dict(Counter(r["reason"] for r in rows if r["status"]=="ABSTAIN")),
            "abstain_rate":sum(r["status"]=="ABSTAIN" for r in rows)/n,
            "fp":flags,"fpr_among_scored":flags/len(judged) if judged else None,
            "groups_scored":len(grouping),"fpr_exact_ci95":quality["intervals_95"]["exact_binomial"]["fpr"],
            "fpr_cluster_ci95":quality["intervals_95"]["cluster_bootstrap"]["fpr"],
            "groups_with_at_least_one_fp_exact_ci95":exact(len(flagged),len(grouping))}


def python_projector():
    import ast
    contracts=ROOT/"ai-training/contracts"
    sys.path[:0]=[str(ROOT/"ai-training/src"),str(contracts/"development-bulk-v1")]
    from idps_ai.features.request_time import from_request
    from r23_features import describe_lane, sketch
    source=contracts/"quality-acceleration-r26/r26_runtime.py"
    node=next(node for node in ast.parse(source.read_text()).body
              if isinstance(node,ast.FunctionDef) and node.name=="python_uri100")
    namespace=dict(np=np,from_request=from_request,describe_lane=describe_lane,sketch=sketch)
    exec(compile(ast.Module(body=[node],type_ignores=[]),str(source),"exec"),namespace)
    return namespace["python_uri100"]


def parity(cases, baseline, candidate, session, checkpoint, threshold, dev):
    project=python_projector()
    x,results=[],[]
    for case,r,c in zip(cases,baseline,candidate,strict=True):
        if r["status"] != c["status"] or r.get("reason") != c.get("reason"):
            raise ValueError("Native disposition changed under the same feature ABI")
        if r["status"]=="SCORED":
            python=project(case.target,case.method)
            rust=np.asarray(c["features"],dtype=np.float32)
            if python.shape != (100,) or not np.array_equal(rust,np.asarray(r["features"],dtype=np.float32)):
                raise ValueError("Native feature extraction differs between model slots")
            x.append(python)
            results.append((c,rust))
    vectors=np.asarray(x,dtype=np.float32)
    rust=np.array([v for _,v in results])
    vector_diff=float(np.max(np.abs(vectors-rust)))
    native_scores=np.array([r["score"] for r,_ in results])
    onnx_scores,=predict(session,rust)
    checkpoint_scores=checkpoint.predict_proba(rust)[:,1].astype(np.float64)
    joint=np.concatenate([p.x for p in dev.values()])
    joint_python=checkpoint.predict_proba(joint)[:,1].astype(np.float64)
    joint_onnx,=predict(session,joint)
    boundary=np.float32(threshold)
    adjacent=(np.nextafter(boundary,np.float32(-np.inf)),boundary,
              np.nextafter(boundary,np.float32(np.inf)))
    return {"benign_projector_scored":len(x),"projector_exact_vectors":int(np.all(vectors==rust,axis=1).sum()),
            "projector_max_abs_diff":vector_diff,
            "benign_checkpoint_vs_onnx_max_abs":float(np.max(np.abs(checkpoint_scores-onnx_scores))),
            "benign_rust_vs_onnx_max_abs":float(np.max(np.abs(native_scores-onnx_scores))),
            "benign_threshold_decision_disagreements":int(np.count_nonzero((native_scores>threshold)!=(onnx_scores>threshold))),
            "numeric_development_vectors":len(joint),
            "development_checkpoint_vs_onnx_max_abs":float(np.max(np.abs(joint_python-joint_onnx))),
            "development_threshold_decision_disagreements":int(np.count_nonzero((joint_python>threshold)!=(joint_onnx>threshold))),
            "threshold_boundary_contract":[float(value)>threshold for value in adjacent]}


def diagnose(directory, publisher, transfer, scorer, ort_lib, output):
    lock=locked(directory)
    plan=protocol()
    panels,_=train_inputs(publisher,plan)
    path=directory/"candidate.onnx"
    session=ort_session(path)
    comp=ort_session(CONTROL)
    op,reference=lock["threshold"],plan["ai_control"]["threshold"]
    models={"R37":(comp,reference),"candidate":(session,op)}
    transfer_metrics,exposure=physical_panels(transfer,panels,models)
    cases=benign_cases()
    frames=[dict(schema=ABI,mode="HTTPS_EDGE_SHADOW",method=c.method,target=c.target) for c in cases]
    malformed=[None,dict(frames[0],target=None),dict(frames[0],schema="unknown"),
               dict(frames[0],mode="unknown"),dict(frames[0],method=None)]
    r37=native(CONTROL,scorer,ort_lib,frames+malformed)
    candidate=native(path,scorer,ort_lib,frames+malformed)
    invalid=candidate[len(cases):]
    if invalid!=r37[len(cases):] or any(row["status"]!="ABSTAIN" or "score" in row for row in invalid):
        raise ValueError("Invalid frame failed closed differently")
    r37=r37[:len(cases)]
    candidate=candidate[:len(cases)]
    x=np.array([r["features"] for r in candidate if r["status"]=="SCORED"],dtype=np.float32)
    intersections=vector_pins(x)&exposure
    if intersections:
        raise ValueError("P07B clean cohort has a compatible vector overlap")
    result={}
    for leg in EXPECTED:
        i=[n for n,c in enumerate(cases) if c.scope==leg]
        leg_cases=[cases[n] for n in i]
        result[leg]={"production_eligible":len(i) if leg=="SIGNED" else 0,
                     "R37":summarize(leg_cases,[r37[n] for n in i],reference),
                     "candidate":summarize(leg_cases,[candidate[n] for n in i],op)}
    check=parity(cases,r37,candidate,session,joblib.load(directory/"checkpoint.joblib"),op,panels)
    check["invalid_frame_abstain_count"]=len(invalid)
    check["invalid_frame_dispositions"]=dict(Counter(r["reason"] for r in invalid))
    write(output,{"candidate_lock_sha256":sha(directory/"candidate-lock.json"),
                  "transfer":transfer_metrics,"benign":{"groups":50,"embargo_groups":11,
                  "scope":result,"scored_uri100_vector_intersections":len(intersections)},
                  "parity":check,"holdout_evaluation_runs":0})


def benchmark(directory, scorer, ort_lib, output):
    lock=locked(directory)
    protocol()
    limits=cgroup_readback()
    quota,period=limits["cpu.max"].split()
    if quota=="max" or int(quota)/int(period)>.25:
        raise ValueError("Benchmark must run under the 250 ms/s quota")
    if int(limits["memory.high"])!=608*2**20 or int(limits["memory.max"])!=768*2**20:
        raise ValueError("Benchmark must run within the EC2-equivalent memory limits")
    signed=[case for case in benign_cases() if case.scope=="SIGNED"]
    frames=[dict(schema=ABI,mode="HTTPS_EDGE_SHADOW",method=c.method,target=c.target) for c in signed]
    reference=native(CONTROL,scorer,ort_lib,frames)
    if not all(r["status"]=="SCORED" for r in reference):
        raise ValueError("Signed benchmark corpus must have complete feature extraction")
    paths={"R37":CONTROL,"candidate":directory/"candidate.onnx"}
    snapshots={name:ort_session(path) for name,path in paths.items()}
    payload=[{"input":np.array([r["features"]],dtype=np.float32)} for r in reference]
    for session in snapshots.values():
        for point in payload:
            session.run(["score"],point)
    sample={name:[] for name in snapshots}
    cpu={name:0. for name in paths}
    for run in range(12):
        order=list(paths) if run%2==0 else list(reversed(paths))
        for name in order:
            session=snapshots[name]
            begin=time.process_time()
            for point in payload:
                start=time.perf_counter_ns()
                session.run(["score"],point)
                sample[name].append((time.perf_counter_ns()-start)/1e6)
            cpu[name]+=time.process_time()-begin
    cases={name:{"n":len(values),"model_size_bytes":paths[name].stat().st_size,
                 "cpu_seconds":cpu[name],"latency_ms":dict(zip(("p50","p95","p99"),
                  np.percentile(values,[50,95,99]).tolist(),strict=True))}
           for name,values in sample.items()}
    write(output,{"candidate_lock_sha256":sha(directory/"candidate-lock.json"),"cases":cases,
                  "cgroup":cgroup_readback(),"process_maxrss_kib_both_sessions":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                  "p95_ratio":cases["candidate"]["latency_ms"]["p95"]/cases["R37"]["latency_ms"]["p95"],
                  "timing":"CPU-only Python ORT single-row warm calls in alternating blocks. Excludes extraction, IPC and network.",
                  "calibration_output_in_timing":False})


def cli():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    for name in ("diagnose","benchmark"):
        cmd=sub.add_parser(name)
        for arg in ("directory","scorer","ort_lib","output"):
            cmd.add_argument(arg,type=Path)
        if name=="diagnose":
            cmd.add_argument("--publisher",required=True,type=Path)
            cmd.add_argument("--transfer",required=True,type=Path)
    args=parser.parse_args()
    if args.command=="diagnose":
        diagnose(args.directory,args.publisher,args.transfer,args.scorer,args.ort_lib,args.output)
    else:
        benchmark(args.directory,args.scorer,args.ort_lib,args.output)


if __name__=="__main__":
    cli()
