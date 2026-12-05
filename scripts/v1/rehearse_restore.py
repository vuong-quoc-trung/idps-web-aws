"""Restore isolated fixture databases; never accepts a host, database URL or external connection."""
import argparse
import os
import secrets
import tempfile
import hashlib
import json
from pathlib import Path
import sys
import subprocess as sp
import time

if not __debug__:
    sys.exit("Run the rehearsal with assertions enabled")

ROOT=Path(__file__).resolve().parents[2]
cli=argparse.ArgumentParser(description=__doc__)
cli.add_argument("--beta-smoke",action="store_true",help="Boot pinned local Beta artifacts against the restored fixture databases.")
cli.add_argument("--candidate-binary", type=Path, help="Also check both exact-ledger startup guards with an offline candidate build.")
args=cli.parse_args()
smoke=args.beta_smoke
if args.candidate_binary and not smoke:
    cli.error("--candidate-binary requires --beta-smoke")
candidate = args.candidate_binary.resolve(strict=True) if args.candidate_binary else None
password=secrets.token_hex(24)
network=["--network=none"] if not smoke else ["-p","127.0.0.1::5432"]
started=time.monotonic()
cid=sp.check_output(["docker","run","--pull=never","--rm","-d",*network,"--tmpfs","/var/lib/postgresql","-e","POSTGRES_PASSWORD","docker.io/library/postgres:18-alpine"],env=dict(os.environ,POSTGRES_PASSWORD=password),text=True).strip()
def call(*args,data=None):
    return sp.check_output(["docker","exec","-i",cid,*args],input=data)
def sql(db,query):
    return call("psql","-XqAt","-v","ON_ERROR_STOP=1","-U","postgres","-d",db,data=query.encode()).decode().strip()
def restore(source,target):
    blob=call("pg_dump","-Fc","-U","postgres",source)
    digest=hashlib.sha256(blob).hexdigest()
    with tempfile.TemporaryDirectory() as scratch:
        archive=Path(scratch)/"fixture.dump"
        archive.write_bytes(blob)
        recovered=archive.read_bytes()
        if hashlib.sha256(recovered).hexdigest()!=digest:
            raise ValueError("Fixture dump integrity check failed")
        sql("postgres","CREATE DATABASE "+target)
        call("pg_restore","--exit-on-error","--single-transaction","-U","postgres","-d",target,data=recovered)
    return digest
try:
    for _ in range(80):
        if sp.run(["docker","exec",cid,"pg_isready","-h","127.0.0.1"],capture_output=True).returncode==0: break
        time.sleep(.25)
    for db in ("student","security"):sql("postgres","CREATE DATABASE "+db)
    if smoke:
        import beta_recovery_smoke as beta
        temporary=tempfile.TemporaryDirectory()
        directory=Path(temporary.name)
        baseline=beta.stage(directory)
        db_port=int(sp.check_output(["docker","port",cid,"5432/tcp"],text=True).strip().split(":")[-1])
        beta.student(directory,db_port,password,False)
    else:
        for f in sorted((ROOT/"student-web/backend/src/main/resources/db/migration").glob("*.sql")):sql("student",f.read_text())
    sql("student","INSERT INTO access_logs(created_at,request_path,http_method,status_code,action) VALUES(now(),'/fixture','GET',200,'READ')")
    sql("security","CREATE TABLE _sqlx_migrations(version bigint primary key,checksum bytea,success boolean)")
    migrations=sorted((ROOT/"security-web/migrations").glob("*.sql"))
    def migrate(f):
        v=int(f.name[:4]);checksum=hashlib.sha384(f.read_bytes()).hexdigest()
        sql("security",f.read_text()+f"\nINSERT INTO _sqlx_migrations VALUES({v},decode('{checksum}','hex'),true);")
    assert [int(f.name[:4]) for f in migrations]==list(range(1,23)), "Rollback recipe requires exactly migrations 1..22"
    for f in migrations[:20]:migrate(f)
    pre=restore("security","pre_upgrade")
    for f in migrations[20:]:migrate(f)
    sql("security","INSERT INTO ingestion_errors(event_key,source,reason) VALUES('post-cutover','NGINX','fixture')")
    sql("security","INSERT INTO model_inputs(request_id,version,model_sha256,receipt_ns) VALUES('fixture','fixture','fixture',1)")
    start=time.monotonic()
    sd=restore("student","student_restored");cd=restore("security","candidate_archive")
    restore("candidate_archive","rollback_copy")
    # Only the disposable rollback copy loses candidate-specific objects.
    sql("rollback_copy","BEGIN; DROP VIEW foundation_records_v2; DROP VIEW foundation_records_v2_base; DROP FUNCTION foundation_numeric_fields(jsonb,text[]); DROP TABLE model_inputs,model_receipts,pipeline_journal,correlation_revisions; DELETE FROM _sqlx_migrations WHERE version>20; COMMIT;")
    ledger="SELECT version,encode(checksum,'hex'),success FROM _sqlx_migrations ORDER BY version"
    assert sql("pre_upgrade",ledger)==sql("rollback_copy",ledger)
    assert sql("student_restored","SELECT count(*) FROM access_logs WHERE request_path='/fixture'")=="1"
    assert sql("rollback_copy","SELECT count(*) FROM ingestion_errors WHERE event_key='post-cutover'")=="1"
    assert sql("candidate_archive","SELECT count(*) FROM model_inputs")=="1"
    if smoke:
        student_ledger = "SELECT version,checksum,success FROM flyway_schema_history WHERE version IS NOT NULL ORDER BY installed_rank"
        assert sql("student_restored",student_ledger)==sql("student",student_ledger)=="1|-1490783736|t\n2|1660702612|t"
        beta.smoke(directory,db_port,password,baseline)
        if candidate:
            beta.security_start(directory, db_port, password, candidate, "candidate_archive")
            beta.security_start(directory, db_port, password, candidate, "rollback_copy", reject=True)
            beta.security_start(directory, db_port, password, directory/"security", "candidate_archive", reject=True)
            assert sql("rollback_copy",ledger)==sql("pre_upgrade",ledger)
            assert sql("candidate_archive",ledger)==sql("security",ledger)
            assert sql("candidate_archive","SELECT count(*) FROM model_inputs WHERE request_id='fixture'")=="1"

    print(json.dumps(dict(beta_smoke=smoke,dual_ledger_startup=bool(candidate),total_seconds=round(time.monotonic()-started,3),scope="isolated quiescent PostgreSQL fixtures",restore_seconds=round(time.monotonic()-start,3),
                          post_cutover_fixture_rows_lost=0,security_pre_sha256=pre,student_dump_sha256=sd,candidate_dump_sha256=cd)))
finally:
    if smoke and "temporary" in globals(): temporary.cleanup()
    sp.run(["docker","stop","--time","2",cid],check=True,stdout=sp.DEVNULL)
