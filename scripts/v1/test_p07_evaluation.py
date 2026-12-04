"""P07 public-seam tests on harmless synthetic numeric and lineage fixtures."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from p07_evaluate import evaluate
from p07_seal_holdout import AXES, digest, holdout_report, leakage, main, read_rows, sha, support
from p07_build_panels import assign_development


def lineage(tag, role="EXCLUDED", gate="G06", label="BENIGN", day=1):
    keys = ("exact", "vector", "source", "session", "capture_group", "template")
    fingerprints = {key: digest(f"{tag}-{key}") for key in keys}
    fingerprints.update(namespace=digest("test-only"),
                        near_bands=[digest(f"{tag}-near-{i}") for i in range(4)])
    return dict(schema_version="evaluation-lineage-2", sample_id=digest(f"{tag}-sample"),
                source_artifact_sha256=digest("test-source-corpus"),
                gate=gate, unit="REQUEST", unit_id=digest(f"{tag}-unit"),
                task="AI_REQUEST_ANOMALY" if gate == "G06" else "RULE_DETECTION",
                feature_abi="test-abi" if gate == "G06" else None,
                source_label=label, research_label=label,
                label_basis="INDEPENDENT_ADJUDICATION", permission_ref=digest("test-permission"),
                adjudication_ref=digest("test-adjudication"),
                reviewer_refs=[digest("test-reviewer-1"),digest("test-reviewer-2")], independent_review=True,
                role=role, source_kind="INDEPENDENT_APPROVED", collection_window={
                    "from": f"2026-01-{day:02d}T00:00:00Z", "until": f"2026-01-{day:02d}T00:00:01Z"},
                fingerprints=fingerprints, in_scope="IN_SCOPE", observable_at="AT_DISPATCH",
                admission_reason="INDEPENDENT_APPROVAL")


class MetricsTest(unittest.TestCase):
    def test_known_binary_matrix_and_coverage(self):
        cases = [("POSITIVE", True), ("POSITIVE", False), ("BENIGN", True), ("BENIGN", False)]
        rows = [
            dict(label=label, group=group, scope="IN_SCOPE", observed=True,
                 status="COMPLETE", predicted=prediction, target=True)
            for group, (label, prediction) in enumerate(cases)
        ]
        rows.append(dict(label="POSITIVE", group=4, scope="OUTSIDE_SCOPE", observed=False,
                         status="OUTSIDE_SCOPE", predicted=None, target=True))
        result = evaluate(rows, "G03", replicates=100)
        self.assertEqual(result["in_scope"]["counts"], dict(tp=1, tn=1, fp=1, fn=1))
        self.assertEqual(result["in_scope"]["balanced_accuracy"], .5)
        self.assertEqual(result["in_scope"]["f1"], .5)
        self.assertEqual(result["observation_coverage"]["value"], .8)
        self.assertEqual(result["end_to_end"]["recall"], 1 / 3)
        interval = result["in_scope"]["intervals_95"]["exact_binomial"]["recall"]
        self.assertAlmostEqual(interval[0], .0125791170934)
        self.assertAlmostEqual(interval[1], .9874208829066)

    def test_ai_dispositions_and_calibration(self):
        rows = [dict(label=label, group=i, scope=scope, observed=obs, status=status,
                     predicted=prediction, probability=p, target=True)
                for i, (label, scope, obs, status, prediction, p) in enumerate([
                    ("BENIGN","IN_SCOPE",True,"SCORED",False,.2),
                    ("POSITIVE","IN_SCOPE",True,"SCORED",True,.8),
                    ("POSITIVE","IN_SCOPE",True,"ABSTAIN",None,None),
                    ("BENIGN","OUTSIDE_SCOPE",False,"OUTSIDE_SCOPE",None,None),
                    ("POSITIVE","UNKNOWN_SCOPE",False,"UNKNOWN_SCOPE",None,None)])]
        result = evaluate(rows, "G06", replicates=100)
        self.assertEqual(result["inference_availability"]["value"], 2 / 3)
        self.assertEqual(result["in_scope"]["counts"], dict(tp=1,tn=1,fp=0,fn=0))
        self.assertEqual(result["end_to_end"]["recall"], 1 / 3)
        self.assertAlmostEqual(result["calibration"]["brier"], .04)
        self.assertAlmostEqual(result["calibration"]["ece_10_bins"], .2)
        self.assertEqual(result["in_scope"]["intervals_95"]["cluster_bootstrap"]["fpr"], [0, 0])
        with self.assertRaisesRegex(ValueError, "invalid probability"):
            evaluate([{**rows[0], "probability": True}], "G06")
        with self.assertRaisesRegex(ValueError, "unknown in-scope outcome"):
            evaluate([{**rows[2], "status": "COMPLETE"}], "G06")


class AdmissionTest(unittest.TestCase):
    def test_all_leakage_axes_are_independent(self):
        base = lineage("ref")
        target = lineage("test","INDEPENDENT_TEST",day=2)
        self.assertEqual(leakage([base,target]), dict.fromkeys(AXES,0))
        keys = {"exact":"exact","near_duplicate":"near_bands","feature_vector":"vector","source":"source",
                "session":"session","capture_group":"capture_group","template":"template"}
        for axis in AXES:
            with self.subTest(axis=axis):
                suspect = deepcopy(target)
                if axis == "collection_window":
                    suspect[axis] = base[axis]
                elif axis == "near_duplicate":
                    suspect["fingerprints"]["near_bands"][0] = base["fingerprints"]["near_bands"][0]
                else:
                    key = keys[axis]
                    suspect["fingerprints"][key] = base["fingerprints"][key]
                self.assertEqual(leakage([base,suspect]), {**dict.fromkeys(AXES,0),axis:1})

    def test_privacy_time_review_and_exclusion(self):
        row = lineage("target","INDEPENDENT_TEST")
        with TemporaryDirectory() as folder:
            path = Path(folder) / "rows.jsonl"
            for change in [{"raw_body":"fixture"}, {"reviewer_refs":[digest("only reviewer")]},
                           {"research_label":"INDETERMINATE"},
                           {"collection_window":{"from":"2026-01-01T00:00:00","until":"2026-01-01T00:01:00"}}]:
                with self.subTest(change=next(iter(change))):
                    path.write_text(json.dumps({**row,**change})+"\n")
                    with self.assertRaisesRegex(ValueError, "schema, time or eligibility"):
                        read_rows(path)
            path.write_text(json.dumps(row)+"\n")
            self.assertEqual(read_rows(path), [row])

    def test_group_support_and_feature_abi(self):
        rows = [lineage(f"unit-{i}","INDEPENDENT_TEST",day=2) for i in range(6)]
        for row in rows[:5]:
            row["fingerprints"]["capture_group"] = digest("shared")
        self.assertEqual(support(rows)["G06"]["BENIGN"]["effective"], 36 / 26)
        ref = lineage("ref")
        ref["feature_abi"] = "old-abi"
        result = holdout_report([ref],rows)
        self.assertIn("FEATURE_ABI_REFERENCE_MISSING",result["blockers"])
        self.assertIn("INSUFFICIENT_EFFECTIVE_SUPPORT",result["blockers"])
        rows[-1]["fingerprints"]["session"] = rows[0]["fingerprints"]["session"]
        self.assertIn("SHARED_SESSION_OR_TEMPLATE_ACROSS_CAPTURE_GROUPS",
                      holdout_report([ref], rows)["blockers"])
        with self.assertRaisesRegex(ValueError,"duplicate evaluation unit"):
            holdout_report([ref], [rows[0],rows[0]])

    def test_prospective_roles_are_reproducible(self):
        rows = [lineage(f"development-{i}","TRAIN",day=i+1) for i in range(12)]
        self.assertEqual(assign_development(rows),assign_development(list(reversed(rows))))
        self.assertGreater(len({row["role"] for row in assign_development(rows)}),1)
        with self.assertRaisesRegex(ValueError,"prospective development"):
            assign_development([lineage("exposure")])

    def test_custodian_digest_binding_with_numeric_mock(self):
        refs = [lineage("reference")]
        batch = [lineage(f"{gate}-{label}","INDEPENDENT_TEST",gate,label,2)
                 for gate in ("G03","G06") for label in ("BENIGN","POSITIVE")]
        with TemporaryDirectory() as folder:
            reference, holdout, dossier, seal, protocol = [
                Path(folder) / name for name in ("ref","batch","approval","seal","protocol")]
            for path, rows in ((reference,refs),(holdout,batch)):
                path.write_text("".join(json.dumps(row)+"\n" for row in rows))
            artifacts = [refs[0]["source_artifact_sha256"]]
            protocol.write_text(json.dumps({"registered_exposure_artifact_sha256":artifacts}))
            doc = dict(exposure_reference_sha256=sha(reference), holdout_lineage_sha256=sha(holdout),
                       raw_corpus_commitment=digest("no real corpus"), namespace=batch[0]["fingerprints"]["namespace"],
                       permissions=[batch[0]["permission_ref"]], adjudications=[batch[0]["adjudication_ref"]],
                       exposure_artifact_sha256=artifacts, scope_review_ref=digest("scope"),
                       near_method_ref=digest("near"), privacy_review_ref=digest("privacy"),
                       representativeness_review_ref=digest("distribution"))
            args = ["p07_seal_holdout.py","seal","--reference",str(reference),"--holdout",str(holdout),
                    "--approval",str(dossier),"--out",str(seal)]
            with (patch("sys.argv",args), patch("builtins.print"),
                  patch("p07_seal_holdout.PINNED_PROTOCOL",protocol),
                  patch("p07_seal_holdout.MINIMUM",{"BENIGN":1,"POSITIVE":1})):
                dossier.write_text(json.dumps({**doc,"holdout_lineage_sha256":digest("wrong")}))
                with self.assertRaises(SystemExit), patch("sys.stderr"):
                    main()
                self.assertFalse(seal.exists())
                dossier.write_text(json.dumps(doc))
                main()
            self.assertEqual(json.loads(seal.read_text())["holdout_evaluation_runs"],0)


if __name__ == "__main__":
    unittest.main()
