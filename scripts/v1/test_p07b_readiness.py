"""Regression checks for isolated corpus coverage, privacy and role boundaries."""
from collections import Counter
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
from urllib.parse import unquote, urlencode

from p07b_build_benign_corpus import Case, build_cases, effective, material
from p07_seal_holdout import ROOT, read_rows, sha

FIXTURE = ROOT / "release/v1/fixtures/p07b"
HEX = re.compile(r"[0-9a-f]{64}")
PRIVATE = re.compile(r"/api/|\b(?:\d{1,3}\.){3}\d{1,3}\b|cookie|\btoken\b|password|authorization|raw_body", re.I)


class ReadinessTest(unittest.TestCase):
    def test_workflow_coverage_and_distinct_material(self):
        cases = list(build_cases())
        valid = [row for row in cases if not row.parser_only and row.session != "ANONYMOUS_MOCK_LOGIN"]
        self.assertGreaterEqual(len(valid), 1000)
        self.assertGreaterEqual(len({row.group for row in valid}), 40)
        self.assertEqual(len(set(material(row)[0] for row in cases)), len(cases))
        self.assertEqual({row.method for row in cases}, {"GET","POST","PUT","DELETE","HEAD","OPTIONS"})
        self.assertEqual({row.scope for row in cases}, {"SIGNED","DIRECT","EDGE_NON_API"})
        self.assertEqual({row.status for row in cases}, {200,201,204,401,403})
        self.assertGreaterEqual(sum(not unquote(row.target).isascii() for row in valid), 100)
        for row in valid:
            if row.method == "POST" and row.target == "/api/classes":
                self.assertIn("programId", json.loads(row.body))
            if row.method == "POST" and row.target == "/api/training-programs":
                body = json.loads(row.body)
                self.assertEqual(body["requiredCredits"] + body["electiveCredits"], body["totalCredits"])
                self.assertIn(body["degreeType"], ("BACHELOR","ENGINEER","MASTER"))

    def test_signed_contract_preserves_ascii_only_query_allowlist(self):
        self.assertEqual(Case("test","GET","/api/classes?page=0&size=20").scope,"SIGNED")
        encoded = urlencode({"search":"Khoa Công nghệ"})
        self.assertEqual(Case("test","GET","/api/classes?" + encoded).scope,"DIRECT")
        self.assertEqual({row.scope for row in build_cases() if not unquote(row.target).isascii()}, {"DIRECT"})

    def test_exact_near_template_and_independent_group_keys(self):
        a = Case("a", "GET", "/api/students/1?page=1&size=20")
        reordered = Case("a", "GET", "/api/students/1?size=20&page=1")
        other_id = Case("b", "GET", "/api/students/7?page=1&size=20")
        other_query = Case("b", "GET", "/api/students/7?size=20")
        self.assertEqual(material(a), material(reordered))
        self.assertNotEqual(material(a)[0],material(other_id)[0])
        self.assertEqual(material(a)[1:],material(other_id)[1:])
        self.assertNotEqual(material(a)[1],material(other_query)[1])
        self.assertEqual(effective(Counter({"same-group":90,"other":10})),10000/8200)

    def test_canonical_vector_hash_keeps_existing_zero_equivalence(self):
        from p07b_build_benign_corpus import vector_pins
        self.assertEqual(vector_pins([[-0.,1.],[0.,1.]]), vector_pins([[0.,1.]]))
        self.assertNotEqual(vector_pins([[0.,1.]]), vector_pins([[0.,2.]]))

    def test_committed_panel_privacy_and_lineage_scope(self):
        catalog_text = gzip.decompress((FIXTURE/"benign-catalog.jsonl.gz").read_bytes()).decode()
        lineage_text = gzip.decompress((FIXTURE/"benign-lineage.jsonl.gz").read_bytes()).decode()
        self.assertIsNone(PRIVATE.search(catalog_text + lineage_text))
        catalog = {row["sample_id"]:row for row in map(json.loads, catalog_text.splitlines())}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "lineage.jsonl"
            path.write_text(lineage_text)
            rows = read_rows(path)
        self.assertEqual(len(catalog), len(rows))
        self.assertEqual(len(rows), 2 * len({row["unit_id"] for row in rows}))
        keys = {"sample_id","group_id","template_family","workflow","method","observation_scope",
                "provenance","purpose","mock_status","media_group","parser_only","auth_mock_only",
                "percent_encoded_unicode_uri","utf8_body"}
        workflows = {row.group for row in build_cases()}
        for row in rows:
            item = catalog[row["sample_id"]]
            self.assertEqual(item.keys(),keys)
            self.assertIn(item["workflow"],workflows)
            self.assertTrue(HEX.fullmatch(item["group_id"]) and HEX.fullmatch(item["template_family"]))
            self.assertEqual(item["group_id"],row["fingerprints"]["capture_group"])
            self.assertEqual(item["provenance"],"SYNTHETIC_LAB_BENIGN_CONFIRMED")
            self.assertEqual(row["role"],"BENIGN_HARD_NEGATIVE")
            self.assertFalse(row["independent_review"])
            self.assertEqual(row["source_artifact_sha256"],sha(ROOT / "scripts/v1/p07b_build_benign_corpus.py"))
            if row["gate"] == "G06":
                self.assertEqual(row["in_scope"]=="IN_SCOPE",item["observation_scope"]=="SIGNED")

    def test_protocol_and_publisher_split_audit(self):
        p07b = json.loads((ROOT/"release/v1/p07b-feature-data-evidence.json").read_text())
        plan = json.loads((ROOT/"release/v1/p08b-experiment-protocol.json").read_text())
        self.assertEqual(plan["holdout_evaluation_runs"],0)
        self.assertFalse(plan["started"])
        self.assertEqual(plan["student_panel"]["adaptation_rows"],0)
        self.assertFalse(plan["student_panel"]["selection_input"])
        leakage = p07b["measurements"]["leakage"]
        self.assertEqual(leakage["cross_publisher_exact_vector_collisions"]["WAF_CAL_OP"],
                         {"WAF_TRAIN":0,"WAF_VALIDATION":0,"WAF_CAL_FIT":0})
        self.assertEqual(set(leakage["p07b_vs_publisher_vector_rows"]),
                         {"WAF_TRAIN","WAF_VALIDATION","WAF_CAL_FIT","WAF_CAL_OP","NOTES","SRBH"})
        if leakage["p07b_vs_publisher_vector_rows"]["SRBH"]:
            self.assertGreater(len(leakage["preexisting_exposure_embargo_workflows"]),0)
        self.assertEqual(leakage["cross_publisher_raw_axes_status"],"UNVERIFIED_INCOMPARABLE_LINEAGE_AND_RIGHTS")
        for name, pin in p07b["measurements"]["dataset"]["files"].items():
            self.assertEqual(sha(FIXTURE / name),pin)
        npz = Path(os.environ.get("P07B_PRIVATE_WAF", Path.home()/".local/share/websentinel/research/p07/waf-development.npz"))
        if npz.is_file():
            self.assertEqual(hashlib.sha256(npz.read_bytes()).hexdigest(),
                             "2e5654b773792602d5295f8dc810ada98dca6d6fb7eca5ce13d571ad5c2afff3")


if __name__ == "__main__":
    unittest.main()
