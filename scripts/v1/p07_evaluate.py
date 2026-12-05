"""Offline evaluator for adjudicated labels and already computed predictions."""
import argparse
from collections import Counter
import json
import math
import random
from pathlib import Path

from scipy.stats import beta

from p07_seal_holdout import parse_json, read_rows

METRICS = ("recall", "precision", "fpr", "accuracy", "balanced_accuracy", "f1")
INCOMPLETE = {"MISSING", "ERROR", "ABSTAIN", "LATE", "CONFLICT", "PENDING"}


def ratio(n, d):
    return n / d if d else None


def proportion(n, d):
    return {"numerator": n, "denominator": d, "value": ratio(n, d)}


def exact(n, d):
    if not d:
        return None
    return [float(beta.ppf(.025, n, d - n + 1)) if n else 0.,
            float(beta.ppf(.975, n + 1, d - n)) if n < d else 1.]


def stats(cm):
    tp, tn, fp, fn = (cm[k] for k in ("tp", "tn", "fp", "fn"))
    correct = tp + tn
    recall, specificity = ratio(tp, tp + fn), ratio(tn, tn + fp)
    return dict(recall=recall, precision=ratio(tp, tp + fp), fpr=ratio(fp, tn + fp),
                accuracy=ratio(correct, correct + fp + fn),
                balanced_accuracy=(recall + specificity) / 2 if recall is not None and specificity is not None else None,
                f1=ratio(2 * tp, 2 * tp + fp + fn))


def quantile(values, p):
    values = sorted(values)
    i = p * (len(values) - 1)
    low, high = math.floor(i), math.ceil(i)
    return values[low] + (i - low) * (values[high] - values[low])


def matrix(rows, end_to_end, replicates, seed):
    by_group = {}
    for row in rows:
        positive = row["label"] == "POSITIVE"
        prediction = row["predicted"] is True if end_to_end else row["predicted"]
        key = ("tp" if prediction else "fn") if positive else ("fp" if prediction else "tn")
        by_group.setdefault(row["group"], Counter())[key] += 1
    groups = [by_group[group] for group in sorted(by_group, key=str)]
    totals = sum(groups, Counter())
    tp, tn, fp, fn = (totals[k] for k in ("tp", "tn", "fp", "fn"))
    ci = dict(recall=exact(tp, tp + fn), fpr=exact(fp, fp + tn),
              precision=exact(tp, tp + fp), accuracy=exact(tp + tn, tp + tn + fp + fn))
    draws = {k: [] for k in METRICS}
    if len(groups) > 1:
        rng = random.Random(seed)
        for _ in range(replicates):
            result = stats(sum(rng.choices(groups, k=len(groups)), Counter()))
            for key, value in result.items():
                if value is not None:
                    draws[key].append(value)
    cluster = {k: [quantile(v, .025), quantile(v, .975)] if v else None for k, v in draws.items()}
    return {"counts": dict(tp=tp, tn=tn, fp=fp, fn=fn), **stats(totals),
            "groups": len(groups), "intervals_95": {"exact_binomial": ci, "cluster_bootstrap": cluster,
                                                   "defined_replicates": {k: len(v) for k, v in draws.items()}}}


def calibration(rows):
    bins = [[] for _ in range(10)]
    for row in rows:
        probability = row.get("probability")
        if probability is not None:
            bins[min(int(probability * 10), 9)].append((probability, row["label"] == "POSITIVE"))
    n = sum(map(len, bins))
    if not n:
        return {"n": 0, "brier": None, "ece_10_bins": None}
    return {
        "n": n, "brier": sum((p - y) ** 2 for band in bins for p, y in band) / n,
        "ece_10_bins": sum(abs(sum(p - y for p, y in band)) for band in bins) / n,
    }


def evaluate(rows, gate, replicates=2000, seed=70437):
    if gate not in ("G03", "G06") or not 1 <= replicates <= 10000:
        raise ValueError("invalid gate or replicate count")
    for row in rows:
        if row["label"] not in ("POSITIVE", "BENIGN"):
            raise ValueError("only adjudicated or explicitly scoped control labels are evaluable")
        probability = row.get("probability")
        if probability is not None and (type(probability) not in (int, float)
                                        or not math.isfinite(probability) or not 0 <= probability <= 1):
            raise ValueError("invalid probability")
        if type(row["observed"]) is not bool or type(row["target"]) is not bool:
            raise ValueError("observation and registered-population flags must be boolean")
        if row["scope"] not in ("IN_SCOPE", "OUTSIDE_SCOPE", "UNKNOWN_SCOPE"):
            raise ValueError("unknown scope")
        if row["predicted"] is not None and (type(row["predicted"]) is not bool or not row["observed"]
                                            or row["scope"] != "IN_SCOPE"):
            raise ValueError("invalid disposition for a usable prediction")
        complete = "SCORED" if gate == "G06" else "COMPLETE"
        if row["scope"] == "IN_SCOPE" and row["status"] not in INCOMPLETE | {complete}:
            raise ValueError("unknown in-scope outcome")
        if (row["predicted"] is not None) != (row["status"] == complete):
            raise ValueError("outcome and prediction presence disagree")
        if probability is not None and (gate != "G06" or row["predicted"] is None):
            raise ValueError("probability without a usable AI score")
        if row["scope"] != "IN_SCOPE" and row["status"] != row["scope"]:
            raise ValueError("outcome and scope disagree")
    target = [r for r in rows if r["target"]]
    eligible = [r for r in target if r["scope"] == "IN_SCOPE"]
    scored = [r for r in eligible if r["predicted"] is not None]
    end_to_end = matrix(target, True, replicates, seed)
    end_to_end["non_decision_rows"] = sum(r["predicted"] is None for r in target)
    return {
        "gate": gate, "n": len(target), "eligible": len(eligible),
        "observation_coverage": proportion(sum(r["observed"] for r in target), len(target)),
        "in_scope_observation_coverage": proportion(sum(r["observed"] for r in eligible), len(eligible)),
        "inference_availability": proportion(len(scored), len(eligible)) if gate == "G06" else None,
        "decision_availability": proportion(len(scored), len(eligible)),
        "outcomes": dict(Counter(r["status"] for r in target)),
        "in_scope": matrix(scored, False, replicates, seed),
        "end_to_end": end_to_end,
        "calibration": calibration(scored) if gate == "G06" else None,
        "population": "PANEL_ONLY_NO_DEPLOYMENT_PREVALENCE_ESTIMATE",
        "interval_note": "Exact binomial for four direct proportions. F1 and balanced accuracy use cluster bootstrap. End-to-end no decision counts as no alert.",
    }


def cli():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gate", choices=("G03", "G06"))
    parser.add_argument("lineage", type=Path)
    parser.add_argument("predictions", type=Path)
    parser.add_argument("--role", required=True)
    parser.add_argument("--unit", required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--replicates", type=int, default=2000)
    args = parser.parse_args()
    if args.role in ("INDEPENDENT_TEST", "EXCLUDED"):
        parser.error("this command scores development/control only; independent evaluation requires custodian release")
    lineage = [r for r in read_rows(args.lineage) if (r["gate"], r["role"], r["unit"], r["task"])
               == (args.gate, args.role, args.unit, args.task)]
    predictions = parse_json(args.predictions.read_text())
    if not isinstance(predictions, list) or not lineage:
        parser.error("need a nonempty lineage stratum and a prediction array")
    allowed = {"id", "observed", "status", "predicted", "probability"}
    for row in predictions:
        if (not isinstance(row, dict) or set(row) - allowed
                or not (allowed - {"probability"}) <= row.keys()
                or not isinstance(row["id"], str)):
            parser.error("invalid prediction fields or state")
    by_id = {r["id"]: r for r in predictions}
    keys = {r["sample_id"] for r in lineage}
    if len(keys) != len(lineage) or len({r["unit_id"] for r in lineage}) != len(lineage):
        parser.error("one row required per already reconciled evaluation unit")
    if len(by_id) != len(predictions) or by_id.keys() != keys:
        parser.error("one outcome required per admitted row, including unavailable outcomes")
    rows = [dict(by_id[r["sample_id"]], label=r["research_label"],
                 group=r["fingerprints"]["capture_group"], scope=r["in_scope"], target=True)
            for r in lineage]
    print(json.dumps(evaluate(rows, args.gate, replicates=args.replicates), indent=2, allow_nan=False))


if __name__ == "__main__":
    cli()
