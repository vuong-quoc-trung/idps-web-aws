"""Emit a benign local cohort through the candidate NGINX maps and R48 log format."""
import argparse
import http.client
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "security-web/deploy/aws-r48"))
import gateway


def capture(binary):
    kit = ROOT / "security-web/nginx"
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory)
        journal = work / "edge.jsonl"
        base = "    location /api/ {\n        proxy_pass http://127.0.0.1:8080;"
        rendered = gateway.render(base, kit, work / "unused-key", 0, journal, work / "unused-socket")
        formatter = rendered[rendered.index("log_format r48_access"):].split("';", 1)[0] + "';"
        # Only the signed-leg variables are stubbed. No mirror, backend or external interface.
        variables = {"r49_log_path": "$uri", "r49_log_dispatch": '""', "r49_log_host": "$host",
                     "r51_route_group": "fixture", "r51_leg": "direct"}
        maps = "\n".join(f"map $uri ${name} {{ default {value}; }}" for name, value in variables.items())
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            port = reservation.getsockname()[1]
        cfg = work / "nginx.conf"
        paths = "\n".join(f"{module}_temp_path {work / module};"
                          for module in ("client_body", "proxy", "fastcgi", "uwsgi", "scgi"))
        cfg.write_text(f"""daemon off;
master_process off;
pid {work / 'nginx.pid'};
error_log stderr error;
events {{ worker_connections 64; }}
http {{
    {paths}
    include {kit / 'pbl4-access.conf'};
    {maps}
    {formatter}
    server {{ listen 127.0.0.1:{port}; access_log {journal} r48_access; return 204; }}
}}
""")
        proc = subprocess.Popen([binary, "-p", work, "-e", "stderr", "-c", cfg], stderr=subprocess.PIPE)
        agents = ["Mozilla/5.0", "Nuclei - test", "benignffufclient", None]
        try:
            for _ in range(100):
                if proc.poll() is not None:
                    raise RuntimeError(proc.stderr.read().decode())
                if journal.is_file():
                    break
                time.sleep(.02)
            for agent in agents:
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
                try:
                    conn.request("GET", "/catalog", headers={"User-Agent": agent} if agent else {})
                    assert conn.getresponse().status == 204
                finally:
                    conn.close()
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=5)
        raw = journal.read_text()
        rows = [json.loads(line) for line in raw.splitlines()]
        assert all(agent not in raw for agent in agents if agent)
        assert all("user_agent" not in row and row["observation_leg"] == "direct" for row in rows)
        assert [r["rule_signals"]["SCANNER_UA"] for r in rows] == [0, 1, 0, 0]
        assert len({r["request_id"] for r in rows}) == len(agents)
        return raw


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("nginx", type=Path)
    print(capture(parser.parse_args().nginx.resolve()), end="")
