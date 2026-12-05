"""Offline additive URI100 projection with bounded UTF-8 observations."""
from pathlib import Path
import sys

import numpy as np

CONTRACTS = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(CONTRACTS / "https-model-vnext-v3"), str(CONTRACTS / "https-model-p08b-r2")]
from projector_v21 import legacy, wire_target
from projector_v3 import SHAPE, _private_key, project as v3_project

ABI = "idps-uri100-utf8-v4"
MODE = "OFFLINE_RESEARCH"
EXTENSION = ("unicode_letters", "encoded_unicode_letters", "unicode_marks", "encoded_unicode_marks",
             "encoded_ascii_meta", "encoded_controls", "invalid_utf8_bytes", "nested_escapes")
INDICES = [5 + lane * len(SHAPE) + SHAPE.index(key) for lane in range(2) for key in EXTENSION]
NAMES = [f"uri100_{idx:02}" for idx in range(100)] + [
    f"{lane}_{key}" for lane in ("path", "query") for key in EXTENSION
]
DIM = len(NAMES)


def masked_wire(target):
    wire = wire_target(target)
    path, sep, query = wire.partition("?")
    fields = []
    for field in query.split("&"):
        key = field.partition("=")[0]
        # Stable placeholder preserves absence-vs-masked semantics without exposing the value.
        fields.append("auth=" if _private_key(key.encode("ascii")) else field)
    return path + sep + "&".join(fields)


def project(method, target, schema=ABI, mode=MODE):
    if schema != ABI or mode != MODE:
        return "INVALID_ENVELOPE", None
    if not isinstance(target, str) or len(target) > 4096:
        return ("TARGET_BOUND" if isinstance(target, str) else "INVALID_ENVELOPE"), None
    try:
        wire = wire_target(target)
    except UnicodeError:
        return "INVALID_ENVELOPE", None
    if len(wire) > 4096:
        return "TARGET_BOUND", None
    status, shape = v3_project(method, wire)
    if shape is None:
        return status, None
    values = np.concatenate([legacy()(method, masked_wire(wire)), shape[INDICES]])
    if values.shape != (DIM,) or not np.isfinite(values).all():
        return "INVALID_PROJECTED_VECTOR", None
    return "SCORED", values
