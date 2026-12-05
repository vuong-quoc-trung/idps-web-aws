"""Bounded dispatch-time URI shape projection for isolated vNext research."""

from bisect import bisect_right
from dataclasses import dataclass
from pathlib import Path
import re

import numpy as np

ABI = "idps-uri-utf8-separated-v3"
MODE = "OFFLINE_RESEARCH"
MAX_TARGET_BYTES = 8192
METHOD_GROUPS = (
    ("GET", "HEAD"),
    ("POST",),
    ("PUT", "PATCH"),
    ("DELETE",),
    ("OPTIONS", "CONNECT", "TRACE"),
)
METHOD_INDEX = {method: i for i, group in enumerate(METHOD_GROUPS) for method in group}
METHOD_NAMES = ("method_get_head", "method_post", "method_put_patch", "method_delete", "method_other")
@dataclass(slots=True)
class Lane:
    units: int = 0
    max_scalar_length: int = 0
    alnum_count: int = 0
    ascii_digits: int = 0
    unicode_letters: int = 0
    encoded_unicode_letters: int = 0
    unicode_marks: int = 0
    encoded_unicode_marks: int = 0
    spaces: int = 0
    ascii_punctuation: int = 0
    ascii_meta: int = 0
    encoded_ascii_meta: int = 0
    controls: int = 0
    encoded_controls: int = 0
    invalid_utf8_bytes: int = 0
    malformed_escapes: int = 0
    nested_escapes: int = 0
    non_ascii_other: int = 0
    separator_like: int = 0
    encoded_separator_like: int = 0
    dot_segments: int = 0
    value_units: int = 0
    empty_units: int = 0
    alnum_transitions: int = 0
    punctuation_runs: int = 0
    extra_value_dividers: int = 0


SHAPE = Lane.__slots__
NAMES = [*METHOD_NAMES, *(f"{lane}_{feature}" for lane in ("path", "query") for feature in SHAPE)]
DIM = len(NAMES)

ESCAPE = re.compile(rb"%([0-9a-fA-F]{2})")
MALFORMED_ESCAPE = re.compile(rb"%(?![0-9a-fA-F]{2})")
KEY_NON_WORD = re.compile(rb"[^a-z0-9]")
PRIVATE_KEY_PARTS = (
    b"password", b"passwd", b"secret", b"token", b"cookie", b"authorization", b"session",
    b"csrf", b"otp", b"proof", b"email", b"username", b"phone", b"name", b"address", b"cccd",
    b"credential", b"apikey", b"signature", b"hmac", b"jwt", b"pwd",
)
PRIVATE_KEY_ALIASES = frozenset((b"auth", b"key"))
ASCII_META = frozenset(map(ord, "'\"<>;`!(){}[]|\\"))
SEPARATORS = frozenset(map(ord, "/\\?&=:+"))


def _unicode_ranges():
    entries = []
    table = Path(__file__).with_name("unicode-16-letter-mark.txt")
    for line in table.read_text(encoding="ascii").splitlines():
        if not line.startswith("#"):
            category, start, end = line.split()
            entries.append((int(start, 16), int(end, 16), category))
    return tuple(start for start, _, _ in entries), tuple(entries)


UNICODE_START, UNICODE_RANGE = _unicode_ranges()


def _unicode_category(codepoint):
    index = bisect_right(UNICODE_START, codepoint) - 1
    if index < 0 or codepoint > UNICODE_RANGE[index][1]:
        return ""
    return UNICODE_RANGE[index][2]


def _private_key(wire):
    # Repeated decoding is for masking alone. The feature model observes one
    # decode pass, and a still-ambiguous deeply encoded key fails closed here.
    for _ in range(3):
        restored = ESCAPE.sub(lambda match: bytes((int(match[1], 16),)), wire)
        if restored == wire:
            break
        wire = restored
    if ESCAPE.search(wire):
        return True
    key = KEY_NON_WORD.sub(b"", wire.lower())
    return key in PRIVATE_KEY_ALIASES or any(fragment in key for fragment in PRIVATE_KEY_PARTS)


def _decode(wire):
    if b"%" not in wire:
        return wire, set(), 0, 0
    output = bytearray()
    encoded = set()
    start = 0
    for match in ESCAPE.finditer(wire):
        output.extend(wire[start:match.start()])
        encoded.add(len(output))
        output.append(int(match[1], 16))
        start = match.end()
    output.extend(wire[start:])
    malformed = len(MALFORMED_ESCAPE.findall(wire))
    nested = sum(match.start() in encoded for match in ESCAPE.finditer(output))
    return bytes(output), encoded, malformed, nested


def _private_value(data):
    return (
        b"@" in data
        or len(data) >= 8 and data.isdigit()
        or len(data) >= 24 and data.isalnum()
    )


def _measure(tally, part, *, has_value=False, dividers=0):
    data, encoded, malformed, nested = part
    # Surrogateescape counts each ill-formed byte independently. The Rust
    # implementation uses from_utf8 error spans with the same byte oracle.
    text = data.decode("utf-8", errors="surrogateescape")
    tally.units += 1
    tally.max_scalar_length = max(tally.max_scalar_length, len(text))
    tally.malformed_escapes += malformed
    tally.nested_escapes += nested
    tally.dot_segments += data in (b".", b"..")
    tally.value_units += has_value
    tally.empty_units += not data
    tally.extra_value_dividers += dividers
    offset = 0
    previous_alnum = 0
    previous_punctuation = False
    for char in text:
        point = ord(char)
        invalid = 0xDC80 <= point <= 0xDCFF
        width = 1 if point < 0x80 or invalid else 2 if point < 0x800 else 3 if point < 0x10000 else 4
        escaped = bool(encoded) and any(byte in encoded for byte in range(offset, offset + width))
        offset += width
        alnum = 0
        punctuation = False
        if invalid:
            tally.invalid_utf8_bytes += 1
        elif point < 32 or 0x7F <= point <= 0x9F:
            tally.controls += 1
            tally.encoded_controls += escaped
        elif point == 32:
            tally.spaces += 1
        elif 48 <= point <= 57:
            tally.ascii_digits += 1
            alnum = 2
        elif 65 <= point <= 90 or 97 <= point <= 122:
            alnum = 1
        elif point < 128:
            punctuation = True
            tally.ascii_punctuation += 1
            if point in ASCII_META:
                tally.ascii_meta += 1
                tally.encoded_ascii_meta += escaped
            if point in SEPARATORS:
                tally.separator_like += 1
                tally.encoded_separator_like += escaped
        else:
            category = _unicode_category(point)
            if category == "L":
                tally.unicode_letters += 1
                tally.encoded_unicode_letters += escaped
                alnum = 1
            elif category == "M":
                tally.unicode_marks += 1
                tally.encoded_unicode_marks += escaped
            else:
                tally.non_ascii_other += 1
        tally.alnum_count += bool(alnum)
        tally.alnum_transitions += bool(alnum and previous_alnum and alnum != previous_alnum)
        tally.punctuation_runs += punctuation and previous_punctuation
        previous_alnum = alnum
        previous_punctuation = punctuation


def _lanes(path, query):
    path_tally = Lane()
    query_tally = Lane()
    suppress_next = False
    for segment in path[1:].split(b"/"):
        part = _decode(segment)
        if suppress_next:
            suppress_next = False
            continue
        if _private_key(segment):
            suppress_next = True
        elif not _private_value(part[0]):
            _measure(path_tally, part)
    for field in query.split(b"&") if query else ():
        key, sep, value = field.partition(b"=")
        if _private_key(key):
            continue
        if sep and _private_value(_decode(value)[0]):
            continue
        _measure(query_tally, _decode(field), has_value=bool(sep), dividers=field.count(b"=") - bool(sep))
    return [getattr(lane, feature) for lane in (path_tally, query_tally) for feature in SHAPE]


def project(method, target, schema=ABI, mode=MODE):
    if (
        schema != ABI or mode != MODE or not isinstance(method, str) or method not in METHOD_INDEX
        or not isinstance(target, str) or not target.startswith("/") or target.startswith("//")
        or "#" in target or any(ord(char) < 33 or ord(char) == 127 for char in target)
    ):
        return "INVALID_ENVELOPE", None
    try:
        wire = target.encode("utf-8")
    except UnicodeError:
        return "INVALID_ENVELOPE", None
    if len(wire) > MAX_TARGET_BYTES:
        return "TARGET_BOUND", None

    path, _, query = wire.partition(b"?")
    method_shape = [0] * len(METHOD_NAMES)
    method_shape[METHOD_INDEX[method]] = 1
    # All features are counts bounded by MAX_TARGET_BYTES and exactly
    # representable as float32. They carry no token values or lexical hashes.
    return "SCORED", np.asarray(method_shape + _lanes(path, query), dtype=np.float32)
