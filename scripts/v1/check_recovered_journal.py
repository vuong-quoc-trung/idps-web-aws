"""Recover a stopped synthetic candidate writer into a new directory and compare its outbox."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"security-web/deploy/aws-r48"))
from portable_checkpoint import stopped, inventory, rebind
from test_pipeline import Files, fixture, KINDS

with tempfile.TemporaryDirectory() as workspace:
    original=Path(workspace)/"capture"
    original.mkdir()
    fs=Files(original)
    f=fixture(0)
    for kind in KINDS:
        fs.add(kind,getattr(f,kind))
    fs.pipeline.flush=lambda: None  # crash after durable commit, before first write
    fs.pipeline.tick(f.material,f.now)
    expected=[body for body, in fs.pipeline.db.execute("SELECT body FROM outbox ORDER BY seq")]
    assert expected and fs.output.stat().st_size==0
    fs.pipeline.close()
    paths=[*fs.inputs.values(),fs.output]
    with stopped(paths) as state:
        manifest=inventory(paths,state)
    start=time.monotonic()
    recovered=Path(workspace)/"restore"
    shutil.copytree(original,recovered)
    for p in original.iterdir():
        assert hashlib.sha256(p.read_bytes()).digest()==hashlib.sha256((recovered/p.name).read_bytes()).digest()
    restored=[recovered / p.name for p in paths]
    segment=restored[0]
    original_bytes=segment.read_bytes()
    segment.write_bytes(original_bytes+b"changed")
    try:
        rebind(restored,manifest)
    except ValueError:
        pass
    else:
        raise AssertionError("Accepted changed source generation")
    segment.write_bytes(original_bytes)
    rebind(restored,manifest)
    fs=Files(recovered)
    try:
        fs.pipeline.tick(f.material,f.now+1)
        fs.pipeline.tick(f.material,f.now+2)
        lines=fs.output.read_text().splitlines()
        for entry in expected:
            assert lines.count(entry)==1
        assert fs.pipeline.db.execute("SELECT count(*) FROM outbox").fetchone()[0]==0
        assert sum(json.loads(row).get("status")=="MATCHED" for row in lines)==1
        lost=sum(json.loads(row).get("counts",{}).get("source_lost",0) for row in lines)
        assert lost==0
        print(json.dumps(dict(seconds=round(time.monotonic()-start,4),pending_recovered=len(expected),
                              matched=1,unresolved_inode_references=lost)))
    finally:
        fs.pipeline.close()

# The request is unfinished at capture. A decision is legal only after the real
# fourth leg arrives, even though every restored inode is new.
with tempfile.TemporaryDirectory() as workspace:
    root=Path(workspace)/"capture"
    root.mkdir()
    fs=Files(root)
    f=fixture(1)
    paths=[*fs.inputs.values(),fs.output]
    for kind in ("edge","eve","lua"):
        fs.add(kind,getattr(f,kind))
    fs.pipeline.tick(f.material,f.now)
    fs.pipeline.close()
    with stopped(paths) as state:
        manifest=inventory(paths,state)
    recovered=Path(workspace)/"restored"
    shutil.copytree(root,recovered)
    rebind([recovered/p.name for p in paths],manifest)
    fs=Files(recovered)
    try:
        fs.pipeline.tick(f.material,f.now+1)
        assert not any(row.get("status")=="MATCHED" for row in fs.rows())
        fs.add("audit",f.audit)
        fs.pipeline.tick(f.material,f.now+2)
        assert [row["request_id"] for row in fs.rows() if row.get("status")=="MATCHED"]==[f.rid]
    finally:
        fs.pipeline.close()
