"""Evaluate a write-once R2 artifact on private paired post-lock inputs."""

import argparse
from contextlib import ExitStack, contextmanager
import json
from pathlib import Path
import resource
import subprocess
import time

import joblib
import numpy as np
import onnx
import pyarrow.parquet as pq

from p08b_diagnostics import ABI as R37_ABI, benign_cases, native, summarize
from p08b_research import CONTROL, cgroup_readback, predict, write
from p08br21_audit import DATA_SHA, PANEL_SHA, panel_cases, private_file
from p08br21_parity import fixture, frame
from p08br2_project import ROOT, origin_view, path_sha
from p08br2_train import ort_session
from projector_v21 import DIM, project


def verify_lock(directory):
    lock = json.loads((directory/"candidate-lock.json").read_text())
    if lock["holdout_evaluation_runs"] != 0 or lock["operator"] != ">" or lock["class_order"] != [0,1]:
        raise ValueError("Invalid candidate registration")
    paths = {
        directory/"candidate.onnx": lock["onnx_sha256"],
        directory/"checkpoint.joblib": lock["checkpoint_sha256"],
        ROOT/"release/v1/p08b-r2-experiment-protocol.json": lock["protocol_sha256"],
        ROOT/"ai-training/contracts/https-model-p08b-r2/schema.json": lock["schema_sha256"],
    }
    if not all(path_sha(path)==expected for path,expected in paths.items()):
        raise ValueError("Immutable R2 lock digest mismatch")
    if directory.stat().st_mode & 0o777 != 0o700 or any(path.stat().st_mode & 0o777 != 0o600 for path in list(paths)[:2]):
        raise ValueError("Candidate files outside their private permission boundary")
    return lock


def rust_project(projector, frames):
    wire = "".join(json.dumps(row)+"\n" for row in frames)
    proc = subprocess.run([projector], input=wire, capture_output=True, text=True, check=True, timeout=90)
    rows = [json.loads(row) for row in proc.stdout.splitlines()]
    if len(rows)!=len(frames):
        raise ValueError("Rust projection did not account for each frame")
    return rows


@contextmanager
def numeric(binary, ort, model, width):
    args=[binary, model, path_sha(model), ort, str(width)]
    proc=subprocess.Popen(args,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
    try:
        def score(vector):
            proc.stdin.write(json.dumps(vector.tolist(),allow_nan=False)+"\n")
            proc.stdin.flush()
            return json.loads(proc.stdout.readline())
        yield score
        proc.stdin.close()
        if proc.wait(timeout=5)!=0:
            raise ValueError("Rust ONNX runner did not exit cleanly")
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)
        for pipe in (proc.stdin,proc.stdout):
            if not pipe.closed:
                pipe.close()


def benign_frames():
    orig,extra=fixture()
    data=orig+extra
    data.extend(("GET","/catalog?field="+value) for value in
                ("%80","%FF","%C3","%E2%82","%C3%28","%F4%90%80%80","%E2%82%AC%FF",
                 "C%E1%BB%99ng","Co%CC%A3%CC%82ng","%E3%81%9F","%E2%80%8E","%EF%A3%BF","%EF%B7%90","%F4%8F%BF%BF"))
    invalid=[frame(None),frame("/catalog",method=None),frame("catalog"),frame("/catalog",schema="other"),
             frame("/catalog",mode="other"),frame("/catalog\n"),frame("/"+"a"*8192)]
    return [frame(t,m) for m,t in data],invalid


def development_frames(path):
    private_file(path,DATA_SHA)
    result={k:[] for k in ("VALIDATION","CAL_FIT","CAL_OP")}
    cols=["role","method","url"]
    for batch in pq.ParquetFile(path).iter_batches(columns=cols,batch_size=8192,use_threads=False):
        raw=batch.to_pydict()
        for role,method,target in zip(*(raw[k] for k in cols),strict=True):
            if role in result:
                result[role].append(frame(origin_view(target),method))
            elif role!="TRAIN":
                raise ValueError("Input contains an unregistered split")
    if [len(v) for v in result.values()] != [1325,3627,1090]:
        raise ValueError("Frozen scoring denominator changed")
    return result


def parity(directory, output, projector, binary, ort, raw):
    lock=verify_lock(directory)
    asset=directory/"candidate.onnx"
    session=ort_session(onnx.load(asset))
    checkpoint=joblib.load(directory/"checkpoint.joblib")
    fixtures, invalid=benign_frames()
    invalid_rust=rust_project(projector,invalid)
    assert len(invalid_rust)==7 and all(row["status"]=="ABSTAIN" for row in invalid_rust)
    groups=development_frames(raw)
    groups["BENIGN_FIXTURES"]=fixtures
    output_data={}
    with numeric(binary,ort,asset,DIM) as rust_infer:
        for name,items in groups.items():
            rust=rust_project(projector,items)
            py=np.asarray([project(row["method"],row["target"])[1] for row in items],np.float32)
            if any(row["status"]!="SCORED" for row in rust):
                raise ValueError("Unexpected projection abstention")
            rv=np.asarray([row["vector"] for row in rust],np.float32)
            rs=np.asarray([rust_infer(v)["score"] for v in rv],np.float32)
            ro=np.asarray([rust_infer(v)["score"] for v in py],np.float32)
            single=np.asarray([session.run(["score"],{"input":v.reshape(1,DIM)})[0][0] for v in py],np.float32)
            cp=checkpoint.predict_proba(py)[:,1].astype(np.float64)
            decision=lambda a: a.astype(np.float64)>lock["threshold"]
            output_data[name]=dict(
                inputs=len(items),vector_mismatches=int(np.count_nonzero(np.any(rv!=py,axis=1))),
                onnx_same_vector_max_difference=float(np.max(np.abs(ro-single))),
                onnx_same_vector_score_mismatches=int(np.count_nonzero(ro!=single)),
                full_path_max_score_difference=float(np.max(np.abs(rs-single))),
                full_path_decision_mismatches=int(np.count_nonzero(decision(rs)!=decision(single))),
                checkpoint_max_score_difference=float(np.max(np.abs(cp-single))),
                checkpoint_decision_mismatches=int(np.count_nonzero(decision(cp)!=decision(single))),
            )
    t=lock["threshold"]
    boundary=[float(x)>t for x in [np.nextafter(t,-np.inf),t,np.nextafter(t,np.inf)]]
    assert boundary == [False,False,True]
    write(output,dict(invalid_frames_abstained=len(invalid_rust),threshold_boundary=boundary,groups=output_data,
                      candidate_onnx_sha256=lock["onnx_sha256"],holdout_evaluation_runs=0))


def bench(directory, output, binary, ort):
    lock=verify_lock(directory)
    limit=cgroup_readback()
    a,b=map(int,limit["cpu.max"].split())
    assert a*4==b and int(limit["memory.max"])==768*2**20 and int(limit["memory.high"])==608*2**20
    assert limit["memory.swap.max"]=="0"
    path=directory/"candidate.onnx"
    targets=[f"/api/classes?page={n}&size=20" for n in range(24)]
    rows=[project("GET",target)[1] for target in targets]
    timing={"R37":[],"R2":[]}
    start=time.monotonic()
    with ExitStack() as stack:
        controls = {
            "R37":stack.enter_context(numeric(binary,ort,CONTROL,100)),
            "R2":stack.enter_context(numeric(binary,ort,path,DIM)),
        }
        for i in range(2050):
            row=rows[i%len(rows)]
            keys=("R37","R2") if i%2==0 else ("R2","R37")
            for key in keys:
                measured=controls[key](row if key=="R2" else row[:100])
                if i>=50:
                    timing[key].append(measured["latency_ns"])
    parts={}
    for key, values in timing.items():
        asc=np.quantile(values,[.5,.95,.99]).tolist()
        parts[key] = dict(n=len(values), p50_ns=asc[0], p95_ns=asc[1], p99_ns=asc[2],
                          onnx_bytes=(path if key=="R2" else CONTROL).stat().st_size)
    cpu=resource.getrusage(resource.RUSAGE_CHILDREN)
    write(output,dict(phase="LOCAL_ONNX_INFERENCE_ONLY", candidate_onnx_sha256=lock["onnx_sha256"], arms=parts,
                      ratios={metric:parts["R2"][metric]/parts["R37"][metric] for metric in ("p50_ns","p95_ns","p99_ns")},
                      wall_seconds=time.monotonic()-start,child_cpu_seconds=cpu.ru_utime+cpu.ru_stime,
                      child_peak_rss_kib=cpu.ru_maxrss,limits=limit))


def scoped_evaluation(directory, output, scorer, ort, panel):
    lock=verify_lock(directory)
    private_file(panel,PANEL_SHA)
    selected=panel_cases(panel)
    fresh=[case for case,_ in selected.values()]
    previous=benign_cases()
    session=ort_session(onnx.load(directory/"candidate.onnx"))
    cut37=json.loads((ROOT/"release/v1/p08b-r2-experiment-protocol.json").read_text())["frozen_r37_threshold"]

    def measure(cases):
        r37=native(CONTROL,scorer,ort,[dict(schema=R37_ABI,mode="HTTPS_EDGE_SHADOW",method=c.method,target=c.target) for c in cases])
        projections=[project(case.method,case.target) for case in cases]
        scored_indices=[i for i,(_,v) in enumerate(projections) if v is not None]
        q2=[{"status":"ABSTAIN","reason":reason} for reason,_ in projections]
        values=[projections[i][1] for i in scored_indices]
        scores,_=predict(session,np.asarray(values,np.float32),True)
        for i,s in zip(scored_indices,scores,strict=True):
            q2[i]={"status":"SCORED","score":s}
        groups={}
        for region in ("SIGNED","DIRECT","EDGE_NON_API","UNICODE"):
            from urllib.parse import unquote
            ids=[i for i,case in enumerate(cases) if case.scope==region or
                 (region=="UNICODE" and not unquote(case.target).isascii())]
            shared=[i for i in ids if r37[i]["status"]==q2[i]["status"]=="SCORED"]
            groups[region]=dict(
                requests=len(ids), shared_scored=len(shared),
                full={name:summarize([cases[i] for i in ids],[rows[i] for i in ids],t)
                      for name,rows,t in (("R37",r37,cut37),("R2",q2,lock["threshold"]))},
                shared={name:summarize([cases[i] for i in shared],[rows[i] for i in shared],t) if shared else None
                        for name,rows,t in (("R37",r37,cut37),("R2",q2,lock["threshold"]))},
            )
        return groups

    # Completion marker is reserved before candidate inference. The same panel
    # cannot be reopened silently on a retry with this output location.
    write(output.with_suffix(".opened.json"),dict(candidate_onnx_sha256=lock["onnx_sha256"],purpose="POST_LOCK_ONLY"))
    write(output,dict(fresh=measure(fresh),historically_exposed_p07b=measure(previous),holdout_evaluation_runs=0,
                      transfer_status="URI100_ONLY",candidate_onnx_sha256=lock["onnx_sha256"]))


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cmd=cli.add_subparsers(dest="command",required=True)
    choices={"parity":["directory","output","projector","binary","ort","raw"],
             "bench":["directory","output","binary","ort"],
             "controls":["directory","output","scorer","ort","panel"]}
    for name,fields in choices.items():
        parser=cmd.add_parser(name)
        for field in fields:
            parser.add_argument(field,type=Path)
    args=vars(cli.parse_args())
    command=args.pop("command")
    try:
        dict(parity=parity,bench=bench,controls=scoped_evaluation)[command](**args)
    except Exception as error:
        cli.exit(2,f"R2 post-lock check stopped ({type(error).__name__}). Per-row material withheld.\n")


if __name__=="__main__":
    main()
