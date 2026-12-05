"""Local-only recovery checks using pinned public assets, executable and JAR."""
from contextlib import contextmanager
import hashlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import functools
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess as sp
import threading
import time
from urllib.error import URLError
from urllib.request import build_opener, ProxyHandler, Request

ROOT = Path(__file__).resolve().parents[2]
HTTP = build_opener(ProxyHandler({}))


def stage(directory):
    baseline = json.loads((ROOT / "release/v1/serving-baseline.json").read_text())
    paths = json.loads((ROOT / "release/v1/p03-candidate.json").read_text())["beta_bundle_local_hash_matches"]
    for key, source in paths.items():
        source = Path(source)
        if key == "rust_running":
            dest = directory / "security"
        elif key == "student_jar":
            dest = directory / "student.jar"
        else:
            ui = directory / ("frontend/dist" if key.startswith("security_") else "student-ui")
            dest = ui / "index.html" if key.endswith("_html") else ui / "assets" / source.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)
        with dest.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != baseline["guest_sha256"][key]:
                raise ValueError("Beta artifact mismatch: " + key)
    (directory / "security").chmod(0o700)
    return baseline


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def fetch(url, data=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = Request(url, headers=headers, data=json.dumps(data).encode() if data else None)
    with HTTP.open(req, timeout=3) as response:
        return response.read()


@contextmanager
def server(args, env, directory, ready):
    # Do not inherit deployment credentials or proxy settings.
    clean = dict(PATH=os.environ["PATH"], HOME=str(directory), LANG="C.UTF-8")
    log = directory / "fixture-service.log"
    with log.open("wb") as output:
        child = sp.Popen(args, env={**clean, **env}, cwd=directory, stdout=output, stderr=output)
        try:
            for _ in range(240):
                if child.poll() is not None:
                    # Only return exception classes; application logs may contain synthetic tokens.
                    import re
                    errors = re.findall(r'(?:Caused by: )?([\w.]+(?:Exception|Error))\b',log.read_text(errors="replace"))
                    raise RuntimeError("Fixture service exited: " + str(errors[-3:]))
                try:
                    fetch(ready)
                    break
                except (URLError, TimeoutError):
                    time.sleep(.25)
            else:
                raise RuntimeError("Fixture loopback readiness timeout")
            yield
        finally:
            child.terminate()
            try:
                child.wait(timeout=8)
            except sp.TimeoutExpired:
                child.kill()
                child.wait()


def student(directory, db_port, password, restored):
    app_port = port()
    url = f"http://127.0.0.1:{app_port}/api/auth/csrf"
    name = "student_restored" if restored else "student"
    env = dict(DB_URL=f"jdbc:postgresql://127.0.0.1:{db_port}/{name}", DB_USERNAME="postgres",
               DB_PASSWORD=password, SERVER_PORT=str(app_port), STUDENT_BIND_ADDRESS="127.0.0.1",
               STUDENT_AUDIT_HMAC_KEY=secrets.token_hex(32), STUDENT_AUDIT_LOG_ENABLED="false",
               AUDIT_RETENTION_ENABLED="false", BOOTSTRAP_ADMIN_ENABLED="false")
    with server(["java","-Xmx320m","-jar","student.jar"],env,directory,url):
        assert json.loads(fetch(url))["token"]


def smoke(directory, db_port, password, baseline):
    student(directory, db_port, password, True)
    # Production NGINX serves static Student assets. Test their delivery using a
    # loopback file server, independently from the restored Spring endpoint.
    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *_):
            pass
    handler = functools.partial(Quiet, directory=str(directory/"student-ui"))
    with ThreadingHTTPServer(("127.0.0.1",0),handler) as http:
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        try:
            check_ui(f"http://127.0.0.1:{http.server_port}", "student", baseline)
        finally:
            http.shutdown()
            thread.join()
    security_start(directory, db_port, password, directory/"security", "rollback_copy", baseline=baseline)


def security_start(directory, db_port, password, binary, database, *, baseline=None, reject=False):
    pw = secrets.token_urlsafe(24)
    binary = str(binary)
    hashed = sp.check_output([binary,"--hash-password"],input=pw,text=True,cwd=directory).strip()
    addr = f"127.0.0.1:{port()}"
    url = "http://"+addr
    env = dict(DATABASE_URL=f"postgres://postgres:{password}@127.0.0.1:{db_port}/{database}",
               APP_ADDR=addr, ADMIN_PASSWORD_HASH=hashed, WS_NATIVE_SCHEMA_CHECK_ONLY="1",
               AUTO_BLOCK="false", ENFORCEMENT_MODE="OFF", PBL4_FIREWALL_CMD="/bin/false",
               SURICATA_EVE_PATH=str(directory/"empty-eve"), NGINX_ACCESS_PATH=str(directory/"empty-access"))
    if reject:
        clean = dict(PATH=os.environ["PATH"], HOME=str(directory), LANG="C.UTF-8")
        result = sp.run([binary], env={**clean, **env}, cwd=directory, capture_output=True, timeout=8)
        assert result.returncode != 0 and b"Native database migration checksum mismatch" in result.stderr
        return
    with server([binary],env,directory,url+"/health"):
        if baseline:
            check_ui(url, "security", baseline)
        token=json.loads(fetch(url+"/api/auth/login",{"username":"admin","password":pw}))["token"]
        assert isinstance(json.loads(fetch(url+"/api/alerts",token=token)),list)


def check_ui(url, kind, baseline):
    html=fetch(url+"/")
    assert hashlib.sha256(html).hexdigest()==baseline["guest_sha256"][kind+"_html"]
    for ext in ("js","css"):
        name=baseline["live_names"][kind+"_"+ext]
        assert name.encode() in html
        assert hashlib.sha256(fetch(url+"/assets/"+name)).hexdigest()==baseline["guest_sha256"][kind+"_"+ext]
