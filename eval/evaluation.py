"""Evaluate the synthetic cases through the real SQLite sync workflow."""

import argparse
import json
import runpy
import shutil
from collections import defaultdict
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory

from .links import sync_links
from .records import load_run


DATA = Path(__file__).resolve().parents[1] / "data"


def _identity_result(result, sf, hs):
    if sf and hs:
        if result.links.get(sf) and result.links[sf] == result.links.get(hs):
            return "match"
    else:
        uid = sf or hs
        opposite = "hs:" if sf else "sf:"
        if uid in result.links and any(
            partner.startswith(opposite) and contact_id == result.links[uid]
            for partner, contact_id in result.links.items()
        ):
            return "match"
    if any((sf is None or d.sf_id == sf) and (hs is None or d.hs_id == hs) for d in result.reviews):
        return "review"
    return "no_match"


def _check_field(decision, expected):
    if expected == "review":
        return decision.needs_review and decision.value is None
    if expected == "no_conflict":
        return not decision.needs_review and len(decision.usable_values) > 1 and decision.value is not None
    if expected == "fill_gap":
        return (not decision.needs_review and len(decision.usable_values) == 1
                and decision.source_id in decision.usable_values)
    if expected == "true_wins":
        return decision.value is True and set(decision.usable_values.values()) == {True, False}
    if expected == "keep_sf_personal_do_not_adopt_shared":
        return (decision.source_id is not None and decision.source_id.startswith("sf:")
                and all(uid.startswith("sf:") for uid in decision.usable_values))
    if expected.startswith("suggest_for_review:"):
        source = expected.split(":")[1]
        return (decision.needs_review and decision.value is None
                and bool(decision.suggested_source and decision.suggested_source.startswith(source + ":")))
    raise ValueError(f"Unknown field expectation: {expected}")


def evaluate():
    with TemporaryDirectory() as directory:
        root = Path(directory)
        script = root / "generate_data.py"
        shutil.copyfile(DATA / script.name, script)
        runpy.run_path(str(script))
        database = root / "evaluation.sqlite3"
        exports = root / "data"
        first = sync_links(database, *load_run(exports, "run1"))
        second = sync_links(database, *load_run(exports, "run2"))
        replay = sync_links(database, *load_run(exports, "run2"))
        truth = json.loads((exports / "ground_truth.json").read_text(encoding="utf-8"))
        expected = json.loads((exports / "expected_incremental.json").read_text(encoding="utf-8"))

    results = {1: first, 2: second}
    cases = []
    for case in json.loads((DATA / "eval_cases.json").read_text(encoding="utf-8")):
        result = results[case["run"]]
        sf, hs = case["pair"]
        observed = _identity_result(result, sf, hs)
        failures = []
        if observed != case["link"]:
            failures.append(f"Expected identity outcome {case['link']}; got {observed}.")
        decisions = {d.field: d for d in result.fields_by_contact.get(result.links.get(sf or hs), ())}
        for field, expectation in case["fields"].items():
            decision = decisions.get("optout" if field == "opt_out" else field)
            if decision is None or not _check_field(decision, expectation):
                failures.append(f"{field}: expected {expectation}; got {decision!r}.")
        cases.append({
            "id": case["id"], "why": case["why"], "failures": failures,
            "expected": case["link"], "observed": observed, "field_count": len(case["fields"]),
        })

    incorrect_merges = []
    for run, result in results.items():
        groups = defaultdict(list)
        for uid, contact_id in result.links.items():
            groups[contact_id].append(uid)
        for source_ids in groups.values():
            for left, right in combinations(sorted(source_ids), 2):
                if truth[left] != truth[right]:
                    incorrect_merges.append({"run": run, "source_ids": [left, right]})

    initial = expected["run1_expected_processed"]
    checks = {
        "Run 1 sees both full exports": (
            sum(uid.startswith("sf:") for uid in first.changed_source_ids) == initial["salesforce"]
            and sum(uid.startswith("hs:") for uid in first.changed_source_ids) == initial["hubspot"]
        ),
        "Run 2 processes the expected source IDs": (
            second.changed_source_ids == set(expected["run2_expected_processed"])
            and second.unchanged_rows == expected["run2_expected_untouched_count"]
        ),
        "Run 2 keeps previously saved contact IDs": all(
            second.links.get(uid) == contact_id for uid, contact_id in first.links.items()
        ),
        "Replay preserves links, fields, and reviews": (
            (replay.changed_rows, replay.created_contacts, replay.created_links, replay.updated_contacts)
            == (0, 0, 0, 0)
            and replay.links == second.links and replay.fields_by_contact == second.fields_by_contact
            and replay.reviews == second.reviews
        ),
    }
    return cases, incorrect_merges, checks, (first.summary(), second.summary(), replay.summary())


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    cases, incorrect_merges, checks, summaries = evaluate()
    for case in cases:
        status = "FAIL" if case["failures"] else "PASS"
        print(f"{status} {case['id']}  {case['why']}")
        for failure in case["failures"]:
            print(f"  {failure}")
    for label, passed in checks.items():
        print(f"{'PASS' if passed else 'FAIL'}  {label}")
    for label, summary in zip(("Run 1", "Run 2", "Run 2 replay"), summaries):
        print(f"{label}: " + ", ".join(f"{count} {metric.lower()}" for metric, count in summary.items()))
    print(f"{sum(not case['failures'] for case in cases)}/{len(cases)} cases passed.")
    print(f"Incorrect merges: {len(incorrect_merges)}")
    for merge in incorrect_merges:
        print(f"  Run {merge['run']}: {' / '.join(merge['source_ids'])}")
    return int(any(case["failures"] for case in cases) or bool(incorrect_merges) or not all(checks.values()))


if __name__ == "__main__":
    raise SystemExit(main())
