"""Restore isolated fixture databases; never accepts a host, database URL or external connection."""
import hashlib
import json
from pathlib import Path
import subprocess as sp
import time

ROOT=Path(__file__).resolve().parents[2]
cid=sp.check_output(["docker","run","--pull=never","--rm","-d","--network=none","--tmpfs","/var/lib/postgresql","-e","POSTGRES_HOST_AUTH_METHOD=trust","docker.io/library/postgres:18-alpine"],text=True).strip()
def call(*args,data=None):
    return sp.check_output(["docker","exec","-i",cid,*args],input=data)
def sql(db,query):
    return call("psql","-XqAt","-v","ON_ERROR_STOP=1","-U","postgres","-d",db,data=query.encode()).decode().strip()
def restore(source,target):
    blob=call("pg_dump","-Fc","-U","postgres",source)
    sql("postgres","CREATE DATABASE "+target)
    call("pg_restore","--exit-on-error","-U","postgres","-d",target,data=blob)
    return hashlib.sha256(blob).hexdigest()
try:
    for _ in range(80):
        if sp.run(["docker","exec",cid,"pg_isready","-h","127.0.0.1"],capture_output=True).returncode==0: break
        time.sleep(.25)
    for db in ("student","security"):sql("postgres","CREATE DATABASE "+db)
    for f in sorted((ROOT/"student-web/backend/src/main/resources/db/migration").glob("*.sql")):sql("student",f.read_text())
    sql("student","INSERT INTO access_logs(created_at,request_path,http_method,status_code,action) VALUES(now(),'/fixture','GET',200,'READ')")
    sql("security","CREATE TABLE _sqlx_migrations(version bigint primary key,checksum bytea,success boolean)")
    migrations=sorted((ROOT/"security-web/migrations").glob("*.sql"))
    def migrate(f):
        v=int(f.name[:4]);checksum=hashlib.sha384(f.read_bytes()).hexdigest()
        sql("security",f.read_text()+f"\nINSERT INTO _sqlx_migrations VALUES({v},decode('{checksum}','hex'),true);")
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
    print(json.dumps(dict(scope="isolated quiescent PostgreSQL fixtures",restore_seconds=round(time.monotonic()-start,3),
                          post_cutover_fixture_rows_lost=0,security_pre_sha256=pre,student_dump_sha256=sd,candidate_dump_sha256=cd)))
finally:
    sp.run(["docker","stop","--time","2",cid],check=True,stdout=sp.DEVNULL)
