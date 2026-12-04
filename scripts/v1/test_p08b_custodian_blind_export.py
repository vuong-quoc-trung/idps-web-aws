from pathlib import Path
import tempfile
import unittest

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from p08b_custodian_blind_export import export
from p08b_isolate_raw_development import IntakeError, Roster, path_sha


class BlindExportTest(unittest.TestCase):
    def test_mixed_chunks_publish_only_the_exact_allowlist(self):
        with tempfile.TemporaryDirectory() as folder:
            source, output = (Path(folder) / name for name in ("source.parquet", "isolated.parquet"))
            pq.write_table(pa.table({"method": ["GET"] * 6,
                                     "url": [f"/synthetic/benign/{i}" for i in range(6)],
                                     "protocol": ["HTTP/1.1"] * 6,
                                     "body": ["omitted-marker"] * 6}), source, row_group_size=3)
            roster = Roster(np.array([0, 2, 4]), np.array([0, 1, 3]), np.arange(3), np.zeros(3))
            manifest = export(source, path_sha(source), roster, output)
            result = pq.read_table(output)
            self.assertEqual(result.column_names, ["row_coord_id", "method", "url", "protocol"])
            self.assertEqual(result["row_coord_id"].to_pylist(), [0, 2, 4])
            self.assertEqual(result["url"].to_pylist(), ["/synthetic/benign/0", "/synthetic/benign/2", "/synthetic/benign/4"])
            self.assertEqual(output.stat().st_mode & 0o777, 0o600)
            self.assertEqual(manifest["excluded_rows_persisted"], 0)
            with self.assertRaises(IntakeError):
                export(source, "0" * 64, roster, Path(folder) / "rejected.parquet")
            self.assertFalse((Path(folder) / "rejected.parquet").exists())


if __name__ == "__main__":
    unittest.main()
