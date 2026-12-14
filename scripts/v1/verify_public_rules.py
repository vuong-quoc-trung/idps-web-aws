"""Linux-only isolated PostgreSQL, collector, worker and kernel lease test.

Run as an unprivileged user with DATABASE_URL pointing at a disposable SQLx
cluster via a local Unix socket. Pass the Rust unit test binary built using
cargo test --locked --features ai-v4 --bin pbl4-security-demo --no-run.
All traffic uses loopback inside a fresh user + mount + network namespace.
"""
from pathlib import Path
import json
import os
import socket
import subprocess
import sys
import threading
import time
from urllib.parse import urlparse, parse_qs
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[2]
NET = "/proc/self/ns/net"
TEST_IPS = [f"8.8.8.{n}" for n in range(11, 19)]
LOCAL = "127.0.0.1"
PORTS = (22, 80, 443)


def run(*args, **kwargs):
    return subprocess.run(args, check=True, **kwargs)


def isolated():
    # Refuse host networking, any route outside lo, or a shared mount namespace.
    if (os.geteuid() != 0 or os.readlink(NET) == os.environ["WS_PARENT_NS"]
            or os.readlink("/proc/self/ns/mnt") == os.environ["WS_PARENT_MNT"]
            or {name for _, name in socket.if_nameindex()} != {"lo"}
            or Path("/proc/self/uid_map").read_text().split() !=
            ["0", os.environ["WS_PARENT_UID"], "1"]):
        raise RuntimeError("Private namespaces required")
    run("mount", "-t", "tmpfs", "-o", "mode=0755", "tmpfs", "/run")
    run("ip", "link", "set", "lo", "up")
    os.umask(0o077)
    work = Path("/run/ws-matrix")
    work.mkdir()
    with (work / "sensors.json").open("wb") as output:
        run("unshare", "-U", "--map-user=33", "--map-group=33", sys.executable,
            Path(__file__).with_name("verify_rule_sensors.py"), stdout=output)
    sys.path.insert(0, str(ROOT / "security-web/deploy/aws-r48"))
    import scoped_actuator as actuator
    for address in TEST_IPS:
        run("ip", "addr", "add", address + "/32", "dev", "lo")
    public = dict(interface="lo", local=LOCAL, eip="8.8.4.6", gateway="127.0.0.2")
    actuator.nft("-f", "-", input=actuator.rules_for(public))
    # The private lab has no EC2 metadata, systemd cgroup or host veth.
    # Only those host-specific attestations are doubles in this process.
    actuator.identity = lambda: os.readlink(NET)
    actuator.public_profile = lambda: public
    scope = dict(identity=os.readlink(NET), public=public, table=actuator.fingerprint())
    actuator.RUNTIME.mkdir(mode=0o700)
    listener = socket.socket(socket.AF_UNIX)
    listener.bind(str(actuator.SOCKET))
    listener.listen()
    cgroup = Mock()
    cgroup.read_text.return_value = "0::/websentinelr47.slice/websentinel-r47-security.service"
    actuator.Path = lambda path: cgroup
    errors = []

    def serve():
        try:
            while True:
                with listener.accept()[0] as conn:
                    actuator.respond(conn, scope, 0)
        except Exception as exc:
            errors.append(exc)
            raise

    threading.Thread(target=serve, daemon=True).start()
    servers = {}
    for port in PORTS:
        sock = socket.socket()
        sock.bind((LOCAL, port))
        sock.listen()
        servers[port] = sock

    def verify(blocked):
        for address in TEST_IPS:
            for port in PORTS:
                with socket.socket() as sock:
                    sock.bind((address, 0))
                    sock.settimeout(.12)
                    try:
                        sock.connect((LOCAL, port))
                    except TimeoutError:
                        if not blocked or port == 22:
                            raise
                    else:
                        servers[port].accept()[0].close()
                        if blocked and port != 22:
                            raise RuntimeError("Expected kernel drop")
        print("verified TCP 22/80/443 for eight source fixtures, blocked =", blocked, flush=True)

    def test(mode, name):
        env = dict(os.environ, WS_TEST_NS=os.readlink(NET), WS_OPERATIONS_PROFILE="aws-staging",
                   ENFORCEMENT_MODE=mode, AUTO_BLOCK=str(mode == "AUTO").lower(),
                   WS_AWS_SCOPED_PREVENTION="1", WS_AWS_ADMIN_PEER_FROM_EDGE="1",
                   WS_AWS_MANUAL_PUBLIC_IPV4="1", WS_AWS_PEER_ACCEPTANCE="0",
                   AWS_MANUAL_WEB_EIP=public["eip"], PUBLIC_AUTO_BLOCK_ENABLED="true",
                   PUBLIC_AUTO_BLOCK_SINCE="2020-01-01T00:00:00Z", AUTO_BLOCK_TTL_SECS="300")
        cmd = [Path(sys.argv[1]).resolve(), "--ignored", "--exact",
               "rule_matrix_tests::" + name, "--nocapture"]
        proc = subprocess.Popen(cmd, env=env, cwd=ROOT / "security-web")
        if name == "public_matrix":
            until = time.monotonic() + 45
            while not (work / "ready").exists():
                if proc.poll() is not None or time.monotonic() > until:
                    proc.kill()
                    proc.wait()
                    raise RuntimeError("Matrix failed before creating leases")
                time.sleep(.05)
            return proc
        if proc.wait(timeout=60) or errors:
            raise RuntimeError(f"{mode} manual operation failed")

    verify(False)
    for mode in ("MANUAL", "AUTO"):
        test(mode, "manual_matrix")
    start = time.monotonic()
    proc = test("AUTO", "public_matrix")
    verify(True)
    while True:
        current = json.loads(actuator.nft("-j", "list", "set", *actuator.SET))
        entry, = [obj["set"] for obj in current["nftables"] if "set" in obj]
        elapsed = time.monotonic() - start
        if not entry.get("elem"):
            if elapsed < 298:
                raise RuntimeError("Early expiration")
            break
        if elapsed > 320:
            raise RuntimeError("Lease failed to expire")
        time.sleep(1)
    verify(False)
    if proc.wait(timeout=30) or errors:
        raise RuntimeError("Lease cleanup failed")
    print(f"Natural expiration verified after {elapsed:.1f}s, zero elements")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Expected the path to the compiled Rust unit-test executable")
    url = urlparse(os.environ["DATABASE_URL"])
    host, = parse_qs(url.query)["host"]
    if not host.startswith("/") or url.hostname not in (None, "localhost"):
        raise SystemExit("Use a disposable PostgreSQL Unix socket")
    if os.geteuid() != 0:
        os.environ.update(WS_PARENT_NS=os.readlink(NET), WS_PARENT_UID=str(os.getuid()),
                          WS_PARENT_MNT=os.readlink("/proc/self/ns/mnt"))
        os.execvp("unshare", ["unshare", "-Urnm", sys.executable, *sys.argv])
    isolated()
