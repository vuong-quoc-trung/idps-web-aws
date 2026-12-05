"""Compute the R2 pre-fit verdict from aggregate evidence only."""

from itertools import combinations

ROLE_DENOMINATORS = {"TRAIN": 399019, "VALIDATION": 1325, "CAL_FIT": 3627, "CAL_OP": 1090}
FIXTURE_COUNTS = {
    "p07b": 1086, "previous_additional": 3, "unicode_boundaries": 7, "non_utf8": 7, "invalid": 7,
}


def prefit(census, parity, schema):
    counts = parity["cases"]
    privacy = parity["privacy"]
    pair_keys = {f"{a}|{b}" for a, b in combinations(ROLE_DENOMINATORS, 2)}
    coverage = {
        role: census["projected_by_role"][role] / n for role, n in ROLE_DENOMINATORS.items()
    }
    checks = {
        "zero_overlap_with_exact_uri100_prefix": (
            census["frozen_uri100_prefix_exact"] is True and set(census["overlap"]) == pair_keys
            and all(n == 0 for n in census["overlap"].values())
        ),
        "coverage_at_least_99_percent_on_frozen_denominators": (
            census["rows_by_role"] == ROLE_DENOMINATORS and all(.99 <= value <= 1 for value in coverage.values())
        ),
        "fixture_parity_without_nfc": (
            schema["extension"]["normalization"] == "NONE" and census["dimension"] == schema["dimension"]
            and parity["abi"] == schema["id"] and parity["dimension"] == schema["dimension"]
            and parity["p07b_unicode_total"] == 316 and parity["p07b_unicode_python_abstain"] == 0
            and parity["p07b_unicode_rust_abstain"] == 0 and parity["non_utf8_oracles_matched"] == 7
            and set(counts) == set(FIXTURE_COUNTS)
            and all(row["inputs"] == row["full_vector_and_disposition_exact"] == FIXTURE_COUNTS[key]
                    and row["rust_scored"] == (0 if key == "invalid" else FIXTURE_COUNTS[key])
                    for key, row in counts.items())
        ),
        "privacy_fixture": (
            privacy["concrete_uri_text_exported"] is False
            and privacy["protected_key_value_pairs_invariant"] == privacy["protected_key_value_pairs_tested"] == 3
            and privacy["free_text_extension_invariant"] is True
            and privacy["free_text_uri100_invariant"] is True
            and privacy["same_shape_free_text_extension_invariant"] is True
            and privacy["same_shape_free_text_uri100_invariant"] is True
        ),
        "fresh_panel_requalified": census["fresh"]["passed"] is True,
    }
    return {
        "checks": checks,
        "coverage_by_split": coverage,
        "passed": all(checks.values()),
        "holdout_evaluation_runs": 0,
    }
