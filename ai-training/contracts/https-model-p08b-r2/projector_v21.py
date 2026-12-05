"""Offline URI100 superset. The extension works on fixed scalar ranges and wire bytes."""

from functools import cache
import sys
from pathlib import Path
from urllib.parse import quote, unquote_to_bytes

ROOT = Path(__file__).resolve().parents[3]
ABI = "research-uri-superset-utf8-v2_1"
MODE = "OFFLINE_RESEARCH"
METHODS = ("GET", "HEAD", "OPTIONS", "POST", "PUT", "PATCH", "DELETE", "CONNECT", "TRACE")
BUCKETS = (
    "ascii_letter", "ascii_digit", "ascii_punctuation", "latin_extended", "combining",
    "control", "format", "private_use", "noncharacter", "other_unicode", "invalid_utf8_byte",
)
SHAPE = (
    "fields", "max_field_bytes", "utf8_invalid_bytes", "has_invalid_utf8_percent_bytes",
    "invalid_utf8_ratio", "high_byte_ratio", "control_byte_ratio",
)
NAMES = [f"uri100_{i:02}" for i in range(100)] + [
    f"{lane}_{name}" for lane in ("path", "query") for name in (*SHAPE, *BUCKETS)
]
DIM = len(NAMES)
FREE_TEXT_KEYS = frozenset(b"search q query filter text term topic comment note".split())
PRIVATE_KEY_PARTS = (
    "password", "passwd", "secret", "token", "cookie", "authorization", "session",
    "csrf", "otp", "proof", "email", "username", "phone", "name", "address", "cccd",
    "credential", "key", "signature",
)
PRIVATE_KEY_BYTES = tuple(name.encode("ascii") for name in PRIVATE_KEY_PARTS)
PRIVATE_KEY_ALIASES = frozenset(b"auth pwd jwt hmac".split())


@cache
def legacy():
    sys.path[:0] = [str(ROOT / "ai-training/src"), str(ROOT / "ai-training/contracts/development-bulk-v1")]
    import numpy as np
    from idps_ai.features.request_time import from_numbers
    from idps_ai.features.request_view import project_request
    from r23_features import describe_lane, sketch

    def prefix(method, target):
        path, query = sketch(target)
        structure = np.minimum(31, describe_lane(path, b"/") + describe_lane(query, b"&")).astype(np.float32) / 31
        return np.r_[from_numbers(project_request(target, method)["numbers"]), structure].astype(np.float32)

    return prefix


def wire_target(target):
    # Convert a convenience Unicode input into the percent-encoded wire view. Preserve
    # existing ASCII bytes and escapes so the first 100 features stay bit-identical.
    return "".join(c if c.isascii() else quote(c, safe="") for c in target) if not target.isascii() else target


def bucket(n):
    if 65 <= n <= 90 or 97 <= n <= 122:
        return 0
    if 48 <= n <= 57:
        return 1
    if n < 32 or 127 <= n <= 159:
        return 5
    if n < 128:
        return 2
    if 0xC0 <= n <= 0x24F or 0x1E00 <= n <= 0x1EFF:
        return 3
    if 0x300 <= n <= 0x36F or 0x1AB0 <= n <= 0x1AFF or 0x1DC0 <= n <= 0x1DFF or 0xFE20 <= n <= 0xFE2F:
        return 4
    if n in (0xAD, 0x61C, 0xFEFF) or 0x200B <= n <= 0x200F or 0x202A <= n <= 0x202E or 0x2060 <= n <= 0x206F:
        return 6
    if 0xE000 <= n <= 0xF8FF or 0xF0000 <= n <= 0xFFFFD or 0x100000 <= n <= 0x10FFFD:
        return 7
    if 0xFDD0 <= n <= 0xFDEF or n & 0xFFFF in (0xFFFE, 0xFFFF):
        return 8
    return 9


def omit(wire, key=False):
    """The extension omits obvious sensitive values and known free-text keys."""
    value = unquote_to_bytes(wire).lower()
    return (
        (key and (
            value in FREE_TEXT_KEYS or key_bytes(wire) in PRIVATE_KEY_ALIASES
            or any(part in value for part in PRIVATE_KEY_BYTES)
        ))
        or b"@" in value
        or (len(value) >= 8 and value.isdigit())
        or (len(value) >= 24 and value.isalnum())
    )


def key_bytes(wire):
    value = wire.encode("ascii")
    for _ in range(3):
        value = unquote_to_bytes(value)
    return value.lower()


def protected_wire(target):
    path, sep, query = target.partition("?")
    # Use an already protected URI100 key for the missing HMAC alias. Keep the
    # distinction between a masked query and an absent query without the value.
    fields = ["auth=" if key_bytes(field.partition("=")[0]) == b"hmac" else field
              for field in query.split("&")]
    return path + sep + "&".join(fields)


def lane(fields):
    data = b"".join(fields)
    scalars = [ord(c) for part in fields for c in part.decode("utf-8", errors="surrogateescape")]
    counts = [0] * len(BUCKETS)
    for n in scalars:
        counts[10 if 0xDC80 <= n <= 0xDCFF else bucket(n)] += 1
    invalid = counts[10]
    total = max(1, len(data))
    return [
        len(fields), max(map(len, fields), default=0), invalid, int(invalid > 0), invalid / total,
        sum(b >= 128 for b in data) / total, sum(b < 32 or b == 127 for b in data) / total, *counts,
    ]


def extension(target):
    path, _, query = target.partition("?")
    p = [unquote_to_bytes(part) for part in path.split("/")[1:] if not omit(part)]
    q = []
    for field in query.split("&") if query else ():
        key, sep, value = field.partition("=")
        if not omit(key, key=True) and not omit(value):
            q.append(unquote_to_bytes(key + sep + value))
    return lane(p) + lane(q)


def project(method, target, schema=ABI, mode=MODE):
    if (
        schema != ABI or mode != MODE or method not in METHODS or not isinstance(target, str)
        or not target.startswith("/") or target.startswith("//") or "#" in target
        or any(ord(c) < 0x21 or ord(c) == 0x7F for c in target)
    ):
        return "INVALID_ENVELOPE", None
    try:
        wire = wire_target(target)
    except UnicodeError:
        return "INVALID_ENVELOPE", None
    if len(wire) > 8192:
        return "TARGET_BOUND", None

    import numpy as np

    wire = protected_wire(wire)
    prefix = legacy()(method, wire)
    vector = np.asarray([*prefix, *extension(wire)], dtype=np.float32)
    if vector.shape != (DIM,) or not np.isfinite(vector).all():
        return "INVALID_PROJECTED_VECTOR", None
    return "SCORED", vector
