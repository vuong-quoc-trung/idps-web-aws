"""Checkpoint regressions using synthetic scalar metadata and byte files only."""

import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

from p10_research_checkpoint import arm_checkpoint, exclusive_run, publish_json


class CheckpointTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.binding = {"arm": "HGB", "protocol_sha256": "a" * 64}

    def fitted(self):
        return b"fixture checkpoint", {"wall_time": np.float64(1.25)}

    def run_arm(self, fit=None, binding=None):
        return arm_checkpoint(
            self.root, "HGB", binding or self.binding,
            fit or self.fitted,
            lambda model, path: path.write_bytes(model),
            Path.read_bytes,
        )

    def test_numpy_scalars_round_trip_and_failed_json_is_unpublished(self):
        path = self.root / "result.json"
        publish_json(path, {"pass": np.bool_(True), "n": np.int64(3)})
        self.assertEqual(json.loads(path.read_bytes()), {"pass": True, "n": 3})
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        with self.assertRaises(ValueError):
            publish_json(self.root / "bad.json", {"bad": np.float64("nan")})
        self.assertFalse((self.root / "bad.json").exists())

    def test_two_runners_cannot_open_same_directory_concurrently(self):
        with exclusive_run(self.root):
            with self.assertRaises(BlockingIOError):
                with exclusive_run(self.root):
                    self.fail("a second runner acquired the active lock")

    def test_resume_reuses_attested_checkpoint_without_refit(self):
        self.run_arm()
        model, timing = self.run_arm(lambda: self.fail("resume refit a completed arm"))
        self.assertEqual(model, b"fixture checkpoint")
        self.assertEqual(timing, {"wall_time": 1.25})

    def test_refuses_retry_after_uncommitted_fit_attempt(self):
        def interrupt():
            raise RuntimeError("interrupted")
        with self.assertRaisesRegex(RuntimeError, "interrupted"):
            self.run_arm(interrupt)
        with self.assertRaisesRegex(ValueError, "Interrupted fit"):
            self.run_arm(lambda: self.fail("an interrupted attempt was repeated"))

    def test_resume_rejects_changed_binding_or_corrupt_checkpoint(self):
        self.run_arm()
        with self.assertRaisesRegex(ValueError, "binding"):
            self.run_arm(binding={"arm": "HGB", "protocol_sha256": "b" * 64})
        (self.root / "HGB.joblib").write_bytes(b"wrong bytes")
        with self.assertRaisesRegex(ValueError, "digest"):
            self.run_arm(lambda: self.fail("a corrupt checkpoint was refit"))


if __name__ == "__main__":
    unittest.main()
