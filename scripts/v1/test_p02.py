"""Run the bounded offline Phase 1A acceptance suite with an ephemeral local PostgreSQL."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess as sp
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
SEC = ROOT / "security-web"
IMAGE = "docker.io/library/postgres:18-alpine"


def check_baseline():
    baseline = json.loads((ROOT / "release/v1/serving-baseline.json").read_text())
    def digest(path, algo="sha256"):
        return hashlib.new(algo, (ROOT / path).read_bytes()).hexdigest()
    for name, path in baseline["runtime_source_matches"].items():
        original = sp.check_output(["git","show",baseline["baseline_sha"]+":"+path],cwd=ROOT)
        assert hashlib.sha256(original).hexdigest() == baseline["guest_sha256"][name], name
    for path, expected in baseline["locks_sha256"].items():
        assert digest(path) == expected, path
    for name, expected in baseline["sqlx_serving_sha384"].items():
        assert digest("security-web/migrations/"+name,"sha384") == expected, name
    r37 = json.loads((ROOT/"ai-training/contracts/quality-freeze-r37/release/manifest.json").read_text())
    assert all(r37[k] == v for k,v in baseline["r37"].items())
    assert digest(baseline["runtime_source_matches"]["model_onnx"]) == r37["model_sha256"]
    sys.path.insert(0,str(SEC/"deploy/aws-r48"))
    import gateway
    scopes=json.loads((ROOT/"contracts/observation-scope-v1.json").read_text())["groups"]
    assert scopes[0]["routes"] == [{"method":m,"label":r} for m,r in sorted(gateway.ROUTES)]
    for name in gateway.CATALOG_COLLECTIONS:
        assert gateway.observed_label("GET",f"/api/{name}/2") in scopes[1]["routes"]
    import jsonschema
    schema=json.loads((ROOT/"contracts/foundation-record-v2.schema.json").read_text())
    jsonschema.Draft202012Validator.check_schema(schema)


def main(extra_filters=(), *, only=False):
    if not only:
        check_baseline()
        sp.run([sys.executable,"-B",ROOT/"scripts/v1/rule_inventory.py"],check=True)
        sp.run([sys.executable,"-B","-m","unittest","-q","test_correlate","test_pipeline"],cwd=SEC/"deploy/aws-r48",check=True)
    env=dict(os.environ,POSTGRES_PASSWORD=secrets.token_hex(18))
    cid=sp.check_output(["docker","run","--pull=never","--rm","-d","--tmpfs","/var/lib/postgresql:rw",
                         "-e","POSTGRES_PASSWORD","-p","127.0.0.1::5432",IMAGE],text=True,env=env).strip()
    try:
        port=sp.check_output(["docker","port",cid,"5432/tcp"],text=True).strip().split(":")[-1]
        env["DATABASE_URL"]=f"postgres://postgres:{env['POSTGRES_PASSWORD']}@127.0.0.1:{int(port)}/postgres"
        for _ in range(60):
            if sp.run(["docker","exec",cid,"pg_isready","-h","127.0.0.1"],stdout=sp.DEVNULL,stderr=sp.DEVNULL).returncode==0:
                break
            time.sleep(0.25)
        else:
            raise RuntimeError("Local PostgreSQL did not become ready")
        sp.run(["cargo","test","--locked","--offline","--bin","pbl4-security-demo","--",
                *([] if only else ["p02_","three_source::tests::","ingestion_rotation_restart_partial_and_dedup",
                "malformed_oversized_partial_and_rotation_do_not_poison_later_events"]),*extra_filters],cwd=SEC,env=env,check=True)
    finally:
        sp.run(["docker","stop","--time","2",cid],check=True,stdout=sp.DEVNULL)


if __name__=="__main__":
    main()
