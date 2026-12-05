"""EC2-local root-only snapshot and Unix-socket PostgreSQL restore drill."""
import argparse
import datetime, hashlib, json, os, pwd, shutil, subprocess, tempfile, time, zipfile
from pathlib import Path
os.umask(0o077)
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local-spec", type=Path, required=True)
    args = parser.parse_args()
    if os.geteuid() != 0 or args.local_spec.stat().st_mode & 0o777 != 0o600:
        parser.error("EC2 root and a private mode-0600 specification are required")
    SPEC = json.loads(args.local_spec.read_bytes())

def run(*args, stdin=None, timeout=15):
    return subprocess.check_output(args,stdin=stdin,stderr=subprocess.PIPE,text=True,timeout=timeout).strip()
def sha(p):
    with open(p,'rb') as stream: return hashlib.file_digest(stream,'sha256').hexdigest()
def utc(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def pg(*args,stdin=None,timeout=25):
    return run('runuser','-u','postgres','--',*map(str,args),stdin=stdin,timeout=timeout)
def sql(db,query, socket=None):
    host=('-h',str(socket),'-p','55481') if socket else ()
    return pg('psql',*host,'-XAtq','-v','ON_ERROR_STOP=1','-d',db,'-c',query)
def attest(path,expected):
    assert sha(path)==expected
def as_file(label,data):
    f=root/label
    f.write_bytes(data)
    f.chmod(0o600)
    return f
def capture(label,source,expected):
    assert source.is_file()
    assert sha(source)==expected
    f=root/label
    f.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    shutil.copyfile(source,f)
    f.chmod(0o600)
    attest(f,expected)
    return {'member':label,'sha256':expected,'bytes':f.stat().st_size}
def check_hashes(entries):
    for item in entries:
        attest(root/item['member'],item['sha256'])

if __name__ != '__main__':
    raise SystemExit('Run with an explicit local specification')

generation='p11-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
root=Path('/var/backups/websentinel-p11-recovery')/generation
root.mkdir(mode=0o700,parents=True,exist_ok=False)
root.parent.chmod(0o700)
assert root.stat().st_dev==Path('/').stat().st_dev
assert shutil.disk_usage(root).free > 500*1024*1024
phase='CAPTURE'
try:
    start=utc()
    archive={}
    databases={'security':'ws_r47_security','student':'ws_r47_student'}
    for logical, db in databases.items():
        pre=utc()
        p=root/f'{logical}.dump'
        with p.open('xb') as out:
            subprocess.run(['runuser','-u','postgres','--','pg_dump','--format=custom','--no-owner','--no-acl',db],
                           stdout=out,stderr=subprocess.PIPE,check=True,timeout=30)
        archive[logical]={'member':p.name,'sha256':sha(p),'bytes':p.stat().st_size,
                          'capture_bound_utc':[pre,utc()]}
    expected=SPEC['serving']
    def pid(unit):
        return run('systemctl','show','--value','-p','MainPID',unit)
    def execpath(unit):
        return Path('/proc',pid(unit),'exe')
    jarg=Path('/proc',pid('websentinel-r47-student'),'cmdline').read_bytes().split(b'\0')
    jar=Path(os.fsdecode(jarg[jarg.index(b'-jar')+1]))
    members=[capture('app/security.bin',execpath('websentinel-r47-security'),SPEC['binary']),
             capture('app/student.jar',jar,expected['student_jar_sha256'])]
    dist=Path('/opt/websentinel-v1/d7e236a/security/frontend/dist')
    for name,digest in expected['frontend']['https_assets'].items():
        members.append(capture('app/frontend/'+name,dist/name,digest))
    model_root=Path('/opt/websentinel-v1/003425e/scorer')
    files=model_root/'files.json'
    attest(files,expected['scorer']['release_file_manifest_sha256'])
    pins=json.loads(files.read_text())
    model=[name for name,digest in pins.items() if name.endswith('.onnx') and digest==expected['r37']['model_sha256']]
    assert len(model)==1
    members.append(capture('model/r37.onnx',model_root/model[0],expected['r37']['model_sha256']))
    model_config=[name for name in pins if name.endswith('manifest.json') and json.loads((model_root/name).read_text()).get('version')==expected['r37']['version']]
    assert len(model_config)==1
    members.append(capture('model/r37.json',model_root/model_config[0],pins[model_config[0]]))
    members.append(capture('model/scorer-files.json',files,expected['scorer']['release_file_manifest_sha256']))
    service_names=('nginx','postgresql@18-main','websentinel-aws-prevention','websentinel-r47-scorer',
                   'websentinel-r47-security','websentinel-r47-student','websentinel-r48-correlator','websentinel-r48-sensor')
    service_refs={}
    for unit in service_names:
        paths=run('systemctl','show','--value','-p','FragmentPath','-p','DropInPaths',unit).split()
        service_refs[unit]=[{'unit_reference':path,'sha256':sha(path)} for path in paths]
    config_metadata=as_file('systemd-config-reference.json',json.dumps(service_refs,indent=2).encode())
    members.append({'member':config_metadata.name,'sha256':sha(config_metadata),'bytes':config_metadata.stat().st_size})
    members.extend([capture('config/nginx.conf',Path('/etc/nginx/nginx.conf'),expected['nginx_main_sha256']),
                    capture('config/nginx-site.conf',Path('/etc/nginx/conf.d/websentinel-staging.conf'),expected['nginx_gateway_sha256']),
                    capture('config/suricata.yaml',Path('/etc/websentinel-r48/suricata.yaml'),SPEC['sensor_config_sha']),
                    capture('rules/pbl4.rules',Path('/opt/websentinel-r48/runtime/pbl4.rules'),expected['ruleset_sha256'])])
    registry=as_file('registry.json',bytes.fromhex(SPEC['registry_data']))
    attest(registry,SPEC['registry_sha'])
    members.append({'member':registry.name,'sha256':sha(registry),'bytes':registry.stat().st_size})
    for name,encoded in SPEC['manifests'].items():
        p=as_file(name,bytes.fromhex(encoded))
        members.append({'member':p.name,'sha256':sha(p),'bytes':p.stat().st_size})
    entries=list(archive.values())+members
    control=as_file('SHA256SUMS',''.join(x['sha256']+'  '+x['member']+'\n' for x in entries).encode())
    manifest=as_file('snapshot.json',json.dumps({'started_utc':start,'created_utc':utc(),'members':entries,
        'scope':'on-root EC2-local restore rehearsal; no plaintext secret files added by the manifest',
        'retention_review_utc':(datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(days=7)).isoformat(),
        'retention_policy':'Review within seven days with data owner. No scheduled deletion assumed.'},indent=2).encode())
    check_hashes(entries)
    phase='ISOLATED_RESTORE'
    pgroot=Path('/usr/lib/postgresql/18/bin')
    account=pwd.getpwnam('postgres')
    restore_begin=time.monotonic()
    with tempfile.TemporaryDirectory(prefix='ws-p11-rehearsal-',dir='/var/tmp') as scratch:
        work=Path(scratch)
        os.chown(work,account.pw_uid,account.pw_gid)
        local=work/'data'
        pg(pgroot/'initdb','-D',local,'--auth=peer','--no-locale','--encoding=UTF8',timeout=26)
        pg(pgroot/'pg_ctl','-D',local,'-l',work/'postgres.log','-o',f"-c listen_addresses='' -c unix_socket_directories={work} -p 55481 -c shared_buffers=32MB",'-w','start')
        try:
            assert sql('postgres','SHOW listen_addresses;',work)==''
            assert sql('postgres','SHOW data_directory;',work)==str(local)
            db_stats={}
            for label,item in archive.items():
                sql('postgres','CREATE DATABASE ws_p11_restore_'+label,work)
                db='ws_p11_restore_'+label
                with (root/item['member']).open('rb') as stream:
                    pg(pgroot/'pg_restore','--exit-on-error','--single-transaction','--no-owner','--no-acl',
                       '-h',work,'-p','55481','-d',db,stdin=stream,timeout=40)
                tables=sql(db,"SELECT count(*) FROM information_schema.tables WHERE table_schema='public' AND table_type='BASE TABLE';",work)
                if label=='security':
                    ledger=json.loads(sql(db,'SELECT json_agg(version ORDER BY version) FROM _sqlx_migrations WHERE success;',work))
                    assert ledger==list(range(1,23))
                    counts=json.loads(sql(db,"SELECT json_build_object('normalized_events',(SELECT count(*) FROM normalized_events),'alerts',(SELECT count(*) FROM security_alerts),'receipts',(SELECT count(*) FROM model_receipts));",work))
                else:
                    ledger=json.loads(sql(db,'SELECT json_agg(version ORDER BY installed_rank) FROM flyway_schema_history WHERE success;',work))
                    assert ledger==['1','2']
                    counts=json.loads(sql(db,"SELECT json_build_object('students',(SELECT count(*) FROM students),'audit',(SELECT count(*) FROM access_logs));",work))
                db_stats[label]={'ledger':ledger,'tables':int(tables),'aggregate_counts':counts}
            (work/'assets-restore').mkdir()
            for item in members:
                f=work/'assets-restore'/item['member']
                f.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(root/item['member'],f)
                attest(f,item['sha256'])
            binary=work/'assets-restore/app/security.bin'
            binary.chmod(0o700)
            assert 'not found' not in run('ldd',binary)
            with zipfile.ZipFile(work/'assets-restore/app/student.jar') as jar_file:
                assert jar_file.testzip() is None
            for path in (root/'model/r37.json',root/'registry.json',root/'systemd-config-reference.json'):
                assert json.loads(path.read_bytes())
        finally:
            pg(pgroot/'pg_ctl','-D',local,'-m','fast','-w','stop')
    result={'status':'PASS_EC2_LOCAL_SNAPSHOT_RESTORE_SCOPED','on_root':True,'generation':str(root),'captured_utc':start,
        'db_cutoff_intervals_utc':{k:v['capture_bound_utc'] for k,v in archive.items()},
        'restore_seconds':round(time.monotonic()-restore_begin,3),'restored_databases':db_stats,
        'checksum_sha256':sha(control),'snapshot_manifest_sha256':sha(manifest),
        'backup_member_count':len(entries),'backup_bytes':sum(x['bytes'] for x in entries),
        'recovery_full_dr':'OPEN','end_utc':utc(),
        'limitations':['Root volume failure domain only','Independent storage and key escrow unverified',
                       'Database cutoffs are separate snapshots; coordinator and full-service boot deferred',
                       'Systemd and private environment escrow retained as references only']}
    print('\nRQ_READBACK='+json.dumps(result),flush=True)
except BaseException as error:
    fail={'status':'FAILED_SCOPED_REHEARSAL','phase':phase,'error_type':type(error).__name__,'generation':str(root)}
    print('\nRQ_READBACK='+json.dumps(fail),flush=True)
