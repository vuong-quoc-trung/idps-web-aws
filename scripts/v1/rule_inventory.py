"""Build or verify internal registry metadata from the integrated detector definitions."""
import argparse
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2] / "security-web"
OUT = ROOT / "config/rule-inventory-v1.json"


def source(name):
    return (ROOT / name).read_text()


def registry():
    main = source("src/main.rs")
    families = main.split("for (code, name, category, severity) in [",1)[1].split("] {",1)[0]
    edge = re.findall(r'\(\s*"([A-Z_]+)"', families)
    behavior = source("src/nginx_detection.rs").split("pub fn",1)[0]
    proxy = re.findall(r'\(\s*"([A-Z_]+)"', behavior)
    app = re.findall(r'code: "(APP-\d+)"',source("src/application_detection.rs"))
    sensor = {}
    for line in source("suricata/pbl4.rules").splitlines():
        if not line.startswith("alert "):
            continue
        sid = re.search(r'\bsid:\s*(\d+)', line)[1]
        assert sid not in sensor
        sensor[sid] = (re.search(r'\brev:\s*(\d+)', line)[1],line.split()[1])
    catalog = re.findall(r'\bsid: (\d+),', main.split("fn suricata_rule_catalog",1)[1].split("#[cfg(test)]",1)[0])
    assert sorted(catalog)==sorted(sensor) and len(sensor)==27
    assert len(set(edge+proxy))==13 and len(set(app))==19
    groups = {
        "network": ["suricata/pbl4.rules"],
        "edge": ["src/detection.rs","src/ingest.rs","src/events.rs","nginx/pbl4-access.conf","deploy/aws-r48/gateway.py"],
        "proxy": ["src/nginx_detection.rs"],
        "application": ["src/application_detection.rs","src/security_detection.rs"],
    }
    def revision(files):
        return hashlib.sha256(b"".join(hashlib.sha256((ROOT/p).read_bytes()).digest() for p in files)).hexdigest()
    records = []
    for sid,(rev,proto) in sorted(sensor.items()):
        records.append(dict(source="SURICATA",code="SID "+sid,revision=rev,implementation="network",scope="HTTP_TRANSACTION" if proto=="http" else "NETWORK_PACKET_OR_FLOW"))
    for codes,group,owner,scope in ((edge,"edge","NGINX","EDGE_METADATA"),(proxy,"proxy","NGINX","PROXY_BEHAVIOR"),(app,"application","STUDENT_AUDIT","APPLICATION_AUDIT")):
        for code in codes:
            records.append(dict(source=owner,code=code,revision=revision(groups[group]),implementation=group,scope=scope))
    requirements = {
        "NETWORK_PACKET_OR_FLOW": "network observation on a configured interface",
        "HTTP_TRANSACTION": "parsed sensor HTTP transaction",
        "EDGE_METADATA": "per-request edge detection metadata",
        "PROXY_BEHAVIOR": "typed proxy event and applicable counter scope",
        "APPLICATION_AUDIT": "application audit identity and business outcome",
    }
    for entry in records:
        entry["requires"] = requirements[entry["scope"]]
        if entry["code"] == "SID 1000001":
            entry["post_tls_status"] = "DISABLED_BY_POST_TLS_ARCHITECTURE"
        elif entry["code"]=="SCANNER_UA":
            entry["requires"]="permitted user-agent observation or trusted edge classification"
        elif entry["code"]=="AUTH_BRUTE_FORCE":
            entry["requires"]="authentication outcome and request identity"
        elif entry["source"]=="STUDENT_AUDIT" and entry["code"] >= "APP-1011":
            entry["requires"]="server-issued security reason and identity where applicable"
    return dict(schema_version="registry-1",provenance=groups,records=records)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write",action="store_true")
    if parser.parse_args().write:
        OUT.write_text(json.dumps(registry(),indent=2)+"\n")
    elif registry()!=json.loads(OUT.read_text()):
        raise SystemExit("Rule inventory drift")
