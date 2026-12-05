"""Replay three synthetic, offline HTTP metadata cases against the repository rules."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile

import yaml

ROOT = Path(__file__).resolve().parents[2]
CASES = [
    ("http-agent-marker", "GET", [(1000007, 3)]),
    ("http-method-metadata", "PROPFIND", [(1000018, 2)]),
    ("http-metadata-control", "GET", []),
]


def replay(binary, support):
    config = yaml.safe_load((ROOT / "security-web/config/suricata/suricata.yaml").read_text())
    for option, filename in [("classification-file", "classification.config"),
                             ("reference-config-file", "reference.config"),
                             ("threshold-file", "threshold.config")]:
        config[option] = str(support / filename)
    config["unix-command"] = {"enabled": False}
    config["detect"]["sgh-mpm-caching"] = False
    config["outputs"] = [{"eve-log": {"enabled": True, "filename": "eve.json",
                                      "types": [{"http": {"extended": True}}, "alert", "flow"]}}]
    results = {}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        cfg = root / "suricata.yaml"
        cfg.write_text("%YAML 1.1\n---\n" + yaml.safe_dump(config))
        for case, method, expected in CASES:
            directory = root / case
            directory.mkdir()
            capture = ROOT / "release/v1/fixtures" / (case + ".pcap")
            subprocess.run([binary, "--runmode", "single", "-c", cfg, "-S",
                            ROOT / "security-web/suricata/pbl4.rules", "-r", capture, "-l", directory],
                           cwd=directory, check=True, capture_output=True, timeout=45)
            rows = [json.loads(line) for line in (directory / "eve.json").read_text().splitlines()]
            http, = [row for row in rows if row["event_type"] == "http"]
            assert http["http"]["http_method"] == method and http["http"]["status"] == 200
            alerts = [row for row in rows if row["event_type"] == "alert"]
            actual = [(row["alert"]["signature_id"], row["alert"]["severity"]) for row in alerts]
            assert actual == expected, (case, actual)
            assert all((row["flow_id"], row["tx_id"]) == (http["flow_id"], http["tx_id"])
                       for row in alerts)
            results[case] = {"http": 1, "method": method, "alerts": actual}
            if alerts:
                yield case, alerts[0]
    print(json.dumps(results))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("binary", type=Path)
    cli.add_argument("support", type=Path)
    cli.add_argument("--synthetic-eve", type=Path, help="Write offline alert records for ingestion regression")
    args = cli.parse_args()
    records = [json.dumps(row) for _, row in replay(args.binary.resolve(), args.support.resolve())]
    if args.synthetic_eve:
        args.synthetic_eve.write_text("\n".join(records) + "\n")
