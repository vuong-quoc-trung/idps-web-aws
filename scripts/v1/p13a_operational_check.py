"""Read health and retention metadata on the WebSentinel EC2 host."""

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import stat
import subprocess
from datetime import datetime, timezone


UNITS = (
    "websentinel-r47-security", "websentinel-r47-scorer", "websentinel-r47-student", "websentinel-r48-correlator",
    "websentinel-r48-sensor", "websentinel-aws-prevention", "nginx", "postgresql@18-main",
)
FIELDS = "MainPID,ActiveState,Restart,NRestarts,ControlGroup,MemoryCurrent,MemoryPeak,MemoryHigh,MemoryMax,CPUQuotaPerSecUSec"
LIVE_DB = Path("/var/lib/websentinel-r47-scorer/private/receipts.db")


def run(*args):
    return subprocess.check_output(args, text=True, stderr=subprocess.DEVNULL, timeout=12).rstrip()


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def service(unit):
    values = dict(line.split("=", 1) for line in run("systemctl", "show", unit, "-p", FIELDS).splitlines())
    group = values.get("ControlGroup")
    files = ("cpu.max", "memory.max", "memory.high", "memory.events")
    if group:
        cgroup = Path("/sys/fs/cgroup" + group)
        values["controls"] = {name: (cgroup / name).read_text().strip() for name in files if (cgroup / name).is_file()}
    refs = run("systemctl", "show", unit, "--value", "-p", "FragmentPath", "-p", "DropInPaths").split()
    values["unit_hashes"] = [digest(path) for path in refs]
    return values


def collect(precut):
    services = {unit: service(unit) for unit in UNITS}
    pg = json.loads(run("runuser", "-u", "postgres", "--", "env", "PGOPTIONS=-c default_transaction_read_only=on",
                        "psql", "-XAtq", "-v", "ON_ERROR_STOP=1", "-d", "ws_r47_security", "-c",
                        "SELECT json_build_object('wal_level',current_setting('wal_level'),"
                        "'archive_mode',current_setting('archive_mode'),'max_wal_size',current_setting('max_wal_size'),"
                        "'autovacuum',current_setting('autovacuum'),'db_bytes',pg_database_size(current_database()));"))
    with sqlite3.connect(LIVE_DB.as_uri() + "?mode=ro", uri=True, timeout=2) as db:
        receipts = dict(zip(("rows", "vectors", "outbox"), db.execute("""
             SELECT (SELECT count(*) FROM receipts),
                    (SELECT count(*) FROM receipts WHERE json_type(data,'$.features') IS NOT NULL),
                    (SELECT count(*) FROM https_outbox)
        """).fetchone(), strict=True))
        receipts.update(journal=db.execute("PRAGMA journal_mode").fetchone()[0],
                        freelist=db.execute("PRAGMA freelist_count").fetchone()[0])
    logrotate = Path("/etc/logrotate.d")
    owned_rotation = Path("/etc/websentinel-r48/logrotate.conf")
    lifecycle = {"journald_disk_usage": run("journalctl", "--disk-usage"),
                 "persistent_journal": Path("/var/log/journal").is_dir(),
                 "logrotate_timer": run("systemctl", "show", "logrotate.timer", "--value", "-p", "ActiveState"),
                 "owned_rotation_timer": run("systemctl", "show", "websentinel-r48-rotate.timer", "--value", "-p", "ActiveState"),
                 "owned_rotation_config_sha256": digest(owned_rotation) if owned_rotation.is_file() else None,
                 "websentinel_logrotate_files": sorted(p.name for p in logrotate.glob("*websentinel*")),
                 "nginx_logrotate_config_present": (logrotate / "nginx").is_file(),
                 "root_disk_bytes": shutil.disk_usage("/")._asdict(), "postgres": pg, "sqlite": receipts}
    if precut:
        custody = json.loads((precut.parent / "custody.json").read_text())
        lifecycle["pre_cut"] = {"mode": oct(stat.S_IMODE(precut.stat().st_mode)),
                                "checksum_matches": digest(precut) == custody["snapshot_sha256"],
                                "expiry_due_utc": custody["expiry_due_utc"],
                                "on_root_volume": precut.stat().st_dev == Path("/").stat().st_dev}
    return {"read_utc": datetime.now(timezone.utc).isoformat(), "units": services, "lifecycle": lifecycle}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--precut", type=Path)
    args = parser.parse_args()
    print(json.dumps(collect(args.precut), indent=2))


if __name__ == "__main__":
    main()
