"""Benign local checkpoints, crash recovery and closed cohort fixtures."""
from collections import Counter
import json
from pathlib import Path
import sys
import tempfile
import unittest

import correlate
from correlation_store import KINDS, LIMIT, Pipeline
import test_correlate


def fixture(i):
    f = test_correlate.CorrelationTest()
    f.setUp()
    f.rid = f.edge["request_id"] = f.audit["request_id"] = f"{i+1:032x}"
    f.edge["observation_leg"] = "signed"
    f.audit["event_id"] = f"fixture-{i}"
    f.bind_target(f.route, f"{i+1:032x}")
    f.lua[1] = str(i)
    f.eve["tx_id"] = i  # all 171 share a network flow
    return f


class Files:
    def __init__(self, root):
        self.inputs = {k:root/k for k in KINDS}
        self.output = root/"correlation.jsonl"
        for p in [*self.inputs.values(),self.output]:
            p.touch()
        self.restart()

    def restart(self):
        if hasattr(self, "pipeline"):
            self.pipeline.close()
        self.pipeline = Pipeline(self.inputs.values(),self.output)

    def add(self, k, value, path=None):
        data = value if isinstance(value,bytes) else ("\t".join(value) if isinstance(value,list) else json.dumps(value)).encode()
        with (path or self.inputs[k]).open("ab") as f:
            f.write(data+b"\n")

    def rows(self):
        return [json.loads(s) for s in self.output.read_bytes().splitlines()]


def cohort(root):
    files = Files(root)
    f = fixture(0)
    for i in range(171):
        f = fixture(i)
        if i==169:
            f.edge["dispatch"]="1699999900.000"
        files.add("edge",f.edge)
        if i not in (165,169):
            if i==167:
                f.lua[2]=f.lua[2].split(".")[0]+"."+"0"*64
            files.add("lua", f.lua)
    files.add("edge",dict(f.edge,observation_leg="direct"))
    files.add("edge",b"invalid fixture")
    files.add("edge",b"x"*(LIMIT+9))
    files.pipeline.tick(f.material,f.now)
    files.restart()
    old = files.inputs["audit"].with_suffix(".1")
    files.inputs["audit"].rename(old)
    files.inputs["audit"].touch()
    for i in range(171):
        f=fixture(i)
        if i not in (165,169):
            if i==170:
                f.eve["host"]="ws-generation-"+"0"*32
            files.add("eve",f.eve)
            if i!=166:
                files.add("audit",f.audit,old if i%2 else None)
            if i==168:
                files.add("audit",dict(f.audit,status_code=503))
    files.add("edge",fixture(0).edge)
    for n in range(5):
        files.pipeline.tick(f.material,f.now+n*10_000_000)
    files.restart()
    files.pipeline.tick(f.material,f.now+correlate.MAX_AGE_NS+80_000_000)
    rows=files.rows()
    closed=[r for r in rows if r.get("stage") in {"MATCHED","MISSING","ERROR","AMBIGUOUS","LATE"}]
    assert len(closed)==len({r["request_id"] for r in closed})==171
    assert Counter(r["stage"] for r in closed)==dict(MATCHED=165,MISSING=3,ERROR=1,AMBIGUOUS=1,LATE=1)
    assert Counter(r["reason"] for r in closed if r["stage"]=="ERROR")=={"INVALID_PROOF":1}
    assert sum(r.get("stage")=="COMPLETE_INPUT" for r in rows)==166
    assert len({r["event_id"] for r in rows if "event_id" in r})==sum("event_id" in r for r in rows)
    proofs=[r for r in rows if r["schema_version"]=="three-source-1"]
    assert len(proofs)==166 and all(r["flow_id"]=="1" for r in proofs)
    for r in proofs:
        assert r["tx_id"]==int(r["request_id"],16)-1
    files.pipeline.close()
    return files.output


class PipelineTest(unittest.TestCase):
    def test_non_api_flag_is_outside_signed_correlation(self):
        with tempfile.TemporaryDirectory() as root:
            files = Files(Path(root))
            try:
                f = fixture(0)
                row = dict(f.edge, observation_leg="edge_non_api")
                self.assertEqual(files.pipeline.input("edge", json.dumps(row).encode(),
                                                      "local", f.now), "outside")
                self.assertEqual(files.rows(), [])
            finally:
                files.pipeline.close()

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)

    def test_closed_cohort_and_private_journals(self):
        output=cohort(self.root)
        for p in (output,*self.root.glob("*.sqlite3")):
            for private in (b"example.test",b"192.0.2.10",b"/api/auth/",b"invalid fixture",b'"key"'):
                self.assertNotIn(private,p.read_bytes())
        db=next(self.root.glob("*.sqlite3"))
        self.assertEqual(db.stat().st_mode & 0o777,0o600)

    def test_cold_start_truncate_partial_and_late_old_inode_append(self):
        fs=Files(self.root)
        self.addCleanup(lambda:fs.pipeline.close())
        f=fixture(0)
        line=json.dumps(dict(f.edge,observation_leg="direct")).encode()+b"\n"
        count=correlate.CHUNK//len(line)+13
        fs.inputs["edge"].write_bytes(line*count+b'{"request_')
        for n in range(3):
            fs.pipeline.tick(f.material,f.now+n)
        old=fs.inputs["edge"].with_suffix(".1")
        fs.inputs["edge"].rename(old)
        fs.inputs["edge"].touch()
        with old.open("ab") as stream:
            stream.write(b'id":"bad"}\n')
        fs.restart()
        fs.add("edge",f.edge)
        fs.pipeline.tick(f.material,f.now+4)
        fs.inputs["edge"].write_bytes(b"bad\n")
        fs.pipeline.tick(f.material,f.now+5)
        counts=Counter()
        for row in fs.rows():
            if row.get("source")=="edge":
                counts.update(row["counts"])
        self.assertEqual((counts["outside"],counts["invalid"],counts["accepted"],counts["truncated"]),(count,2,1,1))

    def test_replay_output_after_crash_and_rotation(self):
        fs=Files(self.root)
        self.addCleanup(lambda:fs.pipeline.close())
        f=fixture(0)
        for k in KINDS:
            fs.add(k,getattr(f,k))
        p=fs.pipeline
        p.flush=lambda: None  # stop after the durable input/outbox commit
        p.tick(f.material,f.now)
        expected=p.db.execute("SELECT body FROM outbox ORDER BY seq").fetchall()
        seq,body=p.db.execute("SELECT seq,body FROM outbox ORDER BY seq LIMIT 1").fetchone()
        st=fs.output.stat()
        with p.db:
            p.db.execute("UPDATE outbox SET dev=?,ino=?,pos=0 WHERE seq=?",(st.st_dev,st.st_ino,seq))
        fs.output.write_bytes(body.encode()[:13])
        rotated=fs.output.with_suffix(".jsonl.1")
        fs.output.rename(rotated)
        fs.output.touch()
        fs.restart()
        fs.pipeline.tick(f.material,f.now+1)
        got=(rotated.read_text()+fs.output.read_text()).splitlines()
        self.assertEqual(got,[r[0] for r in expected])
        for k in KINDS:
            fs.add(k,getattr(f,k))
        fs.pipeline.tick(f.material,f.now+2)
        self.assertFalse(any(r.get("status")=="MATCHED" for r in fs.rows()[len(expected)-1:]))

    def test_missing_key_lost_reference_and_capacity(self):
        from unittest.mock import patch
        for cause in ("KEY_UNAVAILABLE", "SOURCE_LOST", "CAPACITY"):
            with self.subTest(cause=cause), tempfile.TemporaryDirectory() as d:
                fs=Files(Path(d))
                f=fixture(0)
                if cause=="KEY_UNAVAILABLE":
                    for k in KINDS:
                        fs.add(k,getattr(f,k))
                    fs.pipeline.tick(None,f.now)
                elif cause=="SOURCE_LOST":
                    fs.add("edge",f.edge)
                    fs.pipeline.tick(f.material,f.now)
                    fs.inputs["edge"].write_bytes(b"")
                    fs.restart()
                    fs.pipeline.tick(f.material,f.now+1)
                else:
                    fs.add("edge",f.edge)
                    fs.add("edge",fixture(1).edge)
                    with patch.object(correlate,"MAX_ROWS",1):
                        fs.pipeline.tick(f.material,f.now)
                fs.pipeline.tick(None if cause=="KEY_UNAVAILABLE" else f.material,
                                 f.now+correlate.MAX_AGE_NS+1)
                outcomes=[r for r in fs.rows() if r.get("stage")=="ERROR" and r["request_id"]==f.rid]
                self.assertEqual([r["reason"] for r in outcomes],[cause])
                self.assertFalse(any(r.get("status")=="MATCHED" for r in fs.rows()))
                fs.pipeline.close()

    def test_unread_segment_removed_and_unknown_leg(self):
        fs=Files(self.root)
        self.addCleanup(lambda:fs.pipeline.close())
        f=fixture(0)
        fs.add("edge",dict(f.edge,observation_leg="unknown"))
        with fs.inputs["edge"].open("ab") as stream:
            stream.write(b"incomplete")
        fs.pipeline.tick(f.material,f.now)
        fs.inputs["edge"].unlink()
        fs.pipeline.tick(f.material,f.now+1)
        fs.pipeline.tick(f.material,f.now+correlate.MAX_AGE_NS+2)
        c=Counter()
        for r in fs.rows():
            if r.get("source")=="edge":
                c.update(r["counts"])
        self.assertEqual((c["unknown_leg"],c["unread_segment_lost"],c["source_absent"]),(1,1,1))
        self.assertFalse(any(r.get("kind")=="request" for r in fs.rows()))

    def test_shared_transaction_and_replayed_nonce(self):
        for shared_tx in (False,True):
            with tempfile.TemporaryDirectory() as d:
                fs=Files(Path(d))
                a,b=fixture(0),fixture(1)
                for k in KINDS:
                    fs.add(k,getattr(a,k))
                fs.pipeline.tick(a.material,a.now)
                fs.restart()
                if shared_tx:
                    b.lua[1]="0"
                    b.eve["tx_id"]=0
                else:
                    b.bind_target(b.route,a.rid)
                    b.lua[1]="1"
                for k in KINDS:
                    fs.add(k,getattr(b,k))
                fs.pipeline.tick(b.material,b.now+1_000_000)
                rows=fs.rows()
                self.assertEqual([r["request_id"] for r in rows if r.get("status")=="MATCHED"],[a.rid])
                self.assertTrue(any(r.get("stage")=="REVOKED" and r["request_id"]==a.rid for r in rows))
                fs.pipeline.close()


if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--emit":
        cohort(Path(sys.argv[2]))
    else:
        unittest.main()
