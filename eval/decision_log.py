"""Store and read field and identity decisions for each sync run."""

import argparse
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .records import HUBSPOT_FIELDS, SALESFORCE_FIELDS


def build_entries(groups, fields_by_contact, reviews, identity_review, links, matches):
    entries = []
    if identity_review is not None:
        source_ids = [identity_review.sf_id, identity_review.hs_id]
        entries.append({
            "kind": "identity", "status": "same person" if identity_review.same_person else "different people",
            "source_ids": source_ids, "reason": "Saved a human review decision.",
            "contact_ids": {uid: links.get(uid) for uid in source_ids},
        })

    for decision in reviews:
        entries.append({
            "kind": "identity", "status": "needs review",
            "source_ids": [uid for uid in (decision.sf_id, decision.hs_id) if uid],
            "rule": decision.rule, "confidence": decision.confidence,
            "reason": decision.reason, "evidence": decision.evidence,
        })
    for decision in matches:
        contact_id = links.get(decision.sf_id)
        if decision.decision == "match" and contact_id and contact_id == links.get(decision.hs_id):
            entries.append({
                "kind": "identity", "status": "linked", "contact_id": contact_id,
                "source_ids": [decision.sf_id, decision.hs_id], "rule": decision.rule,
                "confidence": decision.confidence, "reason": decision.reason,
                "evidence": decision.evidence,
            })

    for contact_id, records in groups.items():
        person = records[0]
        label = f"{person.first} {person.last}".strip() or person.uid
        for decision in fields_by_contact[contact_id]:
            values = {}
            for record in records:
                fields = SALESFORCE_FIELDS if record.source == "sf" else HUBSPOT_FIELDS
                values[record.uid] = record.raw.get(fields[decision.field], getattr(record, decision.field))
            entries.append({
                "kind": "field",
                "status": "needs review" if decision.needs_review else "reviewed" if decision.reviewed else "proposed",
                "person": label, "contact_id": contact_id, "field": decision.field,
                "source_ids": list(values), "source_values": values, "chosen_value": decision.value,
                "chosen_source": decision.source_id, "aliases": decision.aliases, "reason": decision.reason,
                "usable_source_values": decision.usable_values,
                "suggested_value": decision.suggested_value, "suggested_source": decision.suggested_source,
            })
    return entries


def save_entries(connection, entries):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS decision_log (
            entry_id INTEGER PRIMARY KEY,
            run_id TEXT NOT NULL,
            recorded_at TEXT NOT NULL,
            details TEXT NOT NULL
        )
    """)
    connection.execute("CREATE INDEX IF NOT EXISTS decision_log_run ON decision_log(run_id)")
    run_id = str(uuid4())
    timestamp = datetime.now(timezone.utc).isoformat()
    connection.executemany(
        "INSERT INTO decision_log (run_id, recorded_at, details) VALUES (?, ?, ?)",
        ((run_id, timestamp, json.dumps(entry, ensure_ascii=False)) for entry in entries),
    )
    return run_id


def count_updated_contacts(connection, entries):
    """Count existing contacts whose selected values changed since the previous run."""
    exists = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'decision_log'"
    ).fetchone()
    if not exists:
        return 0
    previous = {}
    for (details,) in connection.execute(
        "SELECT details FROM decision_log WHERE run_id = "
        "(SELECT run_id FROM decision_log ORDER BY entry_id DESC LIMIT 1)"
    ):
        entry = json.loads(details)
        if entry["kind"] == "field":
            previous[entry["contact_id"], entry["field"]] = entry["chosen_value"]
    updated = set()
    for entry in entries:
        if entry["kind"] == "field":
            key = (entry["contact_id"], entry["field"])
            if key in previous and previous[key] != entry["chosen_value"]:
                updated.add(entry["contact_id"])
    return len(updated)


def latest_run_id(connection):
    table_exists = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'decision_log'"
    ).fetchone()
    if table_exists:
        row = connection.execute("SELECT run_id FROM decision_log ORDER BY entry_id DESC LIMIT 1").fetchone()
        return row[0] if row else None
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("--run", help="Filter output to one run ID")
    args = parser.parse_args()
    try:
        for entry in read_entries(args.database, args.run):
            print(json.dumps(entry))
    except (OSError, sqlite3.Error) as exc:
        parser.exit(1, f"{exc}\n")


def read_entries(database, run_id=None):
    path = Path(database)
    if not path.is_file():
        return []
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as connection:
        if not connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'decision_log'"
        ).fetchone():
            return []
        rows = connection.execute(
            "SELECT run_id, recorded_at, details FROM decision_log "
            "WHERE (? IS NULL OR run_id = ?) ORDER BY entry_id", (run_id, run_id),
        )
        entries = [{"run_id": run_id, "recorded_at": timestamp, **json.loads(details)}
                   for run_id, timestamp, details in rows]
    names = {(entry["run_id"], uid): entry["person"]
             for entry in entries if entry["kind"] == "field" for uid in entry["source_ids"]}
    for entry in entries:
        if "person" not in entry:
            entry["person"] = next(
                (names[entry["run_id"], uid] for uid in entry["source_ids"]
                 if (entry["run_id"], uid) in names),
                "Unknown name",
            )
    return entries


if __name__ == "__main__":
    main()
