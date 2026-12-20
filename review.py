"""Offline reviewer for synthetic one-to-one pipelines."""
import argparse
import json
import re
import sys
from pathlib import Path

FIELDS = ("run_id", "orchestrator", "validation", "input_rows", "output_rows")
STATES = {"orchestrator": ("SUCCEEDED", "FAILED"), "validation": ("PASS", "FAILED")}


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON key")
    return obj


def extract(raw):
    obj = json.loads(raw, object_pairs_hook=unique)
    if not isinstance(obj, dict) or obj.get("schema") != "run/v1":
        raise ValueError("expected a run/v1 object")
    if set(obj).difference(FIELDS, {"schema"}):
        raise ValueError("unexpected field in run/v1")
    evidence = {key: obj.get(key) for key in FIELDS}
    for key, value in evidence.items():
        if value is None:
            continue
        if key == "run_id":
            valid = isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value)
        elif key in STATES:
            valid = value in STATES[key]
        else:
            valid = type(value) is int and 0 <= value <= 2**63 - 1
        if not valid:
            raise ValueError(f"invalid {key}")
    return evidence


def validate(evidence):
    missing = [key for key in FIELDS if evidence[key] is None]
    failures = []
    if evidence["validation"] == "FAILED":
        failures.append("validation_failed")
    before, after = evidence["input_rows"], evidence["output_rows"]
    if None not in (before, after) and before != after:
        failures.append("row_mismatch")
    success = evidence["orchestrator"] == "SUCCEEDED"
    if failures:
        return "FAILED", missing, failures
    if missing or not success:
        return "UNKNOWN", missing, []
    return "PASS", [], []


def report(evidence, decision):
    outcome, missing, findings = decision
    state = evidence["orchestrator"]
    if state == "FAILED":
        findings = findings + ["orchestrator_failed"]
    if state == "SUCCEEDED" and outcome == "FAILED":
        findings = findings + ["success_conflict"]
    reads = {
        "validation_failed": "Read the failed validation checks.",
        "row_mismatch": "Compare source and destination row counts.",
        "orchestrator_failed": "Inspect the terminal execution record.",
        "success_conflict": "Compare the completion record with the output checks.",
    }
    recommendations = [reads[item] for item in findings]
    recommendations.extend(f"Check the run record for {key}." for key in missing)
    return dict(schema="review/v1", outcome=outcome, evidence=evidence,
                missing=missing, findings=findings, recommendations=recommendations)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path)
    args = parser.parse_args()
    try:
        evidence = extract(args.record.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as error:
        print(f"Invalid input: {error}", file=sys.stderr)
        return 2
    print(json.dumps(report(evidence, validate(evidence)), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
