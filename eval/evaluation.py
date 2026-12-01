"""Evaluate the synthetic cases through the real SQLite sync workflow."""

import argparse
import json
import random
import runpy
import shutil
from collections import Counter, defaultdict
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory

from .baselines import compare_baselines
from .links import IdentityReview, IdentitySplit, sync_links
from .preview import preview_sync
from .records import Record, load_run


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
    if expected == "review_without_suggestion":
        return decision.needs_review and decision.value is None and decision.suggested_value is None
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


def _evaluate_case(case, result):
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
    return {
        "id": case["id"], "why": case["why"], "failures": failures,
        "expected": case["link"], "observed": observed, "field_count": len(case["fields"]),
    }


def _contact_groups(result):
    groups = defaultdict(list)
    for uid, contact_id in result.links.items():
        groups[contact_id].append(uid)
    return groups


def _comparison_snapshot(result):
    """Compare by source-record membership across databases with different contact IDs."""
    fields = {
        frozenset(source_ids): {decision.field: decision for decision in result.fields_by_contact[contact_id]}
        for contact_id, source_ids in _contact_groups(result).items()
    }
    reviews = {(d.sf_id, d.hs_id): d for d in result.reviews}
    groups_to_review = {frozenset(group) for group in result.review_groups}
    return fields, reviews, groups_to_review


def _preview_matches_run(preview, before, after):
    summary, rows = preview
    old_fields = {(contact_id, d.field): d for contact_id, fields in before.fields_by_contact.items() for d in fields}
    changes = []
    for contact_id, members in _contact_groups(after).items():
        source_ids = tuple(sorted(members))
        added = tuple(uid for uid in source_ids if uid not in before.links)
        if added:
            action = "Add link" if contact_id in before.fields_by_contact else "New contact"
            changes.append((action, source_ids, added, "", None, None, ""))
        for decision in after.fields_by_contact[contact_id]:
            old = old_fields.get((contact_id, decision.field))
            if decision.needs_review:
                action = "Field review"
            elif old and (old.value, old.needs_review, old.reviewed) != (
                decision.value, decision.needs_review, decision.reviewed
            ):
                action = "Update field"
            else:
                continue
            changes.append((action, source_ids, (), decision.field,
                            old.value if old else None, decision.value, ""))

    for review in after.reviews:
        ids = tuple(sorted(uid for uid in (review.sf_id, review.hs_id) if uid))
        changes.append(("Identity review", ids, (), "", None, None, review.rule))

    proposed = Counter((row.action, row.source_ids, row.added_ids, row.field, row.before, row.after, row.rule)
                       for row in rows)
    return summary == after.summary() and proposed == Counter(changes)


def _check_id_stability(database, sf, hs):
    sf_id = sync_links(database, [sf], []).links[sf.uid]
    hs_id = sync_links(database, [], [hs]).links[hs.uid]
    merged = sync_links(database, [sf], [hs], IdentityReview(sf.uid, hs.uid, True))
    original = merged.links[sf.uid]
    split = sync_links(database, [sf], [hs], split=IdentitySplit(original, hs.uid))
    updated_sf = replace(sf, email="updated@example.test", phone="+1 415 555 0198")
    updated_hs = replace(hs, email=updated_sf.email, phone=updated_sf.phone)
    updated = sync_links(database, [updated_sf], [updated_hs])
    return {
        "Merge keeps the Salesforce contact ID": (
            sf_id != hs_id and merged.links == {sf.uid: sf_id, hs.uid: sf_id}
        ),
        "Split keeps the original ID for the remaining record": (
            split.links[sf.uid] == original and split.links[hs.uid] not in {original, hs_id}
        ),
        "Split holds after the email and phone change": (
            updated.links == split.links and updated.changed_rows == 2
            and updated.created_contacts == updated.created_links == 0
        ),
    }


def _check_missing_row(database, sf, hs):
    first = sync_links(database, [sf], [hs])
    missing = sync_links(database, [sf], [])
    returned = sync_links(database, [sf], [hs])
    return {
        "Missing CRM record is flagged": (
            missing.omitted_source_ids == {hs.uid}
            and missing.links == {sf.uid: first.links[sf.uid]}
        ),
        "Returning CRM record keeps its saved contact ID": (
            returned.links == first.links and returned.changed_source_ids == {hs.uid}
            and returned.omitted_rows == 0 and returned.created_contacts == returned.created_links == 0
        ),
    }


def evaluate():
    with TemporaryDirectory() as directory:
        root = Path(directory)
        script = root / "generate_data.py"
        shutil.copyfile(DATA / script.name, script)
        runpy.run_path(str(script))
        database = root / "evaluation.sqlite3"
        exports = root / "data"
        run1_exports = load_run(exports, "run1")
        first = sync_links(database, *run1_exports)
        id_checks = _check_id_stability(root / "id-checks.sqlite3", run1_exports[0][0], run1_exports[1][0])
        missing_checks = _check_missing_row(
            root / "missing-row.sqlite3", run1_exports[0][0], run1_exports[1][0]
        )
        run2_exports = load_run(exports, "run2")
        saved_database = database.read_bytes()
        preview = preview_sync(database, *run2_exports)
        preview_is_read_only = database.read_bytes() == saved_database
        second = sync_links(database, *run2_exports)
        replay = sync_links(database, *run2_exports)
        fresh = sync_links(root / "fresh.sqlite3", *run2_exports)
        rng = random.Random(22)
        shuffled_exports = [rng.sample(records, len(records)) for records in run2_exports]
        shuffled = sync_links(root / "shuffled.sqlite3", *shuffled_exports)
        truth = json.loads((exports / "ground_truth.json").read_text(encoding="utf-8"))
        expected = json.loads((exports / "expected_incremental.json").read_text(encoding="utf-8"))

    results = {1: first, 2: second}
    case_definitions = json.loads((DATA / "eval_cases.json").read_text(encoding="utf-8"))
    cases = [_evaluate_case(case, results[case["run"]]) for case in case_definitions]

    incorrect_merges = []
    for run, result in results.items():
        for source_ids in _contact_groups(result).values():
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
        "Incremental Run 2 matches a fresh import": (
            _comparison_snapshot(second) == _comparison_snapshot(fresh)
        ),
        "Shuffling rows gives the same results": (
            _comparison_snapshot(shuffled) == _comparison_snapshot(fresh)
        ),
        "Dry run leaves the database untouched": preview_is_read_only,
        "Dry run matches every saved change and review": _preview_matches_run(preview, first, second),
        **id_checks,
        **missing_checks,
    }
    baselines = compare_baselines(*run2_exports, truth, second)
    return cases, incorrect_merges, checks, (first.summary(), second.summary(), replay.summary()), baselines


def evaluate_holdout():
    directory = DATA / "holdout"
    with TemporaryDirectory() as temp:
        result = sync_links(Path(temp) / "holdout.sqlite3", *load_run(directory))
    cases = json.loads((directory / "cases.json").read_text(encoding="utf-8"))
    return [_evaluate_case(case, result) for case in cases]


def evaluate_testbench():
    case_definitions = json.loads((DATA / "testbench_cases.json").read_text(encoding="utf-8"))
    cases = []
    with TemporaryDirectory() as temp:
        for case in case_definitions:
            records = {}
            for source, default_day in (("sf", 0), ("hs", 1)):
                changes = case.get(source, {})
                if changes is None:
                    records[source] = []
                    continue
                values = {
                    "first": "Riona", "last": "Thalen", "email": "riona.thalen@quillhaven.example",
                    "phone": "415-555-0110", "title": "Sales Director", "company": "Quillhaven Supply",
                    "optout": False, **changes,
                }
                modified = datetime(2026, 10, 1, tzinfo=timezone.utc) + timedelta(
                    days=values.pop("day", default_day)
                )
                records[source] = [Record(f"{source}:{case['id']}", source, modified=modified, **values)]
            sf, hs = records["sf"], records["hs"]
            result = sync_links(Path(temp) / (case["id"] + ".sqlite3"), sf, hs)
            definition = {
                **case, "fields": case.get("fields", {}),
                "pair": [sf[0].uid if sf else None, hs[0].uid if hs else None],
            }
            cases.append(_evaluate_case(definition, result))
    return cases


def evaluate_report():
    cases, incorrect_merges, checks, summaries, baselines = evaluate()
    return cases, incorrect_merges, checks, summaries, evaluate_holdout(), baselines, evaluate_testbench()


def _print_cases(cases):
    for case in cases:
        status = "FAIL" if case["failures"] else "PASS"
        print(f"{status} {case['id']}  {case['why']}")
        for failure in case["failures"]:
            print(f"  {failure}")


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    cases, incorrect_merges, checks, summaries, holdout, baselines, testbench = evaluate_report()
    _print_cases(cases)
    for label, passed in checks.items():
        print(f"{'PASS' if passed else 'FAIL'}  {label}")
    for label, summary in zip(("Run 1", "Run 2", "Run 2 replay"), summaries):
        print(f"{label}: " + ", ".join(f"{count} {metric.lower()}" for metric, count in summary.items()))
    print(f"{sum(not case['failures'] for case in cases)}/{len(cases)} cases passed.")
    print(f"Incorrect merges: {len(incorrect_merges)}")
    for merge in incorrect_merges:
        print(f"  Run {merge['run']}: {' / '.join(merge['source_ids'])}")
    print("\nHoldout cases")
    _print_cases(holdout)
    print(f"{sum(not case['failures'] for case in holdout)}/{len(holdout)} holdout cases passed.")
    print("\n20-case testbench")
    _print_cases(testbench)
    print(f"{sum(not case['failures'] for case in testbench)}/{len(testbench)} testbench cases passed.")
    print("\nMatching baselines (synthetic Run 2)")
    for baseline in baselines:
        print(f"{baseline['matcher']}: {len(baseline['incorrect_merges'])} wrong merges, "
              f"{len(baseline['missed_links'])} missed links")
    return int(any(case["failures"] for case in cases + testbench)
               or bool(incorrect_merges) or not all(checks.values()))


if __name__ == "__main__":
    raise SystemExit(main())
