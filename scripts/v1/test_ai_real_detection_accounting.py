"""Exercises offline metadata accounting with inert synthetic IDs only."""

import unittest

from ai_real_detection_accounting import SCHEMA, SURFACES, account, unique_json_object


def rid(n):
    return f"{n:032x}"


def roster(n, leg, *, unicode=False, eligible=True):
    return dict(request_id=rid(n), leg=leg, unicode=unicode, eligible=eligible)


def receipt(n, status="SCORED", above=False):
    return dict(request_id=rid(n), status=status, above_threshold=above if status == "SCORED" else None)


def alert(n, value="1"):
    return dict(request_id=rid(n), alert_id=value)


def cohort():
    return dict(schema=SCHEMA, roster=[roster(1, "SIGNED"), roster(2, "DIRECT", unicode=True)],
                receipts=[receipt(1, above=True), receipt(2)],
                alerts={name: [alert(1, "9007199254740993")] for name in SURFACES})


class AccountTest(unittest.TestCase):
    def test_exact_delivery_and_unicode_scope(self):
        report = account(cohort())
        self.assertTrue(report["ready"])
        self.assertEqual(report["groups"]["ALL"]["scoring_coverage"], 1)
        self.assertEqual(report["groups"]["UNICODE"]["scored"], 1)
        self.assertEqual(report["alerts"]["confirmed_fraction"], 1)
        self.assertNotIn(rid(1), str(report))
        self.assertNotIn("9007199254740993", str(report))

    def test_no_receipt_abstain_and_outside_scope_are_distinct(self):
        data = cohort()
        data["roster"] += [roster(3, "DIRECT", unicode=True), roster(4, "DIRECT"), roster(5, "EDGE_NON_API", eligible=False)]
        data["receipts"][1] = receipt(2, "ABSTAIN")
        data["receipts"] += [receipt(4, "MISSING"), receipt(5, "OUT_OF_SCOPE")]
        report = account(data)
        self.assertEqual(report["groups"]["ALL"]["eligible"], 4)
        self.assertEqual(report["groups"]["DIRECT"]["dispositions"], {"ABSTAIN": 1, "NO_RECEIPT": 1, "MISSING": 1})
        self.assertEqual(report["groups"]["ALL"]["unexplained_missing"], 2)
        self.assertEqual(report["groups"]["UNICODE"]["scoring_coverage"], 0)
        self.assertFalse(report["ready"])

    def test_exact_replay_is_counted_and_conflict_never_receives_score_credit(self):
        data = cohort()
        data["roster"].append(roster(2, "DIRECT", unicode=True))
        data["receipts"] += [receipt(1, above=True), receipt(2, "ABSTAIN"), receipt(42)]
        report = account(data)
        self.assertEqual(report["groups"]["ALL"]["scored"], 1)
        self.assertEqual(report["groups"]["DIRECT"]["dispositions"], {"RECEIPT_CONFLICT": 1})
        self.assertEqual(report["integrity"]["roster_duplicate_rows"], 1)
        self.assertEqual(report["integrity"]["receipt_duplicate_rows"], 2)
        self.assertEqual(report["integrity"]["receipt_conflicting_requests"], 1)
        self.assertEqual(report["integrity"]["unknown_receipt_requests"], 1)
        self.assertFalse(report["ready"])

    def test_same_alert_id_must_reach_all_surfaces_exactly_once(self):
        data = cohort()
        data["alerts"]["CHROMIUM"][0]["alert_id"] = "9007199254740994"
        report = account(data)
        self.assertEqual(report["alerts"]["alert_id_mismatches_across_surfaces"], 1)
        self.assertEqual(report["alerts"]["confirmed_fraction"], 0)
        self.assertFalse(report["ready"])
        data["alerts"]["CHROMIUM"] = [alert(1, "9007199254740993"), alert(1, "9007199254740993")]
        self.assertEqual(account(data)["alerts"]["surfaces"]["CHROMIUM"]["duplicate_rows"], 1)

    def test_alert_id_reused_for_a_different_request_is_not_delivery(self):
        data = cohort()
        data["alerts"]["API"].append(alert(2, "9007199254740993"))
        report = account(data)
        self.assertEqual(report["alerts"]["surfaces"]["API"]["reused_alert_ids"], 1)
        self.assertEqual(report["alerts"]["surfaces"]["API"]["unexpected_requests"], 1)
        self.assertFalse(report["gates"]["all_alerts_visible"])

    def test_combined_threshold_has_exact_denominator(self):
        data = cohort()
        data["roster"] += [roster(n, "DIRECT") for n in range(3, 101)]
        data["receipts"] += [receipt(n) for n in range(3, 100)] + [receipt(100, "ABSTAIN")]
        report = account(data)
        self.assertTrue(report["groups"]["ALL"]["meets_99_percent"])
        self.assertFalse(report["groups"]["DIRECT"]["meets_99_percent"])
        self.assertFalse(report["gates"]["scoring_coverage"])
        self.assertFalse(report["ready"])
        data["roster"].append(roster(101, "DIRECT"))
        data["receipts"].append(receipt(101))
        self.assertTrue(account(data)["ready"])
        data["receipts"][1] = receipt(2, "ABSTAIN")
        self.assertFalse(account(data)["gates"]["scoring_coverage"])

    def test_empty_alert_denominator_does_not_pass(self):
        data = cohort()
        data["receipts"][0]["above_threshold"] = False
        data["alerts"] = {name: [] for name in SURFACES}
        report = account(data)
        self.assertIsNone(report["alerts"]["confirmed_fraction"])
        self.assertIsNone(report["gates"]["all_alerts_visible"])
        self.assertFalse(report["ready"])
        data["roster"] = []
        data["receipts"] = []
        report = account(data)
        self.assertIsNone(report["groups"]["ALL"]["scoring_coverage"])
        self.assertFalse(report["gates"]["zero_unexplained_missing"])
        self.assertFalse(report["ready"])

    def test_absent_or_unscored_unicode_is_not_qualified(self):
        data = cohort()
        data["roster"][1]["unicode"] = False
        report = account(data)
        self.assertIsNone(report["groups"]["UNICODE"]["scoring_coverage"])
        self.assertFalse(report["gates"]["unicode_scoring_observed_without_abstain"])
        self.assertFalse(report["ready"])
        data["roster"][1]["unicode"] = True
        data["receipts"][1] = receipt(2, "OUT_OF_SCOPE")
        report = account(data)
        self.assertEqual(report["groups"]["UNICODE"]["eligible"], 1)
        self.assertFalse(report["gates"]["unicode_scoring_observed_without_abstain"])
        self.assertFalse(report["ready"])

    def test_ambiguous_roster_does_not_improve_coverage(self):
        data = cohort()
        data["roster"].append(roster(2, "SIGNED", unicode=True))
        report = account(data)
        self.assertEqual(report["integrity"]["roster_conflicting_requests"], 1)
        self.assertFalse(report["gates"]["scoring_coverage"])
        self.assertFalse(report["gates"]["zero_unexplained_missing"])

    def test_rejects_unexpected_fields_and_noncanonical_ids(self):
        data = cohort()
        data["receipts"][0]["uri"] = "example"
        with self.assertRaisesRegex(ValueError, "Invalid fields"):
            account(data)
        data = cohort()
        data["alerts"]["CHROMIUM"][0]["alert_id"] = 9007199254740993
        with self.assertRaisesRegex(ValueError, "Invalid alert ID"):
            account(data)
        with self.assertRaisesRegex(ValueError, "Duplicate JSON"):
            unique_json_object([("status", "ABSTAIN"), ("status", "SCORED")])

    def test_rejects_malformed_enums_and_threshold_results(self):
        for subfield, value in (("status", []), ("status", "unrecognized"), ("above_threshold", 1)):
            with self.subTest(subfield=subfield, value=value):
                data = cohort()
                data["receipts"][0][subfield] = value
                with self.assertRaises(ValueError):
                    account(data)
        data = cohort()
        data["roster"][0]["leg"] = "unrecognized"
        with self.assertRaisesRegex(ValueError, "Invalid roster scope"):
            account(data)


if __name__ == "__main__":
    unittest.main()
