"""Verify readiness and watchdog notification ordering with real Unix datagrams."""
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest


PROFILE = Path(__file__).with_name("cloud_profile.py")
SUPERVISOR = """
import runpy, sys
from pathlib import Path
profile = runpy.run_path(sys.argv[1])
raise SystemExit(profile["supervise_worker"](
    [sys.executable, "-c", sys.argv[2]], Path.cwd(), lambda pid: None, True,
))
"""
RECEIVER = """
import os, sys, time
assert "NOTIFY_SOCKET" not in os.environ
assert "WATCHDOG_USEC" not in os.environ
with os.fdopen(int(sys.argv[-1]), "wb") as ready:
    ready.write(b"1")
time.sleep(30)
"""


class SupervisorTests(unittest.TestCase):
    def start(self, receiver, root, notify_socket):
        return subprocess.Popen(
            [sys.executable, "-c", SUPERVISOR, str(PROFILE), receiver],
            cwd=root, env=dict(os.environ, NOTIFY_SOCKET=str(notify_socket), WATCHDOG_USEC="3000000"),
        )

    def test_ready_and_repeated_heartbeat_from_supervisor(self):
        with tempfile.TemporaryDirectory() as root, socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as bus:
            path = Path(root) / "notify"
            bus.bind(str(path))
            bus.settimeout(2)
            process = self.start(RECEIVER, root, path)
            try:
                self.assertEqual(bus.recv(100), b"READY=1")
                gaps = []
                previous = time.monotonic()
                for _ in range(7):
                    self.assertEqual(bus.recv(100), b"WATCHDOG=1")
                    now = time.monotonic()
                    gaps.append(now - previous)
                    previous = now
                self.assertLess(max(gaps), 1.5)
                self.assertIsNone(process.poll())
            finally:
                process.send_signal(signal.SIGTERM)
                self.assertEqual(process.wait(timeout=5), 0)

    def test_worker_exit_does_not_publish_readiness_or_heartbeat(self):
        with tempfile.TemporaryDirectory() as root, socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as bus:
            path = Path(root) / "notify"
            bus.bind(str(path))
            bus.setblocking(False)
            process = self.start("raise SystemExit(7)", root, path)
            self.assertNotEqual(process.wait(timeout=4), 0)
            with self.assertRaises(BlockingIOError):
                bus.recv(100)


if __name__ == "__main__":
    unittest.main()
