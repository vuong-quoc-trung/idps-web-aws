"""Collect only safe classification fields from existing isolated sensor fixtures."""
import argparse
import hashlib
import json
import sys
import socket
from pathlib import Path
import runpy
import tempfile
import subprocess
import unittest
from unittest.mock import patch

from rule_inventory import ROOT, registry, OUT
from check_rule_quality_benign import panel, rules_without_ingress
from gateway import observed_label


def offline_score(model):
    import numpy as np
    import onnxruntime as ort

    contract = ROOT.parent / "ai-training/contracts/https-model-vnext-v4"
    sys.path.insert(0, str(contract))
    from projector_v4 import project

    lock = json.loads((contract / "release-lock.json").read_text())
    if (hashlib.sha256(model.read_bytes()).hexdigest() != lock["sha256"]
            or lock["operator"] != ">" or lock["enforcement_allowed"]):
        raise RuntimeError("Unexpected V4 release or policy")
    session = ort.InferenceSession(str(model), providers=["CPUExecutionProvider"])

    def classify(method, target):
        status, vector = project(method, target)
        if status != "SCORED" or vector.shape != (116,):
            raise RuntimeError("Expected a valid V4 input")
        score = session.run(["score"], {"input": vector[None, :]})[0].item()
        if not np.isfinite(score):
            raise RuntimeError("Invalid score")
        return score > lock["threshold"]

    return classify


def collect(model=None):
    if {name for _, name in socket.if_nameindex()} != {"lo"}:
        raise RuntimeError("Run in a private loopback-only network namespace")
    if registry() != json.loads(OUT.read_text()):
        raise RuntimeError("Rule inventory drift")
    base = runpy.run_path(str(ROOT / "scripts/test-config-contracts.py"))
    extended = runpy.run_path(str(ROOT / "scripts/test-extended-rules.py"))
    classify = offline_score(model) if model else None
    controls = []
    sensors = {}
    loaded = {}
    routes = set()
    flags = {}
    run = subprocess.run

    class ProductionMaps(base["EdgeConfigTests"]):
        @classmethod
        def config_snippet(cls):
            servers = super().config_snippet().split("upstream student_api {", 1)[1]
            return ((ROOT / "nginx/pbl4-access.conf").read_text() +
                    "\nupstream student_api {" + servers.replace("idps_json", "pbl4_ai_access"))

        def request(self, *args, **kwargs):
            answer = super().request(*args, **kwargs)
            row = answer[2]["rule_signals"]
            if classify:
                hit = classify(kwargs.get("method", "GET"), args[0])
                if self._testMethodName == "test_business_panel":
                    self.assertFalse(hit)
                else:
                    controls.append(hit)
            for name, value in row.items():
                if value and sum(row.values()) == 1:
                    flags[name] = row
                    routes.add((name, bool(observed_label('GET', args[0]))))
            return answer

        def test_business_panel(self):
            for label, method, target, _, mime, body in panel():
                headers = {"Content-Type": mime} if mime else {}
                event = self.request(target, method=method, headers=headers, body=body)[2]
                self.assertFalse(any(event["rule_signals"].values()), label)

    def capture(args, **kwargs):
        result = run(args, **kwargs)
        if "-r" in args and "-l" in args and Path(args[0]).name == "suricata":
            # Run each unmodified capture again with the same 26 signatures
            # as the deployed Post-TLS file. These are sensor-level checks,
            # independent of reachability through a public HTTP gateway.
            with tempfile.TemporaryDirectory() as temp:
                profile = Path(temp) / "post-tls.rules"
                profile.write_text(rules_without_ingress((ROOT / "suricata/pbl4.rules").read_text()))
                replay = list(args)
                replay[replay.index("-S") + 1] = str(profile)
                replay[replay.index("-l") + 1] = temp
                run(replay, **kwargs).check_returncode()
                for line in (Path(temp) / "eve.json").read_text().splitlines():
                    row = json.loads(line)
                    if row.get("event_type") == "alert":
                        hit = row["alert"]
                        loaded[str(hit["signature_id"])] = hit["rev"]
            eve = Path(args[args.index("-l") + 1]) / "eve.json"
            for line in eve.read_text().splitlines():
                row = json.loads(line)
                if row.get("event_type") != "alert":
                    continue
                alert = row["alert"]
                sid = str(alert["signature_id"])
                sensors.setdefault(sid, {key: alert[key] for key in (
                    "signature_id", "rev", "signature", "severity", "category")})
        return result

    suite = unittest.TestSuite([ProductionMaps("test_rule_signals_survive_query_redaction")])
    suite.addTest(ProductionMaps("test_business_panel"))
    for cls in (base["SensorRuleTests"], extended["ExtendedRuleTests"]):
        suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(cls))
    with patch.object(subprocess, "run", capture):
        result = unittest.TextTestRunner().run(suite)
    if result.skipped or not result.wasSuccessful():
        raise RuntimeError("Incomplete sensor fixtures")
    expected = {r["code"][4:]: int(r["revision"]) for r in registry()["records"]
                if r["source"] == "SURICATA"}
    if expected != {sid: a["rev"] for sid, a in sensors.items()}:
        raise RuntimeError(f"Check SID revisions and missing SIDs {expected.keys() - sensors.keys()}")
    if set(flags) != {"SQLI", "COMMAND_INJECTION", "PATH_TRAVERSAL", "XSS"}:
        raise RuntimeError("Incomplete NGINX classification")
    del expected["1000001"]
    if loaded != expected:
        raise RuntimeError(f"Post-TLS SID drift {expected.keys() ^ loaded.keys()}")
    if routes != {(key, False) for key in flags}:
        raise RuntimeError("Unexpected route classification of offline controls")
    report = {"flags": flags, "sensors": sensors, "post_tls": loaded}
    if classify:
        if not any(controls):
            raise RuntimeError("No above-threshold advisory control")
        report["v4"] = {"scored_controls": len(controls), "above_threshold": sum(controls),
                        "benign": len(panel()), "false_alerts": 0}
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, help="Private copy of the locked V4 ONNX asset")
    print(json.dumps(collect(parser.parse_args().model), sort_keys=True))
