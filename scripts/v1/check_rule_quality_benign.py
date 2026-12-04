"""Run a deterministic benign HTTP panel as a PCAP, without network access."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import struct
import subprocess
import sys
import tempfile
from urllib.parse import urlencode

import yaml

ROOT = Path(__file__).resolve().parents[2]
DEPLOY = ROOT / "security-web/deploy/aws-r48"
sys.path.insert(0, str(DEPLOY))
from gateway import EGRESS, PORT, SOURCE
from post_tls import DIRECT, DIRECT_PORT, render_sensor, rules_without_ingress

packet = runpy.run_path(str(ROOT / "security-web/scripts/test-config-contracts.py"))["packet"]


def panel():
    faculty = json.dumps(
        {"shortCode": "CNTT", "name": "Khoa Công nghệ", "description": "Cơ sở dữ liệu", "active": True},
        ensure_ascii=False,
    ).encode()
    return [
        ("accented-search", "GET", "/api/students?" + urlencode({"search": "Cơ sở dữ liệu", "page": 2}), 200, "", b""),
        ("catalog-page", "GET", "/api/classes?page=2&size=20", 200, "", b""),
        ("academic-text", "GET", "/api/training-programs?" + urlencode({"search": "Select a course"}), 200, "", b""),
        ("profile-options", "GET", "/api/profile-options", 200, "", b""),
        ("auth-bootstrap", "GET", "/api/auth/csrf", 200, "", b""),
        ("authenticated-read", "GET", "/api/auth/me", 200, "", b""),
        ("logout", "POST", "/api/auth/logout", 204, "", b""),
        ("faculty-json", "POST", "/api/faculties", 201, "application/json", faculty),
        ("form-parser-control", "POST", "/catalog", 200, "application/x-www-form-urlencoded",
         urlencode({"topic": "Cơ sở dữ liệu"}).encode()),
        ("multipart-parser-control", "POST", "/catalog", 200, "multipart/form-data; boundary=benign",
         b'--benign\r\nContent-Disposition: form-data; name="title"\r\n\r\nCourse catalog\r\n--benign--\r\n'),
    ]


def make_capture(path, cases, signed_indices=(1, 4, 5, 6)):
    with path.open("wb") as stream:
        stream.write(struct.pack("<IHHIIII", 0xa1b2c3d4, 2, 4, 0, 0, 65535, 1))
        for index, (_, method, route, status, mime, body) in enumerate(cases):
            dst, port = (EGRESS, PORT) if index in signed_indices else (DIRECT, DIRECT_PORT)
            sport = 40000 + index
            headers = f"Content-Type: {mime}\r\n" if mime else ""
            request = (f"{method} {route} HTTP/1.1\r\nHost: localhost\r\nUser-Agent: Browser\r\n"
                       f"{headers}Content-Length: {len(body)}\r\n\r\n").encode() + body
            response = f"HTTP/1.1 {status} Result\r\nContent-Length: 0\r\n\r\n".encode()
            frames = [
                packet(SOURCE, dst, sport, port, 100, 0, 2),
                packet(dst, SOURCE, port, sport, 500, 101, 18),
                packet(SOURCE, dst, sport, port, 101, 501, 16),
                packet(SOURCE, dst, sport, port, 101, 501, 24, request),
                packet(dst, SOURCE, port, sport, 501, 101 + len(request), 24, response),
                packet(SOURCE, dst, sport, port, 101 + len(request), 501 + len(response), 17),
                packet(dst, SOURCE, port, sport, 501 + len(response), 102 + len(request), 17),
            ]
            for offset, frame in enumerate(frames):
                stream.write(struct.pack("<IIII", 1_800_000_000 + index, offset * 1000, len(frame), len(frame)))
                stream.write(frame)


def replay(binary, support, cases=None, signed_indices=(1, 4, 5, 6), require_alert_free=True):
    cases = panel() if cases is None else cases
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        pcap = work / "benign.pcap"
        make_capture(pcap, cases, signed_indices)
        rules = work / "pbl4.rules"
        rules.write_text(rules_without_ingress((ROOT / "security-web/suricata/pbl4.rules").read_text()))
        config = yaml.safe_load(render_sensor(work, work))
        config["classification-file"] = str(support / "classification.config")
        config["unix-command"] = {"enabled": False}
        config["outputs"] = [{"eve-log": {
            "enabled": True, "filename": "eve.json", "types": [{"http": {"extended": True}}, "alert"],
        }}]
        cfg = work / "suricata.yaml"
        cfg.write_text("%YAML 1.1\n---\n" + yaml.safe_dump(config))
        result = subprocess.run([binary, "-v", "--runmode", "single", "-c", cfg, "-r", pcap, "-l", work],
                                cwd=work, capture_output=True, text=True, check=True, timeout=30)
        assert "26 rules successfully loaded, 0 rules failed, 0 rules skipped" in result.stdout + result.stderr
        rows = [json.loads(line) for line in (work / "eve.json").read_text().splitlines()]
        expected = {40000 + index: (method, status) for index, (_, method, _, status, _, _) in enumerate(cases)}
        http = [row for row in rows if row["event_type"] == "http"]
        actual = {row["src_port"]: (row["http"]["http_method"], row["http"]["status"]) for row in http}
        assert len(http) == len(cases) and actual == expected, actual
        alerts = [row for row in rows if row["event_type"] == "alert"]
        if require_alert_free:
            assert not alerts, [row["alert"]["signature_id"] for row in alerts]
        result = {
            "rules_sha256": hashlib.sha256(rules.read_bytes()).hexdigest(),
            "pcap_sha256": hashlib.sha256(pcap.read_bytes()).hexdigest(),
            "http_transactions": len(http), "alerts": len(alerts),
            "cases": [case[0] for case in cases],
        }
        if not require_alert_free:
            indices = {
                next(port for port in (row.get("src_port"), row.get("dest_port")) if port in expected) - 40000
                for row in alerts
            }
            result["alerted_cases"] = sorted(cases[i][0] for i in indices)
        return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("suricata", type=Path)
    cli.add_argument("support", type=Path)
    args = cli.parse_args()
    print(json.dumps(replay(args.suricata.resolve(), args.support.resolve())))
