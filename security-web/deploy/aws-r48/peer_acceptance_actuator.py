"""Ephemeral nftables actuator for the existing owner-controlled peer network namespace."""
import grp
import json
import os
from pathlib import Path
import pwd
import re
import signal
import socket
import struct
import subprocess
import sys
import time

ROOT = Path("/run/websentinel-peer-acceptance")
NS = "ws-c2-peer"
PEER = "10.254.63.2"
SERVER = "10.254.63.1"
TABLE = "ws_peer_acceptance"
SET = ("inet", TABLE, "lease")
API_GROUP = "/websentinelr47.slice/websentinel-r47-security.service"
RULES = f"""create table inet {TABLE}
add set inet {TABLE} lease {{ type ipv4_addr; flags timeout; size 1; }}
add chain inet {TABLE} output {{ type filter hook output priority filter; policy accept; }}
add rule inet {TABLE} output oifname "{NS}" ip saddr {PEER} ip daddr {SERVER} tcp dport 443 ip saddr @lease counter drop
"""


def run(*args, data=None):
    return subprocess.check_output(args, input=data, text=True, timeout=3)


def identity():
    actual = Path("/proc/self/ns/net").stat().st_ino
    scope = json.loads(Path("/run/websentinel-aws-prevention/scope.json").read_text())["identity"]
    if actual == scope[2] or actual != scope[3] or actual != Path("/run/netns", NS).stat().st_ino:
        raise ValueError("Peer network namespace required")
    links = [i for i in json.loads(run("ip", "-j", "-d", "-4", "addr", "show")) if i["ifname"] != "lo"]
    if len(links) != 1:
        raise ValueError("Unexpected peer interfaces")
    dev = links[0]
    if (dev["ifname"] != NS or dev["ifindex"] != scope[1] or dev["link_index"] != scope[0]
            or dev["linkinfo"]["info_kind"] != "veth"
            or [(a["local"], a["prefixlen"]) for a in dev["addr_info"] if a["family"] == "inet"] != [(PEER, 30)]
            or run("ip", "-4", "route", "show", "default").strip()
            or run("ip", "-6", "route", "show", "default").strip()):
        raise ValueError("Dedicated peer identity differs")


def active():
    rows = json.loads(run("nft", "-j", "list", "set", *SET))["nftables"]
    s, = (e["set"] for e in rows if "set" in e)
    items = s.get("elem", [])
    if any((v if isinstance(v, str) else v["elem"]["val"]) != PEER for v in items):
        raise ValueError("Unexpected kernel member")
    return bool(items)


def request(line, now):
    if line in (b"STATUS\n", b"UNBLOCK\n"):
        return line.strip().decode(), 0
    m = re.fullmatch(rb"BLOCK ([0-9]{13})\n", line)
    if not m:
        raise ValueError("Unknown operation")
    remaining = int(m[1]) - now
    if not 0 < remaining <= 900000:
        raise ValueError("Invalid absolute lease deadline")
    return "BLOCK", remaining


def serve():
    if os.geteuid() != 0 or ROOT.is_symlink() or ROOT.stat().st_uid != 0 or ROOT.stat().st_mode & 0o022:
        raise ValueError("Protected runtime directory required")
    identity()
    uid = pwd.getpwnam("ws-r47-security").pw_uid
    sock = ROOT / "peer.sock"
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    run("nft", "-f", "-", data=RULES)  # Exclusive creation; never adopt another table.
    try:
        with socket.socket(socket.AF_UNIX) as listener:
            listener.bind(str(sock))
            os.chown(sock, 0, grp.getgrnam("ws-r47-evidence").gr_gid)
            sock.chmod(0o660)
            listener.listen(4)
            while True:
                conn, _ = listener.accept()
                with conn:
                    try:
                        pid, user, _ = struct.unpack("3i", conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
                        if user != uid or Path(f"/proc/{pid}/cgroup").read_text().strip() != "0::"+API_GROUP:
                            continue
                        conn.settimeout(1)
                        with conn.makefile("rb") as reader:
                            line = reader.readline(40)
                            if reader.read(1):
                                continue
                        verb, ms = request(line, time.time_ns() // 1_000_000)
                        identity()
                        if verb == "BLOCK" and not active():
                            run("nft", "add", "element", *SET, "{", PEER, "timeout", f"{ms}ms", "}")
                        elif verb == "UNBLOCK" and active():
                            run("nft", "delete", "element", *SET, "{", PEER, "}")
                        conn.sendall(b"ACTIVE\n" if active() else b"CLEAR\n")
                    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
                        print("Peer operation refused or readback unavailable", flush=True)
    finally:
        sock.unlink(missing_ok=True)
        run("nft", "delete", "table", "inet", TABLE)


if __name__ == "__main__":
    serve()
