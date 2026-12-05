"""Offline dispatch projection. The output contains only bounded structural counts."""
from urllib.parse import unquote_to_bytes
import unicodedata

ABI = "research-uri-method-shape-utf8-v2"
METHODS = ("GET", "HEAD", "POST", "PUT", "DELETE", "PATCH", "OPTIONS", "CONNECT", "TRACE")
LABELS = ("ascii_letter", "ascii_digit", "unicode_letter", "unicode_number",
          "unicode_mark", "control", "space", "separator", "punctuation", "other")
PRIVATE_KEY_PARTS = ("password", "passwd", "secret", "token", "cookie", "authorization",
                     "session", "csrf", "otp", "proof", "email", "username", "phone",
                     "fullname", "address", "cccd", "credential")
SHAPE = ("length", "parts", "nonempty_parts", "max_part_length", "first_part_length",
         "last_part_length", "transitions", "adjacent_equal", "percent_triplets")
QUERY = ("present", "nonempty_names", "empty_values", "paired_values", "repeated_names", "max_value_length")
NAMES = ["method_" + m.lower() for m in (*METHODS, "OTHER")]
NAMES += [f"{lane}_{key}" for lane in ("path", "query") for key in (*SHAPE, *LABELS)]
NAMES += [f"{lane}_adj_{a}_{b}" for lane in ("path", "query") for a in LABELS for b in LABELS]
NAMES += ["query_" + key for key in QUERY]


def kind(c):
    n = ord(c)
    if "A" <= c <= "Z" or "a" <= c <= "z":
        return 0
    if "0" <= c <= "9":
        return 1
    if 0xC0 <= n <= 0x24F or 0x1E00 <= n <= 0x1EFF or 0x3040 <= n <= 0x9FFF:
        return 2
    if 0x660 <= n <= 0x669 or 0xFF10 <= n <= 0xFF19:
        return 3
    if 0x300 <= n <= 0x36F:
        return 4
    if n < 32 or 127 <= n <= 159:
        return 5
    if c in " \u00a0":
        return 6
    if c in "/&=?":
        return 7
    return 8 if n < 128 else 9


def percent_count(value):
    digits = "0123456789abcdefABCDEF"
    return sum(value[i] == "%" and value[i+1] in digits and value[i+2] in digits
               for i in range(len(value) - 2))


def private_text(text):
    value = text.lower()
    return ("@" in value or len(value) > 512 or any(part in value for part in PRIVATE_KEY_PARTS)
            or (len(value) >= 8 and value.isascii() and value.isdecimal())
            or (len(value) >= 24 and value.isascii() and value.isalnum()))


def lane(value, separator):
    groups = [kind(c) for c in value]
    counts, adjacent = [0] * len(LABELS), [0] * (len(LABELS) ** 2)
    for number in groups:
        counts[number] += 1
    for a, b in zip(groups, groups[1:]):
        adjacent[a * len(LABELS) + b] += 1
    lengths = [len(part) for part in value.split(separator)]
    shape = [len(value), len(lengths), sum(n > 0 for n in lengths), max(lengths), lengths[0],
             lengths[-1], sum(a != b for a, b in zip(groups, groups[1:])),
             sum(a == b for a, b in zip(groups, groups[1:]))]
    return [*shape, *counts], adjacent


def projection(method, target):
    if not isinstance(method, str) or not (1 <= len(method) <= 32) or not all("A" <= c <= "Z" for c in method):
        return "INVALID_ENVELOPE", None
    if not isinstance(target, str) or not target.startswith("/"):
        return "INVALID_ENVELOPE", None
    try:
        if len(target.encode("utf-8", errors="strict")) > 8192:
            return "TARGET_BOUND", None
        if any(ord(c) < 32 or ord(c) == 127 for c in target):
            return "INVALID_ENVELOPE", None
        path, mark, query = target.partition("?")
        text = lambda value: unicodedata.normalize("NFC", unquote_to_bytes(value).decode("utf-8", errors="strict"))
        visible_path = [(segment, text(segment)) for segment in path.split("/")]
        visible_query = [(field, *field.partition("=")) for field in query.split("&")] if query else []
        visible_query = [(field, text(k), eq, text(v)) for field, k, eq, v in visible_query]
    except UnicodeError:
        return "INVALID_UTF8", None
    visible_path = [(wire, part) if not private_text(part) else ("", "") for wire, part in visible_path]
    visible_query = [(raw, k, sep, v) for raw, k, sep, v in visible_query
                     if not private_text(k) and not private_text(v)]
    decoded_path = "/".join(part for _, part in visible_path)
    decoded_query = "&".join(k + sep + v for _, k, sep, v in visible_query)
    flags = [int(method == m) for m in METHODS] + [int(method not in METHODS)]
    p, pa = lane(decoded_path, "/")
    q, qa = lane(decoded_query, "&")
    p.insert(8, sum(percent_count(wire) for wire, _ in visible_path))
    q.insert(8, sum(percent_count(wire) for wire, *_ in visible_query))
    # Delimit using wire syntax. Encoded delimiters remain part of their field.
    fields = [entry[1:] for entry in visible_query]
    names = [k for k, _, _ in fields if k]
    extras = [bool(mark), len(names), sum(not v for _, sep, v in fields if sep),
              sum(bool(sep) for _, sep, _ in fields), len(names)-len(set(names)),
              max((len(v) for _, sep, v in fields if sep), default=0)]
    return "SCORED", [float(min(8192, n)) for n in [*flags, *p, *q, *pa, *qa, *extras]]
