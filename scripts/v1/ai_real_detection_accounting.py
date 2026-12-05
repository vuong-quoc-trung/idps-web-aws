"""Account for one frozen cohort from metadata-only JSON exports.

Supply a roster captured independently from the scorer and exports for one model
and time window. The input has four keys: roster, receipts, alerts, and schema.
Each roster row has request_id, leg, unicode, and eligible. Each receipt row has
request_id, status, and above_threshold (boolean for SCORED, otherwise null).
The alerts object has DB, API, CHROMIUM arrays with request_id and alert_id.
Request IDs are lowercase 32-character hex strings. Alert IDs are canonical
positive bigint strings. This command writes aggregate counts to stdout only.
The result measures coverage and delivery. It does not establish model quality.
"""

import argparse
from collections import Counter, defaultdict
import json
import re
import sys


SCHEMA = "websentinel-ai-cohort-accounting-v1"
LEGS = ("SIGNED", "DIRECT", "EDGE_NON_API")
SURFACES = ("DB", "API", "CHROMIUM")
RECEIPT_STATES = (
    "SCORED", "ABSTAIN", "INFERENCE_ERROR", "CONFLICT", "LATE",
    "MISSING", "PENDING", "UNKNOWN_SCOPE", "OUT_OF_SCOPE",
)
UNRESOLVED = {"MISSING", "PENDING", "UNKNOWN_SCOPE", "NO_RECEIPT"}
REQUEST_ID = re.compile(r"[0-9a-f]{32}")
ALERT_ID = re.compile(r"[1-9][0-9]{0,18}")


def require_keys(value, keys, label):
    if not isinstance(value, dict) or set(value) != set(keys):
        raise ValueError(f"Invalid fields for {label}")


def request_id(value):
    if not isinstance(value, str) or REQUEST_ID.fullmatch(value) is None:
        raise ValueError("Invalid request ID")
    return value


def rows(value, label):
    if not isinstance(value, list):
        raise ValueError(f"Expected rows for {label}")
    return value


def group_roster(value):
    grouped = defaultdict(list)
    for row in rows(value, "roster"):
        require_keys(row, ("request_id", "leg", "eligible", "unicode"), "roster row")
        leg, eligible, has_unicode = row["leg"], row["eligible"], row["unicode"]
        if leg not in LEGS or type(eligible) is not bool or type(has_unicode) is not bool:
            raise ValueError("Invalid roster scope")
        if leg == "EDGE_NON_API" and eligible:
            raise ValueError("Non-API request cannot be eligible")
        grouped[request_id(row["request_id"])].append((leg, eligible, has_unicode))
    return grouped


def group_receipts(value):
    grouped = defaultdict(list)
    for row in rows(value, "receipts"):
        require_keys(row, ("request_id", "status", "above_threshold"), "receipt row")
        status, above = row["status"], row["above_threshold"]
        if status not in RECEIPT_STATES:
            raise ValueError("Unknown receipt status")
        if (status == "SCORED" and type(above) is not bool) or (status != "SCORED" and above is not None):
            raise ValueError("Invalid threshold result for receipt")
        grouped[request_id(row["request_id"])].append((status, above))
    return grouped


def group_alerts(value):
    grouped = defaultdict(list)
    for row in rows(value, "alert surface"):
        require_keys(row, ("request_id", "alert_id"), "alert row")
        identifier = row["alert_id"]
        if (not isinstance(identifier, str) or ALERT_ID.fullmatch(identifier) is None
                or int(identifier) > 2**63 - 1):
            raise ValueError("Invalid alert ID")
        grouped[request_id(row["request_id"])].append(identifier)
    return grouped


def excess_rows(grouped):
    return sum(len(entries) - 1 for entries in grouped.values())


def distinct_rows(grouped):
    return {key: entries[0] for key, entries in grouped.items() if len(set(entries)) == 1}


def scope_report(requests):
    counts = Counter(status for status, _ in requests)
    eligible = len(requests)
    scored = counts["SCORED"]
    return {
        "eligible": eligible,
        "scored": scored,
        "above_threshold": sum(above is True for _, above in requests),
        "scoring_coverage": scored / eligible if eligible else None,
        "meets_99_percent": scored * 100 >= eligible * 99 if eligible else None,
        "unexplained_missing": sum(counts[status] for status in UNRESOLVED),
        "dispositions": dict(sorted(counts.items())),
    }


def alert_report(grouped, expected):
    # A repeated row or a reused persisted ID must not qualify as exact delivery.
    identifiers = Counter(alert for alerts in grouped.values() for alert in set(alerts))
    exact = {key: alerts[0] for key, alerts in grouped.items()
             if key in expected and len(alerts) == 1 and identifiers[alerts[0]] == 1}
    report = {
        "unique_requests": len(grouped),
        "duplicate_rows": excess_rows(grouped),
        "reused_alert_ids": sum(count > 1 for count in identifiers.values()),
        "missing_requests": len(expected - grouped.keys()),
        "unexpected_requests": len(grouped.keys() - expected),
    }
    return exact, report


def account(document):
    require_keys(document, ("schema", "roster", "receipts", "alerts"), "cohort")
    if document["schema"] != SCHEMA:
        raise ValueError("Unknown cohort schema")
    require_keys(document["alerts"], SURFACES, "alerts")
    roster = group_roster(document["roster"])
    receipts = group_receipts(document["receipts"])
    registry, outcomes = distinct_rows(roster), distinct_rows(receipts)
    samples = defaultdict(list)
    expected = set()
    for key, (leg, eligible, has_unicode) in registry.items():
        if not eligible:
            continue
        status, above = outcomes.get(key, ("RECEIPT_CONFLICT" if key in receipts else "NO_RECEIPT", None))
        samples["ALL"].append((status, above))
        samples[leg].append((status, above))
        if has_unicode:
            samples["UNICODE"].append((status, above))
        if above:
            expected.add(key)

    reports = {name: scope_report(samples[name]) for name in ("ALL", "SIGNED", "DIRECT", "UNICODE")}
    integrity = {
        "roster_duplicate_rows": excess_rows(roster),
        "roster_conflicting_requests": len(roster) - len(registry),
        "receipt_duplicate_rows": excess_rows(receipts),
        "receipt_conflicting_requests": len(receipts) - len(outcomes),
        "unknown_receipt_requests": len(receipts.keys() - roster.keys()),
        "unexpected_out_of_scope_receipts": sum(
            not eligible and key in receipts and outcomes.get(key) != ("OUT_OF_SCOPE", None)
            for key, (_, eligible, _) in registry.items()
        ),
        "eligible_marked_out_of_scope": reports["ALL"]["dispositions"].get("OUT_OF_SCOPE", 0),
    }
    exact_surfaces, surface_report = {}, {}
    for surface in SURFACES:
        exact_surfaces[surface], surface_report[surface] = alert_report(
            group_alerts(document["alerts"][surface]), expected
        )

    matched_ids = set.intersection(*(set(ids) for ids in exact_surfaces.values()))
    id_mismatches = sum(len({ids[key] for ids in exact_surfaces.values()}) != 1 for key in matched_ids)
    across = len(matched_ids) - id_mismatches
    alert_clean = all(
        not any(summary[key] for key in ("duplicate_rows", "reused_alert_ids",
                                         "missing_requests", "unexpected_requests"))
        for summary in surface_report.values()
    )
    reports["ALL"]["unassigned_roster_conflict_requests"] = integrity["roster_conflicting_requests"]
    gates = {
        "scoring_coverage": reports["ALL"]["meets_99_percent"] is True
        and all(reports[leg]["meets_99_percent"] is True for leg in LEGS[:2])
        and integrity["roster_conflicting_requests"] == 0,
        "zero_unexplained_missing": reports["ALL"]["unexplained_missing"] == 0
        and reports["ALL"]["eligible"] > 0 and integrity["roster_conflicting_requests"] == 0,
        "unicode_scoring_observed_without_abstain": reports["UNICODE"]["scored"] > 0
        and reports["UNICODE"]["dispositions"].get("ABSTAIN", 0) == 0,
        "input_integrity": not any(integrity.values()),
        "all_alerts_visible": across == len(expected) and alert_clean if expected else None,
    }
    return {
        "schema": SCHEMA,
        "roster_requests": len(roster),
        "not_eligible_requests": sum(not eligible for _, eligible, _ in registry.values()),
        "groups": reports,
        "integrity": integrity,
        "alerts": {
            "eligible_above_threshold": len(expected),
            "unique_confirmed_all_surfaces": across,
            "alert_id_mismatches_across_surfaces": id_mismatches,
            "confirmed_fraction": across / len(expected) if expected else None,
            "surfaces": surface_report,
        },
        "gates": gates,
        "ready": all(value is True for value in gates.values()),
    }


def unique_json_object(fields):
    result = dict(fields)
    if len(result) != len(fields):
        raise ValueError("Duplicate JSON object key")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=argparse.FileType("r", encoding="utf-8"),
                        help="Sanitized cohort JSON file, or - for stdin")
    args = parser.parse_args()
    try:
        report = account(json.load(args.file, object_pairs_hook=unique_json_object))
    except (ValueError, OSError) as error:
        # Data parsing exceptions can contain arbitrary raw input.
        print(f"Invalid sanitized cohort input ({type(error).__name__})", file=sys.stderr)
        raise SystemExit(2) from None
    print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    raise SystemExit(0 if report["ready"] else 1)


if __name__ == "__main__":
    main()
