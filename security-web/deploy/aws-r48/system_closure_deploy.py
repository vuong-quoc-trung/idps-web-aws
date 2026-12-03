"""Deploy the P05 evidence fix over the reviewed Post-TLS serving release."""

import argparse
import json
from pathlib import Path
import re
import subprocess
import time

from post_tls_deploy import check, digest, executable, https, put, run

BASE = Path("/opt/websentinel-v1/ab6e391/pbl4-security-demo")
BASE_SHA = "b3707b661616b86a90d79901d661f99301c79eaf0aec55d956a887e17796c96a"
DIST = Path("/opt/websentinel-v1/d7e236a/security/frontend/dist")
PREVIOUS_INDEX = "9b163fdf99a5095de803339703569cb6ccc9fad55a0a6c3dd1fc82b2c803d2f9"
DROP = Path("/etc/systemd/system/websentinel-r47-security.service.d/zzzzzzzzzzzzz-system-closure.conf")
TIMER = "websentinel-p05-closure-rollback"
SECURITY = "websentinel-r47-security.service"


def enforcement_ok():
    pid = run("systemctl", "show", "--value", "-p", "MainPID", SECURITY)
    config = set(Path("/proc", pid, "environ").read_bytes().split(b"\0"))
    return {b"AUTO_BLOCK=false", b"ENFORCEMENT_MODE=MANUAL",
            b"SURICATA_HTTP_PATH=/var/lib/websentinel-r48/sensor/http-observed.jsonl"} <= config


def rollback(backup, manual):
    if (backup / "accepted").exists() and not manual:
        return
    if not (backup / "rollback-required").exists():
        return
    put(DIST / "index.html", (backup / "index.html").read_bytes())
    DROP.unlink(missing_ok=True)
    run("systemctl", "daemon-reload")
    run("systemctl", "restart", SECURITY)
    if executable("security") != BASE or not enforcement_ok():
        raise RuntimeError("Rollback readback did not match the baseline")
    (backup / "rollback-required").unlink()
    print("ROLLBACK_VERIFIED", BASE)


def install(bundle, candidate):
    if not re.fullmatch(r"[0-9a-f]{40}", candidate):
        raise ValueError("Expected full candidate commit")
    if executable("security") != BASE or not enforcement_ok():
        raise RuntimeError("Unexpected serving version or Prevention state")
    check(BASE, BASE_SHA)
    check(DIST / "index.html", PREVIOUS_INDEX)
    if not Path("/var/backups/websentinel-post-tls/ab6e391/rollback.sh").is_file():
        raise RuntimeError("Predecessor rollback unavailable")
    manifest = json.loads((bundle / "bundle.json").read_text())
    artifacts = manifest["artifacts"]
    js = manifest["js"]
    if not re.fullmatch(r"index-[A-Za-z0-9_-]+\.js", js):
        raise ValueError("Unexpected JavaScript asset")
    if manifest["commit"] != candidate or set(artifacts) != {
        "security.zst", "index.html", js, "post_tls_deploy.py", "post_tls.py",
        "gateway.py", "system_closure_deploy.py",
    }:
        raise ValueError("Unexpected release manifest")
    for name, sha in artifacts.items():
        check(bundle / name, sha)
    backup = Path("/var/backups/websentinel-p05-closure") / candidate[:7]
    home = Path("/opt/websentinel-v1") / candidate[:7]
    if backup.exists() or home.exists() or DROP.exists():
        raise RuntimeError("Candidate has already been staged or installed")
    home.mkdir(mode=0o755)
    binary = home / "pbl4-security-demo"
    run("zstd", "-q", "-d", f"--patch-from={BASE}", str(bundle/"security.zst"), "-o", str(binary))
    check(binary, manifest["binary_sha256"])
    binary.chmod(0o755)
    backup.mkdir(mode=0o700, parents=True)
    put(backup/"index.html", (DIST/"index.html").read_bytes(), 0o600)
    for name in ("system_closure_deploy.py", "post_tls_deploy.py", "post_tls.py", "gateway.py"):
        put(backup/name, (bundle/name).read_bytes(), 0o600)
    launcher = f'#!/bin/sh\nexec /usr/bin/python3 -B {backup}/system_closure_deploy.py rollback {backup} "$@"\n'
    put(backup/"rollback.sh", launcher.encode(), 0o700)
    run("systemd-run", "--quiet", "--unit=" + TIMER, "--on-active=15m", str(backup/"rollback.sh"))
    (backup/"rollback-required").touch()
    try:
        asset = DIST/"assets"/js
        if asset.exists():
            check(asset, artifacts[js])
        else:
            put(asset, (bundle/js).read_bytes())
        put(DROP, f"[Service]\nExecStart=\nExecStart={binary}\n".encode())
        run("systemctl", "daemon-reload")
        run("systemctl", "restart", SECURITY)
        for _ in range(20):
            try:
                if executable("security") == binary and enforcement_ok():
                    if https("websentinal.duckdns.org") == "200" and https("student-dut.duckdns.org") == "200":
                        break
            except (OSError, subprocess.SubprocessError):
                pass
            time.sleep(.5)
        else:
            raise RuntimeError("Candidate did not become ready")
        put(DIST/"index.html", (bundle/"index.html").read_bytes())
        print("DEPLOYED", candidate, digest(binary), backup/"rollback.sh")
    except BaseException:
        rollback(backup, manual=True)
        raise


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("install", "rollback"))
    cli.add_argument("path", type=Path)
    cli.add_argument("argument", nargs="?", default="")
    args = cli.parse_args()
    if args.action == "install":
        install(args.path, args.argument)
    else:
        rollback(args.path, manual=args.argument == "manual")
