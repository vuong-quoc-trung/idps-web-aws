"""Check isolated vNext ABI parity with benign data and scalar boundary fixtures."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unicodedata
from urllib.parse import quote

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
ABI_ROOT = ROOT / "ai-training/contracts/https-model-vnext-v3"
sys.path.insert(0, str(ABI_ROOT))

from projector_v3 import ABI, DIM, MODE, NAMES, PRIVATE_KEY_PARTS, project

V3_WORDS = (
    "Địa bàn", "Tiếng Việt", "Học kỳ", "Kỹ năng", "Cộng đồng", "Học liệu",
    "Kế hoạch", "Mục lục", "Thời khóa biểu", "Phòng đọc", "Hướng dẫn", "Tài liệu",
    "Kết quả", "Biểu mẫu", "Chuyên đề", "Sổ tay", "Tập san", "Khoa học", "Bài học",
    "Tổng hợp", "Chủ đề", "Nhóm đọc", "Tiến độ", "Đề cương", "Nhập môn",
)


def frame(target, method="GET"):
    return dict(schema=ABI, mode=MODE, method=method, target=target)


def fixtures():
    groups = {
        "unicode": [
            frame("/api/classes?q=" + text, method)
            for method in ("GET", "POST", "PUT", "DELETE")
            for word in V3_WORDS
            for text in (quote(word), quote(unicodedata.normalize("NFD", word)), word.replace(" ", "%20"))
        ],
        "unicode_other_scripts": [
            frame("/api/classes?q=" + quote(word)) for word in ("京都", "한국", "ελληνικά", "أبجد", "हिन्दी", "📖")
        ],
        "isolated_percent_scalar_oracles": [
            frame("/api/classes?q=" + suffix)
            for suffix in ("caf%C3%A9", "tu%CC%82", "green%20tea", "tea%26mint", "tea%3Bmint", "%00",
                           "%C3", "%E2%82", "%2520", "25%", "student%ZZ", "%FF")
        ],
        "envelope": [
            frame(None), frame("catalog"), frame("//catalog"), frame("/catalog#page"),
            frame("/catalog\u0001"), frame("/" + "é" * 4096), frame("/", []),
            dict(frame("/catalog"), schema="other"), dict(frame("/catalog"), mode="other"),
        ],
        "benign_ascii": [
            frame("/"), frame("/api/students/23?page=4&size=10"), frame("/docs/a/b?sort=asc&q=table"),
            frame("/api/students?page=8", "POST"), frame("/api/students/19", "PUT"),
            frame("/api/students/29", "DELETE"), frame("/" + "i" * 8191), frame("/api/classes?q=2+4=="),
        ],
    }
    private_keys = [*[part.decode("ascii") for part in PRIVATE_KEY_PARTS],
                    "access_token", "api-key", "Auth", "%2568mac", "%252568mac"]
    groups["private_key_canaries"] = [
        frame("/api/classes?page=1&" + key + "=" + quote(value))
        for key in private_keys for value in ("private-canary-shape-alpha", "private-canary-shape-b-99!")
    ]
    return groups


def check_oracles():
    def fields(target):
        status, vector = project("GET", target)
        if status != "SCORED":
            raise ValueError("Expected scoreable boundary fixture")
        return dict(zip(NAMES, vector, strict=True))

    for value, column, count in (
        ("caf%C3%A9", "encoded_unicode_letters", 1),
        ("tu%CC%82", "encoded_unicode_marks", 1),
        ("green%20tea", "spaces", 1),
        ("tea%26mint", "encoded_separator_like", 1),
        ("tea%3Bmint", "encoded_ascii_meta", 1),
        ("%00", "encoded_controls", 1),
        ("%C3", "invalid_utf8_bytes", 1),
        ("%E2%82", "invalid_utf8_bytes", 2),
        ("%2520", "nested_escapes", 1),
        ("25%", "malformed_escapes", 1),
    ):
        if fields("/api/classes?q=" + value)["query_" + column] != count:
            raise ValueError("Scalar boundary oracle mismatch")
    actual = fields("/api/classes?q=caf%C3%A9")
    if any(actual["query_" + field] for field in ("encoded_ascii_meta", "encoded_controls", "invalid_utf8_bytes",
                                                 "nested_escapes")):
        raise ValueError("Unicode letter inflated a separate encoding bucket")
    return 11


def check(binary):
    schema_bytes = (ABI_ROOT / "schema.json").read_bytes()
    schema = json.loads(schema_bytes)
    if (schema["id"], schema["mode"], schema["dimension"], schema["columns"]) != (ABI, MODE, DIM, NAMES):
        raise ValueError("The projected feature order disagrees with the schema")
    unicode_table = (ABI_ROOT / "unicode-16-letter-mark.txt").read_bytes()
    if hashlib.sha256(unicode_table).hexdigest() != schema["projection"]["unicode_table_sha256"]:
        raise ValueError("Unicode classification data disagree with the schema")

    groups = fixtures()
    all_cases = [(name, item) for name, group in groups.items() for item in group]
    oversized = " " * 65_537
    stream = oversized + "\n" + "".join(json.dumps(item) + "\n" for _, item in all_cases)
    out = subprocess.run([binary], input=stream, text=True, capture_output=True, check=True, timeout=15)
    if out.stderr or "private-canary-shape" in out.stdout:
        raise ValueError("Input material appeared in the output surface")
    oversized_response, *lines = out.stdout.splitlines()
    if json.loads(oversized_response) != {"status": "ABSTAIN", "reason": "INVALID_ENVELOPE"}:
        raise ValueError("Frame bound not enforced")

    disposition = Counter()
    projected = []
    for (name, item), line in zip(all_cases, lines, strict=True):
        status, vector = project(item["method"], item["target"], item["schema"], item["mode"])
        result = json.loads(line)
        if vector is None:
            if name != "envelope" or result != {"status": "ABSTAIN", "reason": status}:
                raise ValueError("Unexpected abstention")
        else:
            if set(result) != {"status", "vector"} or result["status"] != "SCORED":
                raise ValueError("Unexpected projection response")
            rust = np.asarray(result["vector"], dtype=np.float32)
            if rust.shape != (DIM,) or not np.isfinite(rust).all() or not np.array_equal(vector, rust):
                raise ValueError("Cross-runtime projection mismatch")
            if name == "private_key_canaries":
                projected.append(vector)
        disposition[f"{name}_{result['status'].lower()}"] += 1
    if len(projected) != len(groups["private_key_canaries"]):
        raise ValueError("Privacy coverage mismatch")
    benign_baseline = project("GET", "/api/classes?page=1")[1]
    if not all(np.array_equal(vector, benign_baseline) for vector in projected):
        raise ValueError("Sensitive-key query field influenced the vector")
    return dict(
        abi=ABI, dimension=DIM, schema_sha256=hashlib.sha256(schema_bytes).hexdigest(),
        cross_runtime_cases=len(all_cases), disposition=disposition,
        type_and_value_parity=True, oracle_checks=check_oracles(), oversized_frame_recovered=True,
        private_key_whole_field_invariance_cases=len(projected), sensitive_material_in_output=0,
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("binary", type=Path)
    args = cli.parse_args()
    try:
        print(json.dumps(check(args.binary), indent=2))
    except (OSError, ValueError, subprocess.SubprocessError, KeyError, IndexError) as error:
        cli.exit(2, f"ABI validation failed ({type(error).__name__}). Input material withheld.\n")


if __name__ == "__main__":
    main()
