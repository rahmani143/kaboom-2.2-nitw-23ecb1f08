"""Preview sync changes using a disposable copy of the current database."""

import json
import sqlite3
from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from .conflicts import load_field_policy
from .decision_log import latest_run_id
from .links import sync_links


@dataclass(frozen=True)
class PreviewChange:
    action: str
    person: str
    source_ids: tuple[str, ...]
    detail: str
    added_ids: tuple[str, ...] = ()
    field: str = ""
    before: str | bool | None = None
    after: str | bool | None = None
    rule: str = ""


def preview_sync(database, salesforce, hubspot):
    summary, rows, _ = preview_plan(database, salesforce, hubspot)
    return summary, rows


def preview_plan(database, salesforce, hubspot):
    original = Path(database).resolve()
    with TemporaryDirectory() as directory:
        snapshot = Path(directory) / "preview.sqlite3"
        with closing(sqlite3.connect(snapshot)) as copy:
            if original.exists():
                with closing(sqlite3.connect(original.as_uri() + "?mode=ro", uri=True)) as source:
                    source.backup(copy)
            previous_links, previous_fields = _baseline(copy)
            revision = (latest_run_id(copy), load_field_policy())
        result = sync_links(snapshot, salesforce, hubspot, expected_preview=revision)

    names = {}
    for record in salesforce + hubspot:
        names[record.uid] = f"{record.first} {record.last}".strip() or record.uid
    existing_contacts = set(previous_links.values())
    groups = defaultdict(list)
    for uid, contact_id in result.links.items():
        groups[contact_id].append(uid)
    rows = []
    for contact_id, source_ids in groups.items():
        added = [uid for uid in source_ids if uid in result.new_source_ids]
        if not added:
            continue
        existing = contact_id in existing_contacts
        fields = result.fields_by_contact[contact_id]
        lines = ["Group: " + ", ".join(source_ids), "New links: " + ", ".join(added)]
        if existing:
            lines.append(f"Existing contact ID: {contact_id}")
        for field in fields:
            if field.value is not None and not field.needs_review:
                lines.append(f"{field.field}: {field.value}")
        rows.append(PreviewChange(
            "Add link" if existing else "New contact", names[source_ids[0]], tuple(sorted(source_ids)),
            "\n".join(lines), added_ids=tuple(sorted(added)),
        ))

    for entry in result.log_entries:
        if entry["kind"] == "identity" and entry["status"] == "needs review":
            uids = entry["source_ids"]
            rows.append(PreviewChange(
                "Identity review", " / ".join(names[uid] for uid in uids), tuple(sorted(uids)),
                "\n".join([", ".join(uids), entry["reason"], *entry["evidence"]]), rule=entry["rule"],
            ))
        if entry["kind"] != "field":
            continue
        key = (entry["contact_id"], entry["field"])
        current = (entry["chosen_value"], entry["status"])
        previous = previous_fields.get(key)
        if current == previous and entry["status"] != "needs review":
            continue
        if entry["status"] != "needs review" and previous is None:
            continue
        action = "Field review" if entry["status"] == "needs review" else "Update field"
        before = "—" if previous is None or previous[0] is None else str(previous[0])
        after = "—" if current[0] is None else str(current[0])
        evidence = [entry["reason"], f"Before: {before}", f"After: {after}"]
        evidence.extend(f"{uid}: {value!r}" for uid, value in entry["source_values"].items())
        rows.append(PreviewChange(
            action, entry["person"], tuple(sorted(entry["source_ids"])), "\n".join(evidence),
            field=entry["field"], before=previous[0] if previous else None, after=current[0],
        ))
    return result.summary(), rows, revision


def _baseline(connection):
    tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    links = {}
    if "contact_links" in tables:
        links = {f"{source}:{source_id}": contact_id for source, source_id, contact_id
                 in connection.execute("SELECT source, source_id, contact_id FROM contact_links")}
    fields = {}
    if "decision_log" in tables:
        for (details,) in connection.execute(
            "SELECT details FROM decision_log WHERE run_id = "
            "(SELECT run_id FROM decision_log ORDER BY entry_id DESC LIMIT 1)"
        ):
            entry = json.loads(details)
            if entry["kind"] == "field":
                fields[entry["contact_id"], entry["field"]] = (entry["chosen_value"], entry["status"])
    return links, fields
