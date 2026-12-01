"""Generate fictional CRM exports and sync them into a new test database."""

import argparse
import csv
import json
import random
import secrets
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import mkdtemp

from eval.links import sync_links
from eval.records import HUBSPOT_FIELDS, SALESFORCE_FIELDS, load_run


FIRST_NAMES = ("Avira", "Tavin", "Neris", "Kevi", "Mirel", "Riona", "Selan", "Zevin")
LAST_NAMES = ("Thalen", "Veylin", "Orvane", "Kestrel", "Darrowen", "Vennick", "Mardell")
COMPANIES = ("Quillhaven Supply", "Larkspur Circuit", "Nacre Freight", "Copperfern Works",
             "Brindle Arc Studio", "Glassbrook Foods", "Violet Anvil Labs")
MODES = ("match", "nickname", "typo", "duplicate", "job_change", "phone_conflict",
         "email_conflict", "shared_inbox", "homonym", "salesforce_only", "hubspot_only")


def draft_records(people, seed):
    rng = random.Random(seed)
    exports = {"sf": [], "hs": []}
    truth, scenarios = {}, {}
    base_date = datetime(2026, 10, 1, tzinfo=timezone.utc)
    modes = list(MODES)

    def add(source, person, values):
        number = len(exports[source]) + 1
        source_id = f"TEST-SF-{number:06}" if source == "sf" else str(900000 + number)
        exports[source].append({"source_id": source_id, **values})
        truth[f"{source}:{source_id}"] = person

    for index in range(people):
        if index % len(modes) == 0:
            rng.shuffle(modes)
        mode = modes[index % len(modes)]
        person = f"person-{index + 1:06}"
        scenarios[person] = mode
        first, last = rng.choice(FIRST_NAMES), rng.choice(LAST_NAMES)
        if mode == "nickname":
            first = "Robert"
        if mode == "homonym":
            first, last = "Reese", "Vennick"
        company = rng.choice(COMPANIES)
        phone_index = index * 2
        area, suffix = 201 + (phone_index // 100) % 699, 100 + phone_index % 100
        phone = f"{area}-555-{suffix:04}"
        email = f"{first.lower()}.{last.lower()}.{index + 1}@{company.split()[0].lower()}.example"
        original = {
            "first": first, "last": last, "email": email, "phone": phone,
            "title": rng.choice(("Sales Director", "VP Engineering", "Operations Lead")),
            "company": company, "optout": str(rng.randrange(10) == 0).lower(),
            "modified": base_date + timedelta(days=rng.randrange(25)),
        }
        revised = {**original, "modified": original["modified"] + timedelta(days=2)}
        if mode == "nickname":
            revised["first"] = "Bob"
        elif mode == "typo":
            revised["last"] = last[:-1] + "x"
        elif mode == "job_change":
            revised["company"] = rng.choice([other for other in COMPANIES if other != company])
            revised["email"] = f"contact-{index + 1}@{revised['company'].split()[0].lower()}.example"
        elif mode == "phone_conflict":
            revised["phone"] = f"{area}-555-{suffix + 1:04}"
        elif mode == "email_conflict":
            revised["email"] = f"contact-{index + 1}@{company.split()[0].lower()}.example"
        elif mode == "shared_inbox":
            original["email"] = revised["email"] = "sales@testing.example"
        elif mode == "match":
            revised["phone"] = ""
        if mode != "hubspot_only":
            add("sf", person, original)
        if mode == "duplicate":
            add("sf", person, {**original, "phone": ""})
        if mode != "salesforce_only":
            add("hs", person, revised)

    for rows in exports.values():
        rng.shuffle(rows)
    return exports, truth, scenarios


def write_export(path, rows, source, fields):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(fields.values()))
        writer.writeheader()
        for row in rows:
            timestamp = row["modified"]
            modified = (timestamp.isoformat(timespec="seconds") if source == "sf"
                        else str(int(timestamp.timestamp() * 1000)))
            values = {**row, "modified": modified}
            writer.writerow({column: values[field] for field, column in fields.items()})


def cross_crm_pairs(assignments):
    groups = defaultdict(lambda: {"sf": [], "hs": []})
    for uid, person in assignments.items():
        groups[person][uid.split(":", 1)[0]].append(uid)
    return {(sf, hs) for group in groups.values() for sf in group["sf"] for hs in group["hs"]}


def generate(people, seed, output_root):
    exports, truth, scenarios = draft_records(people, seed)
    output_root.mkdir(parents=True, exist_ok=True)
    folder = Path(mkdtemp(prefix=f"people-{people}-", dir=output_root.resolve()))
    write_export(folder / "salesforce_contacts.csv", exports["sf"], "sf", SALESFORCE_FIELDS)
    write_export(folder / "hubspot_contacts.csv", exports["hs"], "hs", HUBSPOT_FIELDS)
    database = folder / "test.sqlite3"
    result = sync_links(database, *load_run(folder))
    expected, actual = cross_crm_pairs(truth), cross_crm_pairs(result.links)
    report = {
        "seed": seed, "fictional_people": people, "summary": result.summary(),
        "wrong_merges": sorted(actual - expected),
        "true_pairs_not_automatically_linked": sorted(expected - actual),
        "identity_reviews": [{"records": [decision.sf_id, decision.hs_id], "reason": decision.reason}
                             for decision in result.reviews],
    }
    for filename, payload in (
        ("ground_truth.json", {"source_records": truth, "scenarios": scenarios}),
        ("test_report.json", report),
    ):
        (folder / filename).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return folder, database, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--people", type=int, help="Number of fictional people to create")
    parser.add_argument("--seed", type=int, help="Reuse this seed and count to regenerate the same exports")
    parser.add_argument("--output-root", type=Path, default=Path("test_runs"))
    args = parser.parse_args()
    try:
        people = args.people if args.people is not None else int(input("How many fictional people? "))
    except (ValueError, EOFError):
        parser.error("Enter a whole number greater than zero.")
    if people < 1:
        parser.error("Enter a whole number greater than zero.")
    seed = args.seed if args.seed is not None else secrets.randbits(32)
    folder, database, report = generate(people, seed, args.output_root)
    print(f"Export folder: {folder}")
    print(f"Link database: {database}")
    print(f"Seed: {seed} | Fictional people: {people}")
    print(f"Wrong merges on this set: {len(report['wrong_merges'])}")
    print(f"Identity reviews: {report['summary']['Identity reviews']}")


if __name__ == "__main__":
    main()
