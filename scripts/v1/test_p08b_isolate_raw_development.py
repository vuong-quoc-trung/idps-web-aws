"""Verify guarded raw intake with small, entirely benign Parquet fixtures."""
import argparse
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from p08b_isolate_raw_development import IntakeError, RAW_COLUMNS, Roster, SOURCE_REL, path_sha, run


class GuardTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / SOURCE_REL
        self.source.parent.mkdir(parents=True)
        self.args = argparse.Namespace(archive=self.root, numeric_development=None, evidence=self.root / "evidence.json",
                                       out=self.root / "output.parquet", custodian_file=None, custodian_sha256=None)
        self.table = pa.table({"method": ["GET"] * 6,
                               "url": [f"/catalog/item/{n}" for n in range(6)],
                               "protocol": ["HTTP/1.1"] * 6,
                               "headers": ["benign test marker"] * 6,
                               "body": [""] * 6})
        pq.write_table(self.table, self.source, row_group_size=3)

    def roster(self, coords, roles):
        return Roster(np.array(coords), np.array(roles), np.arange(len(coords)) + 10, np.zeros(len(coords), dtype=int))

    def start(self, roster):
        rights = {"revision": "synthetic", "train_sha256": path_sha(self.source), "permission_basis": "local fixture"}
        with patch("p08b_isolate_raw_development.load_roster", return_value=(roster, {}, rights)):
            return run(self.args)

    def test_mixed_source_blocks_before_any_arrow_payload_read(self):
        roster = self.roster([0, 1, 3, 4], [0, 4, 1, 4])
        with patch.object(pq.ParquetFile, "read_row_group", side_effect=AssertionError("payload accessor reached")):
            report = self.start(roster)
        self.assertEqual(report["state"], "BLOCKED_EXTERNAL_DATA")
        self.assertEqual(report["raw_request_values_decoded"], 0)
        self.assertEqual(report["source_layout"]["unsafe_required_rows"], 2)
        self.assertFalse(self.args.out.exists())

    def test_wholly_admitted_group_exports_only_allowed_columns(self):
        roster = self.roster([0, 1, 2, 4], [0, 1, 2, 4])
        call = pq.ParquetFile.read_row_group
        with patch.object(pq.ParquetFile, "read_row_group", autospec=True, side_effect=call) as scanner:
            report = self.start(roster)
        self.assertEqual(report["state"], "EXPORTED_CP1_ONLY")
        self.assertEqual(scanner.call_count, 1)
        self.assertEqual(scanner.call_args.args[1], 0)
        self.assertEqual(scanner.call_args.kwargs["columns"], list(RAW_COLUMNS))
        self.assertEqual(stat.S_IMODE(self.args.out.stat().st_mode), 0o600)
        self.assertEqual(report["output"]["sha256"], path_sha(self.args.out))
        table = pq.read_table(self.args.out)
        self.assertEqual(table.column_names, ["row_coord_id", "role", "component_id", "label", *RAW_COLUMNS])
        self.assertEqual(table.column("row_coord_id").to_pylist(), [0, 1, 2])

    def test_custodian_input_with_wrong_index_only_reads_coordinates(self):
        roster = self.roster([0, 2, 4], [0, 1, 4])
        self.args.custodian_file = self.root / "received.parquet"
        payload = self.table.select(RAW_COLUMNS).slice(0, 2).add_column(0, "row_coord_id", pa.array([0, 4]))
        pq.write_table(payload, self.args.custodian_file)
        self.args.custodian_file.chmod(0o600)
        self.args.custodian_sha256 = path_sha(self.args.custodian_file)
        call = pq.ParquetFile.read_row_group
        with patch.object(pq.ParquetFile, "read_row_group", autospec=True, side_effect=call) as scanner:
            with self.assertRaisesRegex(IntakeError, "ascending Development allowlist"):
                self.start(roster)
        self.assertEqual(scanner.call_count, 1)
        self.assertEqual(scanner.call_args.kwargs["columns"], ["row_coord_id"])
        self.assertFalse(self.args.out.exists())

    def test_correct_private_custodian_input_must_match_approved_digest(self):
        roster = self.roster([0, 2, 4], [0, 3, 4])
        self.args.custodian_file = self.root / "received.parquet"
        payload = self.table.take([0, 2]).select(RAW_COLUMNS).add_column(0, "row_coord_id", pa.array([0, 2]))
        pq.write_table(payload, self.args.custodian_file, row_group_size=1)
        self.args.custodian_file.chmod(0o600)
        self.args.custodian_sha256 = "0" * 64
        with patch.object(pq.ParquetFile, "read_row_group", side_effect=AssertionError("payload accessor reached")):
            with self.assertRaisesRegex(IntakeError, "checksum"):
                self.start(roster)
        self.args.custodian_sha256 = path_sha(self.args.custodian_file)
        report = self.start(roster)
        self.assertTrue(report["custodian_index_verified"])
        self.assertEqual(report["output"]["rows"], 2)
        self.assertEqual(pq.read_table(self.args.out).column("role").to_pylist(), ["TRAIN", "CAL_OP"])


if __name__ == "__main__":
    unittest.main()
