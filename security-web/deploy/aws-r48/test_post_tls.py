"""Benign Post-TLS verification. Run under unshare -Urn with NGINX/NJS/Stream and Suricata 8.0.3."""
from datetime import datetime, timezone
import hashlib
import http.client
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import shutil
import ssl
import subprocess as sp
import tempfile
from threading import Thread
from textwrap import dedent
import time

from correlation_store import Pipeline
import gateway
import direct_witness
import post_tls

root = Path(__file__).resolve().parents[2]
aws = Path(__file__).resolve().parent
modules = Path(os.environ.get("WS_NGINX_MODULES", "/usr/lib/nginx/modules"))
suricata_config = os.environ.get("WS_SURICATA_CONFIG", "/etc/suricata")
nginx = os.environ.get("WS_NGINX", "nginx")
suricata = os.environ.get("WS_SURICATA", "suricata")
env = dict(os.environ, WS_SENSOR_GENERATION="a"*32)

class Stub(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    requests = {}
    audit = {}
    witnesses = {}
    def do_GET(self):
        self.record()
    def do_POST(self):
        self.record()
    def record(self):
        data = self.rfile.read(int(self.headers.get('Content-Length','0')))
        self.requests[self.headers['X-Request-Id']] = (self.command,self.path,self.headers.get('Cookie'),data)
        rid = self.headers["X-Request-Id"]
        self.witnesses[rid] = self.headers.get("X-WS-Direct-Witness")
        self.audit[rid] = dict(
            request_id=rid, event_id="isolated-"+rid, source="STUDENT_AUDIT", source_instance="aws-r47",
            http_method=self.command, uri_path=self.path.split("?", 1)[0], status_code=200,
            timestamp=datetime.now(timezone.utc).isoformat(), client_ip=self.headers["X-Forwarded-For"],
        )
        self.send_response(200)
        self.send_header('Content-Type','application/json; scope=PRIVATE_RESPONSE')
        self.send_header('Set-Cookie','sid=PRIVATE_RESPONSE_COOKIE')
        self.send_header('Content-Length','2')
        if self.witnesses[rid]:
            self.send_header('X-WS-Direct-Witness', self.witnesses[rid])
        self.send_header('Connection','close')
        self.end_headers()
        self.wfile.write(b'{}')
    def log_message(self,*args):
        pass

def main():
    # Refuse to bind ports outside the disposable network namespace.
    assert os.geteuid() == 0
    links = json.loads(sp.check_output(["ip", "-j", "link", "show"]))
    assert {link["ifname"] for link in links} == {"lo"}
    sp.run(["ip", "link", "set", "lo", "up"], check=True)
    with tempfile.TemporaryDirectory(prefix='ws-post-lab.') as work, HTTPServer(('127.0.0.1',8080),Stub) as server:
        p=Path(work)
        for name in ['pbl4-access.conf','https-shadow-mirror.conf']:
            shutil.copyfile(root/'nginx'/name,p/name)
        shutil.copyfile(root/'tests/njs/proof-probe.js',p/'proof-probe.js')
        shutil.copyfile(aws/'post-tls-evidence.lua',p/'post-tls-evidence.lua')
        state=p/'sensor';state.mkdir()
        settings=post_tls.render_sensor(p,state)
        settings=settings.replace('/etc/suricata/',suricata_config+'/')
        settings += 'detect:\n  sgh-mpm-context: single\n'
        core_rules=post_tls.rules_without_ingress((root/'suricata/pbl4.rules').read_text())
        rules = p/'pbl4.rules'
        rules.write_text(core_rules)
        sy=p/'sensor.yaml';sy.write_text(settings)
        out=sp.run([str(suricata),'-T','-c',str(sy),'--af-packet','--runmode','workers'],env=env,text=True,stdout=sp.PIPE,stderr=sp.STDOUT).stdout
        assert '26 rules successfully loaded, 0 rules failed, 0 rules skipped' in out, out
        markers=[
            (1980001,'to_server','http.uri.raw; content:"LAB-QUERY-PROBE";'),
            (1980002,'to_server','http.user_agent; content:"LAB-UA-PROBE";'),
            (1980003,'to_server','http.request_body; content:"LAB-BODY-JSON";'),
            (1980004,'to_server','http.request_body; content:"LAB-BODY-FORM";'),
            (1980005,'to_server','http.request_body; content:"LAB-BODY-MULTI";'),
            (1980006,'to_client','http.stat_code; content:"200"; http.response_header; content:"PRIVATE_RESPONSE_COOKIE";'),
        ]
        rules.write_text(core_rules+"\n"+"\n".join(
            f'alert http any any -> any any (flow:established,{direction}; {options} sid:{sid}; rev:1;)'
            for sid,direction,options in markers)+"\n")
        key=p/'key.json'; material={'key':'d'*64,'epoch':'b'*32,'kid':'local'}
        key.write_text(json.dumps(material));key.chmod(0o600)
        sp.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1','-subj','/CN=localhost',
                '-addext','subjectAltName=DNS:localhost','-keyout',p/'host.key','-out',p/'host.pem'],
                stdout=sp.DEVNULL,stderr=sp.DEVNULL,check=True)
        base = dedent(f"""\
    server {{
            listen 127.0.0.1:18443 ssl;
            server_name localhost;
            ssl_certificate {p}/host.pem;
            ssl_certificate_key {p}/host.key;
            add_header X-Request-Id $request_id always;
        location /api/ {{
            proxy_pass http://127.0.0.1:8080;
            proxy_http_version 1.1;
            proxy_set_header Host $host;
            proxy_set_header X-Request-Id $request_id;
            proxy_set_header X-Forwarded-For $remote_addr;
            proxy_set_header X-Forwarded-Proto https;
            proxy_hide_header X-Request-Id;
        }}
    }}
    """)
        edge=p/'edge.jsonl'
        (p/"index.html").write_text("test")
        base = base.replace("    location /api/ {", f"""    root {p};
    location / {{ try_files $uri $uri/ /index.html; }}
    location /api/ {{""")
        rendered=gateway.render(base,p,key,'""',edge,p/'never.sock')
        shutil.copyfile(aws/'direct-witness.js',p/'direct-witness.js')
        rendered=direct_witness.render(post_tls.render_site(rendered),p)
        js=modules/'ngx_http_js_module.so'
        stream=modules/'ngx_stream_module.so'
        conf=p/'nginx.conf'
        temps=''.join(f'{name}_temp_path {p}/{name};\n' for name in ('client_body','proxy','fastcgi','uwsgi','scgi'))
        conf.write_text(post_tls.render_main(f'''load_module {js};
    load_module {stream};
    master_process off;
    user root root;
    pid {p}/nginx.pid;
    error_log {p}/nginx.log crit;
    events {{ worker_connections 64; }}
    http {{
        access_log off;
        {temps}
        {rendered}
    }}'''))
        sp.run([nginx,'-t','-p',p,'-c',conf],check=True)
        Thread(target=server.serve_forever,daemon=True).start()
        with (p/'suricata.log').open('w+') as log, (p/'nginx.log.stdout').open('w+') as nglog:
            sensor = sp.Popen([str(suricata),'-c',str(sy),'--af-packet','--runmode','workers','--set','sensor-name=ws-generation-'+'a'*32],env=env,stdout=log,stderr=sp.STDOUT)
            proxy = sp.Popen([nginx,'-p',p,'-c',conf,'-g','daemon off;'],stdout=nglog,stderr=sp.STDOUT)
            try:
                for i in range(60):
                    if 'engine started' in (p/'suricata.log').read_text().lower(): break
                    time.sleep(.1)
                ctx=ssl.create_default_context(cafile=p/'host.pem')
                cohort=[
                    ("GET","/api/classes?page=2",None,None,"signed"),
                    ("POST","/api/auth/logout",b'{}',"application/json","signed"),
                    ("GET","/api/students?search=LAB-QUERY-PROBE&identity=PRIVATE_QUERY",None,None,"direct"),
                    ("POST","/api/students",b'{"student":"LAB-BODY-JSON","email":"PRIVATE_BODY"}',"application/json","direct"),
                    ("POST","/api/students",b'name=LAB-BODY-FORM&password=PRIVATE_FORM',"application/x-www-form-urlencoded","direct"),
                    ("POST","/api/students",b'--X\r\nContent-Disposition: form-data; name="photo"\r\n\r\nLAB-BODY-MULTI\r\n--X--\r\n',"multipart/form-data; boundary=X","direct"),
                ]
                by_rid={}
                for method,path,body,kind,scope in cohort:
                    c=http.client.HTTPSConnection('localhost',18443,context=ctx)
                    headers={'Authorization':'Bearer PRIVATE_AUTH','Cookie':'sid=PRIVATE_COOKIE','Referer':'https://localhost/PRIVATE_REFER','User-Agent':'LAB-UA-PROBE PRIVATE_AGENT'}
                    if scope == "direct":
                        headers["X-WS-Direct-Witness"] = "f" * 64
                    if kind: headers['Content-Type']=kind
                    c.request(method,path,body,headers)
                    response=c.getresponse();assert response.status==200,(method,path,response.status,(p/'nginx.log').read_text());response.read()
                    assert not response.getheader('X-WS-Direct-Witness')
                    rid=response.getheader('X-Request-Id')
                    assert Stub.requests[rid] == (method,path,'sid=PRIVATE_COOKIE',body or b'')
                    by_rid[rid]=(method,path,scope)
                    c.close()
                for i in range(30):
                    time.sleep(.1)
                    metadata=(state/'http-observed.jsonl').read_text()
                    if len(metadata.splitlines())==len(cohort): break
                metadata=(state/'http-observed.jsonl').read_text()
                native=(state/'eve.json').read_text()
                for banned in ('PRIVATE_','LAB-','X-WS-Proof','X-WS-Receipt','X-Forwarded-For'):
                    assert banned not in metadata+native,banned
                rows=[json.loads(x) for x in metadata.splitlines()]
                eve=[json.loads(x) for x in native.splitlines()]
                assert len(rows)==len(cohort),(len(rows),(p/'suricata.log').read_text())
                assert all(r['http']['status']==200 and r['in_iface']=='lo' and 'http_user_agent' not in r['http'] for r in rows)
                counts = {name: sum(r['observation_leg']==name for r in rows) for name in ('SIGNED','DIRECT')}
                assert counts == {'SIGNED':2,'DIRECT':4},counts
                assert {r['http'].get('request_id') for r in rows if r['observation_leg']=='DIRECT'}=={k for k,v in by_rid.items() if v[2]=='direct'}
                assert {e['alert']['signature_id'] for e in eve if e['event_type']=='alert'}=={row[0] for row in markers}
                assert len({(r['host'],r['flow_id'],r['tx_id']) for r in rows})==len(rows)
                edge_rows = {r["request_id"]: r for r in map(json.loads, edge.read_text().splitlines())}
                witnesses = set()
                for row in rows:
                    if row["observation_leg"] == "SIGNED":
                        assert "direct_witness_digest" not in row["http"]
                        continue
                    rid = row["http"]["request_id"]
                    witness = Stub.witnesses[rid]
                    assert witness and len(witness) == 64 and witness != "f" * 64
                    witnesses.add(witness)
                    assert witness not in edge.read_text() + metadata + native
                    digest = hashlib.sha256((rid + ":" + witness).encode()).hexdigest()
                    assert row["http"]["direct_witness_digest"] == edge_rows[rid]["direct_witness_digest"] == digest
                assert len(witnesses) == counts["DIRECT"]
                assert all(not edge_rows[rid]["direct_witness_digest"] for rid in by_rid if by_rid[rid][2] == "signed")
                audit=p/'audit.jsonl'
                audit.write_text(''.join(json.dumps(row)+'\n' for row in Stub.audit.values()))
                capture=p/'proof.jsonl'
                capture.touch()
                now=time.time_ns()
                logs=[edge,state/'chain.tsv',state/'eve.json',audit]
                pipeline=Pipeline(logs,capture,http_metadata=state/'http-observed.jsonl')
                try:
                    pipeline.tick(material,now)
                    pipeline.tick(material,now+100000000)
                finally:
                    pipeline.close()
                calls=[json.loads(line) for line in capture.read_text().splitlines()]
                matches=[v for v in calls if v.get('status')=='MATCHED']
                assert {v['request_id'] for v in matches}=={k for k,v in by_rid.items() if v[2]=='signed'},[x.get('reason') for x in calls]
                assert len(matches)==2
                # Use the existing sensitive-path contract on disposable lo only.
                # An SPA redirect must retain only the classification, not the URI.
                for target in ("/.env?note=PRIVATE_QUERY","/home?next=/.env","/environment"):
                    c=http.client.HTTPSConnection("localhost",18443,context=ctx)
                    try:
                        c.request("GET",target)
                        response=c.getresponse()
                        response.read()
                        assert response.status==200
                    finally:
                        c.close()
                new_rows=edge.read_text().splitlines()[len(cohort):]
                assert len(new_rows)==1
                assert not any(x in new_rows[0] for x in ("PRIVATE_QUERY","/.env","?"))
                flagged=json.loads(new_rows[0])
                assert flagged["observation_leg"]=="edge_non_api"
                assert flagged["rule_signals"]=={"SENSITIVE_PATH_PROBE":1}
                if output := os.environ.get("WS_POST_TLS_EDGE_FLAG"):
                    Path(output).write_text(new_rows[0]+"\n")
                if output := os.environ.get("WS_POST_TLS_HTTP"):
                    Path(output).write_text(metadata)
                print(json.dumps({'native_rule_load':[26,0,0],'http_request_response':counts,'synthetic_buffer_oracles':len(markers),
                    'synthetic_no_private_canaries_in_logs':True,'direct_witness_pairs':len(witnesses),'correlator':{'signed_matched':2,'direct_outside_signed_scope':4,'duplicate_transactions':0},
                    'production_rules_sha256':hashlib.sha256(core_rules.encode()).hexdigest()}))
            finally:
                for proc in (proxy,sensor):
                    proc.terminate()
                    proc.wait(timeout=8)


if __name__ == "__main__":
    main()
