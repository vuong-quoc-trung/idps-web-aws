"""Produce a private, coordinate-filtered WAF Development export under custody."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import stat
import tempfile

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from p08b_isolate_raw_development import (
    INDEX, RAW_COLUMNS, SOURCE_REL, IntakeError, load_roster, parquet_source,
    path_sha, preisolated_index, private_path,
)


def export(source, expected_sha, required, output):
    private_path(output)
    if stat.S_IMODE(output.parent.stat().st_mode) != 0o700 or output.exists():
        raise IntakeError("Expected a private mode-0700 directory and a new output")
    coordinates = required.coordinates
    if not len(coordinates) or np.any(coordinates < 0) or np.any(np.diff(coordinates) <= 0) or np.any(required.roles >= 4):
        raise IntakeError("Invalid Development allowlist")
    schema = pa.schema([(INDEX, pa.int64()), *((name, pa.string()) for name in RAW_COLUMNS)])
    with os.fdopen(os.open(source, os.O_RDONLY | os.O_NOFOLLOW), "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode) or file_digest(stream, "sha256").hexdigest() != expected_sha:
            raise IntakeError("Source does not match the approved archive checksum")
        stream.seek(0)
        parquet = parquet_source(stream)
        if coordinates[-1] >= parquet.metadata.num_rows:
            raise IntakeError("Development coordinate is outside source")
        with tempfile.NamedTemporaryFile(dir=output.parent, prefix=".blind-", suffix=".parquet") as tmp:
            staged = Path(tmp.name)
            offset = 0
            with pq.ParquetWriter(staged, schema, compression="zstd", write_statistics=False) as writer:
                for group in range(parquet.num_row_groups):
                    end = offset + parquet.metadata.row_group(group).num_rows
                    lo, hi = np.searchsorted(coordinates, [offset, end])
                    if hi > lo:
                        chunk = parquet.read_row_group(group, columns=list(RAW_COLUMNS), use_threads=False)
                        filtered = chunk.take(pa.array(coordinates[lo:hi] - offset))
                        del chunk
                        # Filter before scalar access, diagnostics, or any persistent write.
                        writer.write_table(filtered.add_column(0, INDEX, pa.array(coordinates[lo:hi], type=pa.int64())))
                        del filtered
                    offset = end
            with staged.open("rb") as index:
                preisolated_index(parquet_source(index), required)
            checksum = path_sha(staged)
            os.link(staged, output)
    return {"sha256": checksum, "rows": len(coordinates), "mode": "0600",
            "excluded_rows_persisted": 0, "excluded_rows_evaluated": 0,
            "custody_mode": "AUTHORIZED_ARROW_DECODE_AND_COORDINATE_TAKE_IN_RAM"}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("archive", type=Path)
    cli.add_argument("numeric_development", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    try:
        roster, _, rights = load_roster(args.archive, args.numeric_development)
        result = export(args.archive / SOURCE_REL, rights["train_sha256"], roster.select(roster.roles < 4), args.output)
    except (IntakeError, OSError, ValueError, TypeError, KeyError, OverflowError):
        cli.exit(2, "Blind custody export failed a source, schema or coordinate check. No row content reported.\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
