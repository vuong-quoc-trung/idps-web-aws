"""Roll out the reviewed Post-TLS profile on the existing AWS staging host."""

import argparse
import grp
import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import subprocess
import tempfile
import time

from post_tls import render_main, render_sensor, render_site, rules_without_ingress

UNIT_DIR = Path("/etc/systemd/system")
UNITS = {
    "sensor": "websentinel-r48-sensor.service",
    "correlator": "websentinel-r48-correlator.service",
    "security": "websentinel-r47-security.service",
}
KIT = Path("/opt/websentinel-r48/runtime")
CONFIG = Path("/etc/websentinel-r48")
STATE = Path("/var/lib/websentinel-r48/sensor")
SITE = Path("/etc/nginx/conf.d/websentinel-staging.conf")
NGINX = Path("/etc/nginx/nginx.conf")
DIST = Path("/opt/websentinel-v1/d7e236a/security/frontend/dist")
BASE = Path("/opt/websentinel-v1/094ab7b/pbl4-security-demo")
PUBLISHER = Path("/opt/websentinel-sensor-status/sensor_rule_receipt.py")
BASE_HASHES = {
    "nginx_main": "d7be180d12cb332090cf4a0e8de780bd30e7f59fd0ffa4ad42be0e70e6bc6348",
    "nginx_site": "c18ef755531d81e4fefc566a29860b4a7a7c66f5c1d8e2d7dba8266c4855abe1",
    "sensor_config": "4f2bef320d5f5662b47d92c86e6016c7249d1edb38a078cd5ee6ead7606a1e23",
    "ruleset": "799d8112a7f1a941cf69e7cdb90b1158b2195a9990e6e1e5e2004360bd046033",
    "security": "e3eda14d3bfc3a06e87071a10aec5b1669ec434eb46c4c1e6c51dbb08332c50f",
    "index": "8f17a6c733e998196adacdbfccf26c3b0721ddc4b6e8271e712c8a38bbbc5533",
}
FILES = {
    "nginx_main": NGINX,
    "nginx_site": SITE,
    "sensor_config": CONFIG / "suricata.yaml",
    "ruleset": KIT / "pbl4.rules",
    "rotation": CONFIG / "logrotate.conf",
    "publisher": PUBLISHER,
    "index": DIST / "index.html",
}
TIMER = "websentinel-post-tls-rollback"


def run(*argv, timeout=45):
    return subprocess.check_output(argv, stderr=subprocess.STDOUT, text=True, timeout=timeout).strip()


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(path, expected):
    if digest(path) != expected:
        raise RuntimeError(f"Checksum mismatch: {path}")


def put(path, contents, mode=0o644):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as staged:
        staged.write(contents)
        staged.flush()
        os.fchmod(staged.fileno(), mode)
        os.fsync(staged.fileno())
    os.replace(staged.name, path)


def dropin(unit):
    return UNIT_DIR / f"{UNITS[unit]}.d" / "zzzzzzzzzzz-post-tls.conf"


def executable(unit):
    pid = run("systemctl", "show", "--value", "-p", "MainPID", UNITS[unit])
    return Path("/proc", pid, "exe").resolve(strict=True)


def safety_preflight():
    pid = run("systemctl", "show", "--value", "-p", "MainPID", UNITS["security"])
    env = Path("/proc", pid, "environ").read_bytes().split(b"\0")
    if executable("security") != BASE or not {b"AUTO_BLOCK=false", b"ENFORCEMENT_MODE=MANUAL"} <= set(env):
        raise RuntimeError("Unexpected serving executable or Prevention profile")
    if run("runuser", "-u", "postgres", "--", "env", "PGOPTIONS=-c default_transaction_read_only=on",
           "psql", "-XAt", "ws_r47_security", "-c",
           "SELECT (SELECT count(*) FROM blocked_ips WHERE active AND (expires_at IS NULL OR expires_at>now())), "
           "(SELECT count(*) FROM firewall_actions WHERE status='PENDING');") != "0|0":
        raise RuntimeError("Active lease or pending job")
    sets = json.loads(run("nft", "-j", "list", "set", "inet", "ws_aws_prevention", "blocked_ips"))
    if any(entry.get("set", {}).get("elem") for entry in sets["nftables"]):
        raise RuntimeError("Kernel block entries are present")


def https(site, path="/"):
    return run("curl", "--noproxy", "*", "-fsS", "--max-time", "6", "-o", "/dev/null",
               "--resolve", f"{site}:443:127.0.0.1", "-w", "%{http_code}", f"https://{site}{path}")


def rollback(backup, manual):
    if (backup / "accepted").exists() and not manual:
        return
    if not (backup / "rollback-required").exists():
        return
    for label, path in FILES.items():
        saved = backup / label
        put(path, saved.read_bytes(), saved.stat().st_mode & 0o777)
    for unit in ("security", "correlator"):
        dropin(unit).unlink(missing_ok=True)
    (KIT / "post-tls-evidence.lua").unlink(missing_ok=True)
    run("nginx", "-t")
    run("systemctl", "daemon-reload")
    run("systemctl", "reload", "nginx")
    for unit in ("sensor", "correlator", "security"):
        run("systemctl", "restart", UNITS[unit])
    run("systemctl", "start", "websentinel-sensor-status.service")
    if executable("security") != BASE:
        raise RuntimeError("Rollback did not recover baseline")
    (backup / "rollback-required").unlink()
    print("ROLLBACK_VERIFIED", BASE)


def install(bundle, candidate):
    if not re.fullmatch(r"[0-9a-f]{40}", candidate):
        raise ValueError("Expected a full candidate commit")
    safety_preflight()
    for label, sha in BASE_HASHES.items():
        check(BASE if label == "security" else FILES[label], sha)
    candidate_dir = Path("/opt/websentinel-v1") / candidate[:7]
    backup = Path("/var/backups/websentinel-post-tls") / candidate[:7]
    if backup.exists() or any(dropin(unit).exists() for unit in ("security", "correlator")):
        raise RuntimeError("Candidate or drop-in already exists")
    if (KIT / "post-tls-evidence.lua").exists():
        raise RuntimeError("Unexpected existing Post-TLS logger")
    prior_corr = UNIT_DIR / f"{UNITS['correlator']}.d" / "99-p03-final.conf"
    [command] = re.findall(r"(?m)^ExecStart=(.+)$", prior_corr.read_text())
    old_corr = "/opt/websentinel-v1/003425e/correlator/correlate.py"
    if command.count(old_corr) != 1 or "--http-metadata" in command:
        raise RuntimeError("Unexpected Correlator baseline")
    command = command.replace(old_corr, str(candidate_dir / "correlator/correlate.py"))
    command += f" --http-metadata {STATE}/http-observed.jsonl"

    checksum = json.loads((bundle / "bundle.json").read_text())
    by_name = {path.name: path for path in bundle.iterdir() if path.is_file()}
    if checksum["commit"] != candidate or set(checksum["artifacts"]) != set(by_name) - {"bundle.json"}:
        raise RuntimeError("Incomplete artifact manifest")
    for name, sha in checksum["artifacts"].items():
        check(by_name[name], sha)
    site = render_site(SITE.read_text())
    main = render_main(NGINX.read_text())
    config = render_sensor(KIT, STATE)
    rules = rules_without_ingress(FILES["ruleset"].read_text())
    for label, content in (("nginx_main", main), ("nginx_site", site), ("sensor_config", config),
                           ("ruleset", rules)):
        if hashlib.sha256(content.encode()).hexdigest() != checksum["rendered"][label]:
            raise RuntimeError(f"Rendered configuration drift: {label}")

    # Preflight under a private mount namespace. nginx -t sees the candidate,
    # and the running master continues to consult the serving files.
    put(bundle / "main-candidate.conf", main.encode())
    put(bundle / "site-candidate.conf", site.encode())
    run("unshare", "--mount", "--propagation", "private", "sh", "-eu", "-c",
        'mount --bind "$1" "$2"; mount --bind "$3" "$4"; exec nginx -t',
        "sh", str(bundle / "main-candidate.conf"), str(NGINX), str(bundle / "site-candidate.conf"), str(SITE))
    (bundle / "sensor-check").mkdir()
    put(bundle / "sensor-check.yaml", render_sensor(bundle, bundle / "sensor-check").encode())
    put(bundle / "pbl4.rules", rules.encode())
    engine = run("env", "WS_SENSOR_GENERATION=" + "a"*32, "suricata",
                 "-T", "-c", str(bundle / "sensor-check.yaml"), "--af-packet", "--runmode", "workers")
    if "26 rules successfully loaded, 0 rules failed, 0 rules skipped" not in engine:
        raise RuntimeError("Unexpected sensor load result")

    candidate_dir.mkdir()
    (candidate_dir / "correlator").mkdir()
    for name in ("correlate.py", "correlation_store.py", "gateway.py"):
        put(candidate_dir / "correlator" / name, (bundle / name).read_bytes())
    binary = candidate_dir / "pbl4-security-demo"
    run("zstd", "-q", "-d", f"--patch-from={BASE}", str(bundle / "security.zst"), "-o", str(binary))
    check(binary, checksum["binary_sha256"])
    binary.chmod(0o755)
    backup.mkdir(mode=0o700, parents=True)
    for label, path in FILES.items():
        shutil.copy2(path, backup / label)
    for name in ("post_tls_deploy.py", "post_tls.py", "gateway.py"):
        put(backup / name, (bundle / name).read_bytes(), 0o600)
    launcher = f'#!/bin/sh\nexec /usr/bin/python3 -B {backup}/post_tls_deploy.py rollback {backup} "$@"\n'
    put(backup / "rollback.sh", launcher.encode(), 0o700)
    run("systemd-run", "--quiet", "--unit=" + TIMER, "--on-active=15m", str(backup / "rollback.sh"))
    (backup / "rollback-required").touch()
    try:
        new_log = STATE / "http-observed.jsonl"
        if not new_log.exists():
            sensor = pwd.getpwnam("ws-r48-sensor")
            fd = os.open(new_log, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o640)
            os.fchown(fd, sensor.pw_uid, grp.getgrnam("ws-r47-evidence").gr_gid)
            os.close(fd)
        rotation = FILES["rotation"].read_text()
        rotation = rotation.replace(f"{STATE}/eve.json ", f"{STATE}/eve.json {new_log} ", 1)
        put(FILES["rotation"], rotation.encode())
        put(KIT / "post-tls-evidence.lua", (bundle / "post-tls-evidence.lua").read_bytes())
        put(PUBLISHER, (bundle / "sensor_rule_receipt.py").read_bytes())
        put(FILES["sensor_config"], config.encode())
        put(FILES["ruleset"], rules.encode())
        put(dropin("correlator"), f"[Service]\nExecStart=\nExecStart={command}\n".encode())
        put(dropin("security"),
            (f"[Service]\nExecStart=\nExecStart={binary}\nEnvironment=SURICATA_HTTP_PATH={new_log}\n").encode())
        put(NGINX, main.encode())
        put(SITE, site.encode())
        run("nginx", "-t")
        run("systemctl", "daemon-reload")
        for unit in ("sensor", "correlator", "security"):
            run("systemctl", "restart", UNITS[unit])
        run("systemctl", "reload", "nginx")
        for _ in range(20):
            run("systemctl", "start", "websentinel-sensor-status.service")
            receipt = json.loads(Path("/run/websentinel-sensor-status/load.json").read_text())
            if receipt.get("status") == "LOADED" and receipt.get("loaded") == 26:
                break
            time.sleep(.5)
        else:
            raise RuntimeError("Fresh load receipt not available")
        if executable("security") != binary:
            raise RuntimeError("Candidate executable is not serving")
        for host in ("student-dut.duckdns.org", "websentinal.duckdns.org"):
            if https(host) != "200":
                raise RuntimeError(f"HTTPS smoke failed: {host}")
        js = checksum["js"]
        if not re.fullmatch(r"index-[A-Za-z0-9_-]+\.js", js):
            raise ValueError("Unexpected JavaScript asset")
        put(DIST / "assets" / js, (bundle / js).read_bytes())
        put(FILES["index"], (bundle / "index.html").read_bytes())
        print("DEPLOYED", candidate, receipt["loaded"], backup / "rollback.sh")
    except BaseException:
        rollback(backup, manual=True)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "rollback"))
    parser.add_argument("path", type=Path)
    parser.add_argument("argument", nargs="?", default="")
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.error("Requires the existing EC2 operator account")
    if args.action == "install":
        install(args.path, args.argument)
    else:
        rollback(args.path, manual=args.argument == "manual")
