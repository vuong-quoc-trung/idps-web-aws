"""Validate a synthetic HTTP negative control offline with the candidate ruleset."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import tempfile

import yaml

ROOT = Path(__file__).resolve().parents[2]


def replay(binary, support):
    config = yaml.safe_load((ROOT / "security-web/config/suricata/suricata.yaml").read_text())
    config["classification-file"] = str(support / "classification.config")
    config["reference-config-file"] = str(support / "reference.config")
    config["threshold-file"] = str(support / "threshold.config")
    config["unix-command"] = {"enabled": False}
    config["detect"]["sgh-mpm-caching"] = False
    config["outputs"] = [{"eve-log": {"enabled": True, "filetype": "regular", "filename": "eve.json",
                                      "types": [{"http": {"extended": True}}, "alert", "flow"]}}]
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        cfg = work / "suricata.yaml"
        cfg.write_text("%YAML 1.1\n---\n" + yaml.safe_dump(config))
        rules = ROOT / "security-web/suricata/pbl4.rules"
        capture = ROOT / "release/v1/fixtures/benign-catalog.pcap"
        command = [binary, "--runmode", "single", "-v", "-c", cfg, "-S", rules, "-r", capture, "-l", work]
        run = subprocess.run(command, cwd=work, capture_output=True, text=True, check=True, timeout=45)
        log = run.stdout + run.stderr
        assert "27 rules successfully loaded, 0 rules failed, 0 rules skipped" in log
        events = [json.loads(line) for line in (work / "eve.json").read_text().splitlines()]
        counts = Counter(e["event_type"] for e in events)
        assert counts["http"] == counts["flow"] == 1 and counts["alert"] == 0, counts
        http = next(e for e in events if e["event_type"] == "http")
        flow = next(e for e in events if e["event_type"] == "flow")
        assert http["flow_id"] == flow["flow_id"] and flow["app_proto"] == "http"
        assert (http["http"]["http_method"], http["http"]["url"], http["http"]["status"]) == ("GET", "/catalog", 200)
        print(json.dumps(dict(loaded=27, failed=0, skipped=0, http=1, flow=1, alerts=0)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("suricata_config_dir", type=Path)
    args = parser.parse_args()
    replay(args.binary.resolve(), args.suricata_config_dir.resolve())
