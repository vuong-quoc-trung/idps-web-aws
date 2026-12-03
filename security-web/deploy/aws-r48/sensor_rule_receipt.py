"""Publish only the rule load summary from the current systemd invocation."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

import yaml

UNIT = "websentinel-r48-sensor.service"
CONFIG = Path("/etc/websentinel-r48/suricata.yaml")
RULES = Path("/opt/websentinel-r48/runtime/pbl4.rules")
DEST = Path("/run/websentinel-sensor-status/load.json")


def read_command(*argv):
    return subprocess.check_output(argv, text=True, timeout=5, stderr=subprocess.DEVNULL)


def service():
    values = read_command("systemctl", "show", UNIT, "-p", "MainPID,InvocationID,ActiveState")
    fields = dict(row.split("=", 1) for row in values.splitlines())
    if fields["ActiveState"] != "active" or not re.fullmatch("[0-9a-f]{32}", fields["InvocationID"]):
        raise ValueError("sensor inactive")
    return int(fields["MainPID"]), fields["InvocationID"]


def capture():
    pid, invocation = service()
    argv = Path(f"/proc/{pid}/cmdline").read_bytes().decode().rstrip("\0").split("\0")
    if (argv[:3] != ["/usr/bin/suricata", "-c", str(CONFIG)] or
            argv[3:-2] != ["--af-packet", "--runmode", "workers"] or argv[-2] != "--set" or
            not re.fullmatch("sensor-name=ws-generation-[a-f0-9]{32}", argv[-1])):
        raise ValueError("unverified sensor arguments")
    files = [CONFIG, RULES]
    initial = [f.stat().st_ctime_ns for f in files]
    cfg_raw, raw = [f.read_bytes() for f in files]
    cfg = yaml.safe_load(cfg_raw)
    if (cfg.get("rule-files") != [RULES.name] or cfg.get("default-rule-path") != str(RULES.parent)
            or "include" in cfg):
        raise ValueError("unverified rule files")
    sids = []
    for line in raw.decode().splitlines():
        if line.strip() and not line.lstrip().startswith("#"):
            match = re.fullmatch(r"alert .+\bsid:(\d+);\s*rev:(\d+);\s*\)", line)
            if not match:
                raise ValueError("unrecognized definition")
            sids.append(int(match[1]))
    logs = read_command("journalctl", "--no-pager", "-q", "-o", "json", "-n", "2",
                        "_SYSTEMD_INVOCATION_ID=" + invocation, "_PID=" + str(pid),
                        "-g", "rules successfully loaded|[Rr]eload")
    records = [json.loads(line) for line in logs.splitlines()]
    if len(records) != 1:
        raise ValueError("missing or ambiguous load history")
    record = records[0]
    result = re.fullmatch(r"Info: detect: 1 rule files? processed\. (\d+) rules successfully loaded, 0 rules failed, 0 rules skipped", record["MESSAGE"])
    load_us = int(record["__REALTIME_TIMESTAMP"])
    if (not result or int(result[1]) != len(sids) or len(set(sids)) != len(sids)
            or not sids or any(n >= load_us * 1000 for n in initial)
            or initial != [f.stat().st_ctime_ns for f in files] or service() != (pid, invocation)):
        raise ValueError("load or identity mismatch")
    try:
        gateway = hashlib.sha256(Path("/etc/nginx/conf.d/websentinel-staging.conf").read_bytes()).hexdigest()
    except OSError:
        gateway = None
    main = Path("/etc/nginx/nginx.conf")
    return {"status": "LOADED", "reviewed_gateway_sha256": gateway,
            "nginx_main_sha256": hashlib.sha256(main.read_bytes()).hexdigest(),
            "invocation": invocation, "pid": pid, "loaded": len(sids), "active_sids": sorted(sids),
            "rules_sha256": hashlib.sha256(raw).hexdigest(),
            "config_sha256": hashlib.sha256(cfg_raw).hexdigest(), "loaded_at_us": load_us}


if __name__ == "__main__":
    try:
        receipt = capture()
    except (OSError, KeyError, ValueError, subprocess.SubprocessError, yaml.YAMLError):
        receipt = {"status": "UNVERIFIED"}
    receipt["sample_epoch"] = int(time.time())
    with tempfile.NamedTemporaryFile("w", dir=DEST.parent, delete=False) as staged:
        json.dump(receipt, staged)
        os.fchmod(staged.fileno(), 0o644)
    os.replace(staged.name, DEST)
