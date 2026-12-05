"""Prepare metadata-only PostgreSQL fixtures from six pre-existing offline V4 scores."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
from itertools import islice
import json
import os
from pathlib import Path
import socket
import sqlite3
import sys
import time

import pyarrow.dataset as ds

from train_ai_v4 import ABI, DATA_SHA, ROOT, origin_view, private_file

sys.path.insert(0, str(ROOT / "ai-training/contracts/https-model-r36"))
from serve import drain, initialize_journal
from receiver import CUTOFF, GUARD, record, vector_sha
from v4_runtime import V4Scorer


def fixtures(args):
    release = json.loads((ROOT / "ai-training/contracts/https-model-vnext-v4/release-lock.json").read_bytes())
    private_file(args.development, DATA_SHA)
    private_file(args.model, release["sha256"])
    if args.output.stat().st_mode & 0o777 != 0o700:
        raise ValueError("Private output directory required")
    scorer = V4Scorer(args.projector, args.binary, args.model, release["sha256"], args.ort)
    # Read the first six labeled Development positives in the saved order. Their
    # pre-existing features are scored via private child pipes without HTTP replay.
    batches = ds.dataset(args.development, format="parquet").to_batches(
        columns=["method", "url"], filter=(ds.field("role") == "VALIDATION") & (ds.field("label") == 1),
        batch_size=32, use_threads=False,
    )
    cases = islice((row for batch in batches for row in batch.to_pylist()), 6)
    result = {leg: {"samples": 0, "above_threshold": 0} for leg in ("signed", "direct")}
    digest = release["sha256"]
    try:
        with (
            closing(sqlite3.connect(":memory:")) as db,
            (args.output / "v4-edge.jsonl").open("x", encoding="utf8") as edges,
            (args.output / "v4-results.jsonl").open("x+b") as journal,
        ):
            initialize_journal(db)
            for index, row in enumerate(cases, 1):
                scored = scorer.score(row["method"], origin_view(row["url"]))
                if not scored:
                    raise ValueError("Fixture did not score")
                vector, score, _ = scored
                ns = time.time_ns()
                rid = os.urandom(16).hex()
                leg = "signed" if index % 2 else "direct"
                result[leg]["samples"] += 1
                result[leg]["above_threshold"] += int(score > release["threshold"])
                # The same decision is verified against isolated edge metadata with
                # no target, vector or other request bytes from the source corpus.
                edge = dict(timestamp=datetime.fromtimestamp(ns / 1e9, timezone.utc).isoformat(),
                            event_id="r51-main-" + rid, request_id=rid, uri_path="/api/classes",
                            http_method="GET", client_ip="192.0.2.22", observation_leg=leg, status=200)
                if leg == "signed":
                    edge.update(ai_projection=True, ai_dispatch=f"{ns // 1_000_000_000}.001",
                                dispatch=f"{ns // 1_000_000_000}.001")
                edges.write(json.dumps(edge) + "\n")
                with db:
                    db.execute("INSERT INTO https_outbox(rid,data,conflict) VALUES(?,?,0)", (
                        rid, json.dumps(dict(status="INPUT_RECEIVED", receipt_ns=ns+1, model_sha256=digest)),
                    ))
                receipt = dict(lineage="isolated-v4-advisory", request_id=rid, status="SCORED",
                               availability="AVAILABLE", dispatch_ns=ns, receipt_ns=ns+1, available_ns=ns+2,
                               cutoff_ns=ns+CUTOFF, guard_ns=GUARD, score=score, model_sha256=digest,
                               vector_sha256=vector_sha(vector))
                if record(db, receipt) != "COMMITTED" or record(db, receipt) != "DUPLICATE":
                    raise ValueError("Receiver replay contract changed")
            drain(db, journal, {digest: release})
            if db.execute("SELECT COUNT(*) FROM https_outbox").fetchone()[0]:
                raise ValueError("Journal still pending")
    finally:
        scorer.close()
    if any(count["samples"] != 3 or not count["above_threshold"] for count in result.values()):
        raise ValueError("Both observation legs need a real above-threshold score")
    return {"abi": ABI, "by_leg": result, "model_sha256": digest,
            "pipeline_scope": "OFFLINE_MODEL_AND_METADATA_ONLY_RECEIPT_REPLAY"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("development", "model", "projector", "binary", "ort", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    if {name for _, name in socket.if_nameindex()} != {"lo"}:
        parser.exit(2, "Private loopback namespace required\n")
    os.umask(0o077)
    print(json.dumps(fixtures(args)))


if __name__ == "__main__":
    main()
