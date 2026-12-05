"""Check exact V4 parity and protected-key invariance on the benign V3 fixtures."""
import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np

from ai_fix_v3_abi_parity import ABI as V3_ABI, fixtures
from p08b_diagnostics import python_projector
from p08br2_post_lock import rust_project
from train_ai_v4 import ABI, DIM, project
from projector_v4 import NAMES


def check(binary):
    groups = fixtures()
    measures = Counter()
    frames = []
    for name, rows in groups.items():
        frames.extend((name, dict(row, schema=ABI) if row["schema"]==V3_ABI else row)
                      for row in rows)
    output=rust_project(binary,[row for _,row in frames])
    compared = []
    for (group, row), response in zip(frames,output,strict=True):
        status, value = project(**row)
        compared.append(value)
        if value is None:
            if response["status"]!="ABSTAIN" or response["reason"]!=status:
                raise ValueError(f"Disposition mismatch in {group}")
        elif response["status"]!="SCORED" or not np.array_equal(value,np.asarray(response["vector"],np.float32)):
            raise ValueError(f"Projection mismatch in {group}")
        measures[group + ("_scored" if value is not None else "_abstain")] += 1
    canaries = [vec for (group,_),vec in zip(frames,compared,strict=True) if group=="private_key_canaries"]
    if not all(np.array_equal(a,b) for a,b in zip(canaries[::2],canaries[1::2],strict=True)):
        raise ValueError("Protected key changed numeric projection")
    old = python_projector()
    ordinary = ["/", "/api/classes?page=4&size=10", "/api/students/23?q=school", "/guide/5?sort=title"]
    if not all(np.array_equal(project("GET",target)[1][:100],old(target,"GET")) for target in ordinary):
        raise ValueError("ASCII URI100 prefix changed")
    if len(NAMES)!=DIM:
        raise ValueError("Feature contract width changed")
    return dict(rows=len(frames), dimension=DIM, groups=dict(measures),
                private_invariance_pairs=len(canaries)//2, ordinary_uri100_prefix_equal=len(ordinary))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary",type=Path)
    print(json.dumps(check(parser.parse_args().binary),indent=2))
