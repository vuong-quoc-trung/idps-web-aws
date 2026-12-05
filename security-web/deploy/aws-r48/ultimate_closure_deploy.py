"""Stage or roll back the investigation-only direct observation on the current EC2."""

import argparse
import json
from pathlib import Path
import re
import subprocess
import time

from post_tls_deploy import (
    CONFIG, DIST, KIT, SITE, UNITS, check, digest, executable, https, put, run,
)

BASE = Path("/opt/websentinel-v1/32193d3/pbl4-security-demo")
BASES = {
    BASE: "a657cffcd3fb24011c59c1931b30d6665b941c5c888edbdffa677ca1ebe6f221",
    SITE: "788cc24c59a4de9472f8fae7d3e949e34867c847728983813f77a4e8cb06e88c",
    KIT / "post-tls-evidence.lua": "4d16589e86fe0919fa7c7dde76c3d89daef1da983e09a8b3e16e5cc7e8e3b4b8",
    DIST / "index.html": "8df62a8e38ba1671f9af8e6efde01f14d410729b7bfaaa7b8b44a951a206ede0",
    KIT / "pbl4.rules": "1a175c4e932c2d21d848ecacc8b6fe7e2ef6faca48e5d880201952fe6d6edda2",
    CONFIG / "suricata.yaml": "fd129a1400609709773e5496ea563dd96580d6241fc583bd89679bae3f839ffa",
}
WITNESS = KIT / "direct-witness.js"
DROP = Path("/etc/systemd/system/websentinel-r47-security.service.d/zzzzzzzzzzzzzz-direct-investigation.conf")
TIMER = "websentinel-p05-direct-rollback"
RESTORE = (SITE, KIT / "post-tls-evidence.lua", DIST / "index.html")


def safety_readback():
    pid = run("systemctl", "show", "--value", "-p", "MainPID", UNITS["security"])
    env = set(Path("/proc", pid, "environ").read_bytes().split(b"\0"))
    if not {b"AUTO_BLOCK=false", b"ENFORCEMENT_MODE=MANUAL"} <= env:
        raise RuntimeError("Unexpected Prevention state")
    if run("runuser", "-u", "postgres", "--", "env", "PGOPTIONS=-c default_transaction_read_only=on",
           "psql", "-XAt", "ws_r47_security", "-c",
           "SELECT (SELECT count(*) FROM blocked_ips WHERE active AND (expires_at IS NULL OR expires_at>now())), "
           "(SELECT count(*) FROM firewall_actions WHERE status='PENDING');") != "0|0":
        raise RuntimeError("Active lease or pending job")
    details = json.loads(run("nft", "-j", "list", "set", "inet", "ws_aws_prevention", "blocked_ips"))
    if any(entry.get("set", {}).get("elem") for entry in details["nftables"]):
        raise RuntimeError("Kernel block entries are present")


def wait_ready(binary):
    for _ in range(25):
        try:
            if executable("security") == binary and all(
                https(host) == "200" for host in ("websentinal.duckdns.org", "student-dut.duckdns.org")
            ):
                safety_readback()
                return
        except (OSError, subprocess.SubprocessError):
            pass
        time.sleep(.5)
    raise RuntimeError("Release readiness check timed out")


def rollback(backup, manual):
    marker = backup / "rollback-required"
    if not marker.exists() or ((backup / "accepted").exists() and not manual):
        return
    for path in RESTORE:
        put(path, (backup / path.name).read_bytes())
    run("nginx", "-t")
    run("systemctl", "reload", "nginx")
    run("systemctl", "restart", UNITS["sensor"])
    DROP.unlink(missing_ok=True)
    run("systemctl", "daemon-reload")
    run("systemctl", "restart", UNITS["security"])
    wait_ready(BASE)
    for path, checksum in BASES.items():
        check(path, checksum)
    marker.unlink()
    print("ROLLBACK_VERIFIED", BASE)


def install(bundle, candidate):
    if not re.fullmatch(r"[0-9a-f]{40}", candidate) or executable("security") != BASE:
        raise RuntimeError("Expected a new full candidate and the reviewed predecessor")
    safety_readback()
    for path, checksum in BASES.items():
        check(path, checksum)
    if not Path("/var/backups/websentinel-p05-closure/32193d3/rollback.sh").is_file():
        raise RuntimeError("Predecessor rollback unavailable")
    attestation = json.loads((bundle / "bundle.json").read_text())
    assets = attestation["assets"]
    if not assets or not all(re.fullmatch(r"index-[A-Za-z0-9_-]+\.(?:js|css)", name) for name in assets):
        raise ValueError("Unexpected asset name")
    scripts = ("ultimate_closure_deploy.py", "post_tls_deploy.py", "post_tls.py", "gateway.py")
    expected = {*scripts, *assets, "security.zst", "index.html", "site.conf", WITNESS.name, RESTORE[1].name}
    if attestation["commit"] != candidate or set(attestation["artifacts"]) != expected:
        raise ValueError("Unexpected release manifest")
    for name, checksum in attestation["artifacts"].items():
        check(bundle / name, checksum)

    backup = Path("/var/backups/websentinel-p05-direct") / candidate[:7]
    home = Path("/opt/websentinel-v1") / candidate[:7]
    if backup.exists() or home.exists() or DROP.exists():
        raise RuntimeError("Candidate already exists")
    if WITNESS.exists():
        check(WITNESS, attestation["artifacts"][WITNESS.name])
    else:
        put(WITNESS, (bundle / WITNESS.name).read_bytes())
    run("unshare", "-m", "--propagation", "private", "sh", "-euc",
        'mount --bind "$1" "$2"; exec nginx -t', "sh", str(bundle / "site.conf"), str(SITE))
    engine = run("unshare", "-m", "--propagation", "private", "sh", "-euc",
        'mount --bind "$1" "$2"; WS_SENSOR_GENERATION=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa '
        'exec suricata -T -c "$3" --af-packet --runmode workers',
        "sh", str(bundle / RESTORE[1].name), str(RESTORE[1]), str(CONFIG / "suricata.yaml"))
    if "26 rules successfully loaded, 0 rules failed, 0 rules skipped" not in engine:
        raise RuntimeError("Candidate sensor config did not validate against the pinned ruleset")

    home.mkdir(mode=0o755)
    binary = home / BASE.name
    run("zstd", "-q", "-d", f"--patch-from={BASE}", str(bundle / "security.zst"), "-o", str(binary))
    check(binary, attestation["binary_sha256"])
    binary.chmod(0o755)
    backup.mkdir(mode=0o700, parents=True)
    for path in RESTORE:
        put(backup / path.name, path.read_bytes(), 0o600)
    for name in scripts:
        put(backup / name, (bundle / name).read_bytes(), 0o600)
    launcher = f'#!/bin/sh\nexec /usr/bin/python3 -B {backup}/ultimate_closure_deploy.py rollback {backup} "$@"\n'
    put(backup / "rollback.sh", launcher.encode(), 0o700)
    run("systemd-run", "--quiet", "--unit=" + TIMER, "--on-active=20m", str(backup / "rollback.sh"))
    (backup / "rollback-required").touch()
    try:
        put(DROP, f"[Service]\nExecStart=\nExecStart={binary}\n".encode())
        run("systemctl", "daemon-reload")
        run("systemctl", "restart", UNITS["security"])
        wait_ready(binary)
        put(RESTORE[1], (bundle / RESTORE[1].name).read_bytes())
        run("systemctl", "restart", UNITS["sensor"])
        run("systemctl", "is-active", UNITS["sensor"])
        put(SITE, (bundle / "site.conf").read_bytes())
        run("nginx", "-t")
        run("systemctl", "reload", "nginx")
        for name in assets:
            path = DIST / "assets" / name
            if path.exists():
                check(path, attestation["artifacts"][name])
            else:
                put(path, (bundle / name).read_bytes())
        put(DIST / "index.html", (bundle / "index.html").read_bytes())
        run("systemctl", "start", "websentinel-sensor-status.service")
        wait_ready(binary)
        print("DEPLOYED", candidate, digest(binary), backup / "rollback.sh")
    except BaseException:
        rollback(backup, manual=True)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "rollback"))
    parser.add_argument("path", type=Path)
    parser.add_argument("argument", nargs="?", default="")
    args = parser.parse_args()
    if args.action == "install":
        install(args.path, args.argument)
    else:
        rollback(args.path, args.argument == "manual")
