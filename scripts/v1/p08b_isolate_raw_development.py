"""Isolate pinned WAF development rows with a whole-row-group, fail-closed guard."""
import argparse
from dataclasses import dataclass
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import stat
import tempfile

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[2]
ROLES = ("TRAIN", "VALIDATION", "CAL_FIT", "CAL_OP", "EXPOSED_HOLDOUT")
RAW_COLUMNS = ("method", "url", "protocol")
INDEX = "row_coord_id"
SOURCE_REL = "autonomous_research_20261104/waf_v2/train.parquet"


class IntakeError(Exception):
    """A fixed diagnostic with no input values."""


@dataclass(frozen=True)
class Roster:
    coordinates: np.ndarray
    roles: np.ndarray
    groups: np.ndarray
    labels: np.ndarray

    def select(self, key):
        return Roster(*(array[key] for array in (self.coordinates, self.roles, self.groups, self.labels)))

    def sorted(self):
        return self.select(np.argsort(self.coordinates))


def read(path):
    return json.loads(path.read_text())


def path_sha(path):
    with path.open("rb") as file:
        return file_digest(file, "sha256").hexdigest()


def check_sha(path, expected):
    if path_sha(path) != expected:
        raise IntakeError("A frozen lineage or development checksum does not match")


def buckets(groups, salt, modulus):
    keys, inverse = np.unique(groups, return_inverse=True)
    values = [int.from_bytes(sha256(f"{salt}:{key}".encode()).digest()[:8], "big") % modulus for key in keys]
    return np.asarray(values)[inverse]


def load_roster(archive, numeric_dev):
    """Load only coordinate, parent, group and label metadata from the pinned files."""
    history = read(ROOT / "release/v1/p06-rca-evidence.json")["historical_reproduction"]
    p07 = read(ROOT / "release/v1/p07-dataset-manifest.json")["artifacts"]["publisher_dev"]
    sources = read(ROOT / "ai-training/contracts/development-bulk-v1/r25-sources.json")["sources"]
    rights = next(source for source in sources if source["name"] == "WAF Data v2")
    original = history["original_waf_sources"]
    if rights["train_sha256"] != original["waf_train_sha256"] or "MIT" not in rights["permission_basis"]:
        raise IntakeError("R25 rights ledger and source digest do not match")
    r19 = archive / "t09-r19-waf-vhrrfJw8/waf-r19.npz"
    r26 = archive / "t09-r26-acceleration-zfyPqyt3/data-v2/waf-r26.npz"
    cells = archive / "t09-r24-readiness-msurbJkS/publisher-r24-uri100.npz"
    for path, pin in ((r19, original["r19_npz_sha256"]), (r26, history["cohort_checksums"]["waf_lineage_sha256"]),
                      (cells, history["cohort_checksums"]["waf_cells_sha256"]), (numeric_dev, p07["sha256"])):
        check_sha(path, pin)
    with np.load(r19, allow_pickle=False) as data:
        coord = np.r_[data["fit_row"], data["tuning_row"]]
        labels = np.r_[data["fit_label"], data["tuning_label"]]
        parents = np.r_[data["fit_index"], data["tuning_index"]]
        groups = data["component"][parents]
        nfit = len(data["fit_row"])
    with np.load(r26, allow_pickle=False) as data:
        for key, expected in (("coordinates", coord), ("y", labels), ("parent", parents), ("component", groups)):
            if not np.array_equal(data[key], expected):
                raise IntakeError("Pinned R19 and R26 coordinates disagree")
    with np.load(cells, allow_pickle=False) as data:
        tune_groups = data["tune_groups"]
        if not np.array_equal(labels[nfit:], data["tune_y"]):
            raise IntakeError("Frozen tuning labels disagree")
    roles = np.empty(len(coord), dtype=np.uint8)
    roles[:nfit] = np.where(buckets(groups[:nfit], "r36-holdout", 10) == 0, 4, 0)
    roles[nfit:] = np.maximum(1, buckets(tune_groups, "r36-select", 4))
    group = np.r_[groups[:nfit], tune_groups]
    if np.unique(coord).size != len(coord) or np.any(coord < 0) or not np.isin(labels, (0, 1)).all():
        raise IntakeError("Invalid coordinate/label roster")
    roster = Roster(coord, roles, group, labels).sorted()
    summary = {}
    seen = set()
    for role, name in enumerate(ROLES):
        part = roster.select(roster.roles == role)
        components = set(np.unique(part.groups).tolist())
        counts = np.bincount(part.labels, minlength=2).tolist()
        summary[name] = {"label_counts_benign_positive": counts, "groups": len(components)}
        expected = (p07["roles"][name] if name != "EXPOSED_HOLDOUT" else {
            "label_counts_benign_positive": history["roles"]["WAF_EXPOSED_HOLDOUT"]["originals_by_label_0_1"],
            "groups": history["roles"]["WAF_EXPOSED_HOLDOUT"]["components"],
        })
        if summary[name] != expected or components & seen:
            raise IntakeError("Frozen role support or group disjointness check failed")
        seen |= components
    return roster, summary, rights


def parquet_source(file):
    # Avoid prefetching column chunks during index-only validation.
    return pq.ParquetFile(file, memory_map=False, pre_buffer=False)


def indexed_source(parquet, roster):
    required = roster.select(roster.roles != 4)
    held = roster.coordinates[roster.roles == 4]
    groups = []
    safe = {}
    start = 0
    for i in range(parquet.num_row_groups):
        rg = parquet.metadata.row_group(i)
        end = start + rg.num_rows
        lo, hi = np.searchsorted(required.coordinates, [start, end])
        h0, h1 = np.searchsorted(held, [start, end])
        selected = hi - lo
        if selected == rg.num_rows:
            safe[i] = required.select(slice(lo, hi))
        groups.append({"row_group": i, "rows": rg.num_rows, "admitted_rows": int(selected),
                       "exposed_holdout_rows": int(h1 - h0), "other_excluded_rows": int(rg.num_rows-selected-h1+h0),
                       "columns": {column.path_in_schema: {
                           "encodings": list(column.encodings), "compression": column.compression,
                           "dictionary_page": column.has_dictionary_page, "offset_index": column.has_offset_index,
                           "column_index": column.has_column_index}
                           for column in (rg.column(j) for j in range(rg.num_columns))
                           if column.path_in_schema in RAW_COLUMNS}})
        start = end
    if len(roster.coordinates) and int(roster.coordinates[-1]) >= start:
        raise IntakeError("Frozen coordinate is outside the publisher archive")
    count = sum(len(part.coordinates) for part in safe.values())
    return safe, {"row_groups": groups, "required_rows": len(required.coordinates), "safe_rows": count,
                  "unsafe_required_rows": len(required.coordinates)-count,
                  "all_required_rows_safe": count == len(required.coordinates) and count > 0}


def preisolated_index(parquet, required):
    if parquet.schema_arrow.names != [INDEX, *RAW_COLUMNS]:
        raise IntakeError("Custodian input must contain only the coordinate and three request columns, in that order")
    if parquet.schema_arrow.field(INDEX).type != pa.int64() or parquet.metadata.num_rows != len(required.coordinates):
        raise IntakeError("Custodian input coordinate type or total count differs")
    groups = {}
    offset = 0
    for i in range(parquet.num_row_groups):
        index = parquet.read_row_group(i, columns=[INDEX], use_threads=False).column(INDEX)
        n = len(index)
        expected = required.select(slice(offset, offset+n))
        if index.null_count or not np.array_equal(index.to_numpy(), expected.coordinates):
            raise IntakeError("Custodian coordinate column must match the exact ascending Development allowlist")
        groups[i] = expected
        offset += n
    if offset != len(required.coordinates):
        raise IntakeError("Incomplete custodian coordinate verification")
    return groups


def private_path(path):
    if path.resolve().is_relative_to(ROOT):
        raise IntakeError("Request artifacts must stay outside the Git workspace")


def table_for_group(parquet, i, part):
    table = parquet.read_row_group(i, columns=list(RAW_COLUMNS), use_threads=False)
    if table.num_rows != len(part.coordinates) or any(
        not pa.types.is_string(table.schema.field(name).type) for name in RAW_COLUMNS
    ):
        raise IntakeError("Unexpected structural schema in admitted data")
    return pa.Table.from_arrays(
        [pa.array(part.coordinates, type=pa.int64()),
         pa.array([ROLES[role] for role in part.roles], type=pa.string()),
         pa.array(part.groups, type=pa.int64()), pa.array(part.labels, type=pa.uint8()),
         *(table[name].combine_chunks() for name in RAW_COLUMNS)],
        names=[INDEX, "role", "component_id", "label", *RAW_COLUMNS],
    )


def publish(parquet, groups, output):
    private_path(output)
    if output.exists():
        raise IntakeError("Output already exists")
    # The temporary file stays in the protected destination directory. Atomic link
    # publishes only a complete file without overwriting another run's output.
    with tempfile.NamedTemporaryFile(dir=output.parent, prefix=".raw-dev-", suffix=".parquet") as tmp:
        tmp_path = Path(tmp.name)
        remaining = iter(groups.items())
        try:
            first, partition = next(remaining)
        except StopIteration:
            raise IntakeError("No admitted row groups") from None
        batch = table_for_group(parquet, first, partition)
        with pq.ParquetWriter(tmp_path, batch.schema, compression="zstd", write_statistics=False) as writer:
            writer.write_table(batch)
            for i, part in remaining:
                writer.write_table(table_for_group(parquet, i, part))
        checksum = path_sha(tmp_path)
        os.link(tmp_path, output)
    return {"sha256": checksum, "mode": "0600", "rows": sum(len(p.coordinates) for p in groups.values())}


def run(args):
    if args.out:
        private_path(args.out)
        if args.out.resolve() == args.evidence.resolve():
            raise IntakeError("Aggregate evidence and raw output must have different paths")
    roster, summary, rights = load_roster(args.archive, args.numeric_development)
    report = {"role_integrity_metadata": summary, "publisher_revision": rights["revision"],
              "publisher_sha256": rights["train_sha256"], "source_rights": rights["permission_basis"],
              "excluded_request_values_decoded": 0, "holdout_evaluation_runs": 0,
              "new_model_training_runs": 0}
    if args.custodian_file:
        private_path(args.custodian_file)
        if not args.out or not args.custodian_sha256:
            raise IntakeError("Custodian intake requires a verified input checksum and a separate output")
        source = args.custodian_file
        expected_sha = args.custodian_sha256
    else:
        if args.custodian_sha256:
            raise IntakeError("A custodian checksum requires a pre-isolated source")
        source = args.archive / SOURCE_REL
        expected_sha = rights["train_sha256"]
    with os.fdopen(os.open(source, os.O_RDONLY | os.O_NOFOLLOW), "rb") as file:
        info = os.fstat(file.fileno())
        if args.custodian_file and (not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600):
            raise IntakeError("Custodian file must be a private regular file with mode 0600")
        if file_digest(file, "sha256").hexdigest() != expected_sha:
            raise IntakeError("Source checksum does not match the approved artifact")
        file.seek(0)
        parquet = parquet_source(file)
        if args.custodian_file:
            groups = preisolated_index(parquet, roster.select(roster.roles != 4))
            report["custodian_index_verified"] = True
            report["custodian_input_sha256"] = expected_sha
        else:
            groups, audit = indexed_source(parquet, roster)
            report["source_layout"] = audit
            if not audit["all_required_rows_safe"]:
                return {**report, "state": "BLOCKED_EXTERNAL_DATA", "raw_request_values_decoded": 0,
                        "output": None, "reason": "DEVELOPMENT_ROWS_SHARE_CHUNKS_WITH_EXCLUDED_COORDINATES"}
        if args.out:
            report["output"] = publish(parquet, groups, args.out)
            report["state"] = "EXPORTED_CP1_ONLY"
        else:
            report["state"] = "SAFE_LAYOUT_AUDIT_ONLY"
            report["raw_request_values_decoded"] = 0
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--numeric-development", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True, help="new JSON file for aggregate audit")
    parser.add_argument("--out", type=Path, help="new Parquet output outside Git")
    parser.add_argument("--custodian-file", type=Path, help="reviewed, private Development-only coordinate-keyed export")
    parser.add_argument("--custodian-sha256", help="approved SHA-256 from the custody record")
    args = parser.parse_args()
    try:
        with args.evidence.open("x") as file:
            result = run(args)
            json.dump(result, file, indent=2, allow_nan=False)
            file.write("\n")
    except IntakeError as error:
        parser.exit(2, f"{error}\n")
    except (OSError, ValueError, TypeError, KeyError, OverflowError):
        parser.exit(2, "Intake source, schema or I/O verification failed\n")
    if result["state"] == "BLOCKED_EXTERNAL_DATA":
        parser.exit(3, "No output created. Source layout rejected before decoding request values.\n")


if __name__ == "__main__":
    main()
