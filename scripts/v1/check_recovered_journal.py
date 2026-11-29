"""Recover a stopped synthetic candidate writer into a new directory and compare its outbox."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"security-web/deploy/aws-r48"))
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
    start=time.monotonic()
    recovered=Path(workspace)/"restore"
    shutil.copytree(original,recovered)
    for p in original.iterdir():
        assert hashlib.sha256(p.read_bytes()).digest()==hashlib.sha256((recovered/p.name).read_bytes()).digest()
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
        print(json.dumps(dict(seconds=round(time.monotonic()-start,4),pending_recovered=len(expected),
                              matched=1,unresolved_inode_references=lost)))
    finally:
        fs.pipeline.close()
