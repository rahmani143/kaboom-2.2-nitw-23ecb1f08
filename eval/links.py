"""Persist source-to-contact links using the current matching rules."""

import argparse
import sqlite3
from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass, replace
from pathlib import Path
from uuid import uuid4

from .checkpoints import load_checkpoint, save_checkpoint
from .conflicts import FieldDecision, resolve_fields
from .decision_log import build_entries, count_updated_contacts, save_entries
from .field_reviews import FieldReview, apply_field_reviews
from .match import Decision, find_matches
from .records import Record, load_run


@dataclass(frozen=True)
class LinkResult:
    links: dict[str, str]
    created_contacts: int
    created_links: int
    reviews: list[Decision]
    new_source_ids: frozenset[str]
    fields_by_contact: dict[str, list[FieldDecision]]
    run_id: str
    log_entries: list[dict]
    changed_rows: int
    unchanged_rows: int
    omitted_rows: int
    reused_pairs: int
    changed_source_ids: frozenset[str]
    updated_contacts: int

    def summary(self) -> dict[str, int]:
        return {
            "New or changed rows": self.changed_rows,
            "Unchanged rows": self.unchanged_rows,
            "Rows absent from export": self.omitted_rows,
            "New contacts": self.created_contacts,
            "Contacts with changed values": self.updated_contacts,
            "New links": self.created_links,
            "Linked rows in this export": len(self.links),
            "Reused pair comparisons": self.reused_pairs,
            "Identity reviews": len(self.reviews),
            "Field reviews": sum(d.needs_review for fields in self.fields_by_contact.values() for d in fields),
        }

@dataclass(frozen=True)
class IdentityReview:
    sf_id: str
    hs_id: str
    same_person: bool


@dataclass(frozen=True)
class IdentitySplit:
    contact_id: str
    source_id: str


def _save_split(connection, split, records):
    members = {
        f"{source}:{source_id}"
        for source, source_id in connection.execute(
            "SELECT source, source_id FROM contact_links WHERE contact_id = ?", (split.contact_id,)
        )
    }
    if split.source_id not in members or split.source_id not in records or len(members) < 2:
        raise ValueError("This record is no longer part of the selected group. Run sync and try again.")

    record = records[split.source_id]
    new_contact_id = str(uuid4())
    connection.execute("INSERT INTO contacts VALUES (?)", (new_contact_id,))
    connection.execute(
        "UPDATE contact_links SET contact_id = ? WHERE source = ? AND source_id = ?",
        (new_contact_id, record.source, record.source_id),
    )
    remaining = sorted(members - {split.source_id})
    for other in remaining:
        connection.execute(
            "INSERT OR IGNORE INTO identity_separations VALUES (?, ?)",
            tuple(sorted((split.source_id, other))),
        )
        connection.execute(
            "DELETE FROM identity_reviews WHERE same_person = 1 "
            "AND ((sf_id = ? AND hs_id = ?) OR (hs_id = ? AND sf_id = ?))",
            (split.source_id, other, split.source_id, other),
        )
    return {
        "kind": "identity", "status": "split", "rule": "manual_split",
        "source_ids": [split.source_id, *remaining],
        "previous_contact_id": split.contact_id, "new_contact_id": new_contact_id,
        "reason": "A reviewer moved one source record to a separate contact.",
    }


def _prepare_contact_links(connection):
    # Older databases enforced one record per CRM at the database level.
    legacy = any(row[3] == "u" for row in connection.execute("PRAGMA index_list(contact_links)"))
    if legacy:
        connection.execute("ALTER TABLE contact_links RENAME TO legacy_contact_links")
    connection.execute("""
        CREATE TABLE IF NOT EXISTS contact_links (
            source TEXT NOT NULL,
            source_id TEXT NOT NULL,
            contact_id TEXT NOT NULL REFERENCES contacts(contact_id),
            PRIMARY KEY (source, source_id)
        )
    """)
    if legacy:
        connection.execute("INSERT INTO contact_links SELECT * FROM legacy_contact_links")
        connection.execute("DROP TABLE legacy_contact_links")


def sync_links(database, salesforce: list[Record], hubspot: list[Record],
               review: IdentityReview | None = None, *, field_review: FieldReview | None = None,
               field_reviews: tuple[FieldReview, ...] = (), split: IdentitySplit | None = None) -> LinkResult:
    """Assign stable contact IDs to accepted pairs and distinct source records."""
    records = {record.uid: record for record in salesforce + hubspot}
    if len(records) != len(salesforce) + len(hubspot):
        raise ValueError("An export contains duplicate source record IDs")

    with closing(sqlite3.connect(database)) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("""
                CREATE TABLE IF NOT EXISTS contacts (
                    contact_id TEXT PRIMARY KEY NOT NULL
                )
            """)
            _prepare_contact_links(connection)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS identity_reviews (
                    sf_id TEXT NOT NULL,
                    hs_id TEXT NOT NULL,
                    same_person INTEGER NOT NULL CHECK (same_person IN (0, 1)),
                    PRIMARY KEY (sf_id, hs_id)
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS identity_separations (
                    first_id TEXT NOT NULL,
                    second_id TEXT NOT NULL,
                    PRIMARY KEY (first_id, second_id)
                )
            """)
            split_entry = _save_split(connection, split, records) if split else None
            separated = set(connection.execute("SELECT first_id, second_id FROM identity_separations"))
            excluded_pairs = set(connection.execute("SELECT sf_id, hs_id FROM identity_reviews"))
            excluded_pairs.update((right, left) for left, right in separated
                                  if left.startswith("hs:") and right.startswith("sf:"))
            if review is not None:
                pair = (review.sf_id, review.hs_id)
                if pair in excluded_pairs:
                    raise ValueError("This pair already has a saved decision. Run sync to refresh the review list.")
                if (review.sf_id not in records or records[review.sf_id].source != "sf"
                        or review.hs_id not in records or records[review.hs_id].source != "hs"):
                    raise ValueError("The review requires a Salesforce record and a HubSpot record.")
                connection.execute(
                    "INSERT INTO identity_reviews VALUES (?, ?, ?)",
                    (*pair, review.same_person),
                )
                excluded_pairs.add(pair)
            checkpoint = load_checkpoint(connection, salesforce, hubspot)
            match_result = find_matches(
                salesforce, hubspot, excluded_pairs=excluded_pairs, checkpoint=checkpoint
            )
            actions = field_reviews + ((field_review,) if field_review else ())
            result = _apply_links(
                connection, records, match_result, review, checkpoint, actions, separated, split_entry
            )
            save_checkpoint(connection, checkpoint, match_result)
            return result


def _apply_links(connection, records, match_result, review, checkpoint, field_reviews,
                 separated, split_entry) -> LinkResult:
    links = {}
    occupied = set()
    for source, source_id, contact_id in connection.execute(
        "SELECT source, source_id, contact_id FROM contact_links"
    ):
        links[f"{source}:{source_id}"] = contact_id
        occupied.add((contact_id, source))

    created_contacts = int(split_entry is not None)
    new_source_ids = set()
    reviews = []

    def create_contact():
        nonlocal created_contacts
        contact_id = str(uuid4())
        connection.execute("INSERT INTO contacts VALUES (?)", (contact_id,))
        created_contacts += 1
        return contact_id

    def add_link(uid, contact_id):
        record = records[uid]
        connection.execute(
            "INSERT INTO contact_links VALUES (?, ?, ?)",
            (record.source, record.source_id, contact_id),
        )
        links[uid] = contact_id
        occupied.add((contact_id, record.source))
        new_source_ids.add(uid)

    if review is not None:
        sf_id, hs_id = review.sf_id, review.hs_id
        sf_contact, hs_contact = links.get(sf_id), links.get(hs_id)
        if review.same_person:
            joining = {sf_contact or sf_id, hs_contact or hs_id}
            rejected_pairs = separated | set(connection.execute(
                "SELECT sf_id, hs_id FROM identity_reviews WHERE same_person = 0"
            ))
            for left, right in rejected_pairs:
                rejected = {links.get(left, left), links.get(right, right)}
                if len(joining) == 2 and rejected == joining:
                    raise ValueError(
                        f"This would rejoin {left} and {right}, which a reviewer kept separate."
                    )
            contact_id = sf_contact or hs_contact or create_contact()
            for uid in (sf_id, hs_id):
                if uid not in links:
                    add_link(uid, contact_id)
            if sf_contact and hs_contact and sf_contact != hs_contact:
                connection.execute(
                    "UPDATE contact_links SET contact_id = ? WHERE contact_id = ?",
                    (sf_contact, hs_contact),
                )
                connection.execute("DELETE FROM contacts WHERE contact_id = ?", (hs_contact,))
                for uid, saved_id in links.items():
                    if saved_id == hs_contact:
                        links[uid] = sf_contact
                        occupied.add((sf_contact, uid.split(":", 1)[0]))
        elif sf_contact and sf_contact == hs_contact:
            raise ValueError("These records already share a saved contact. Refresh the review list.")

    for decision in match_result.decisions:
        sf_id, hs_id = decision.sf_id, decision.hs_id
        sf_contact, hs_contact = links.get(sf_id), links.get(hs_id)
        if sf_contact and sf_contact == hs_contact:
            continue
        if decision.decision == "review":
            reviews.append(decision)
            continue

        contact_id = sf_contact or hs_contact
        missing = [uid for uid in (sf_id, hs_id) if uid not in links]
        if not missing or any((contact_id, records[uid].source) in occupied for uid in missing):
            reviews.append(replace(
                decision,
                decision="review",
                rule="saved_link_conflict",
                confidence="low",
                reason="The proposed match conflicts with an existing contact link.",
                evidence=[*decision.evidence, f"Saved contact IDs: {sf_contact}, {hs_contact}"],
            ))
            continue

        if contact_id is None:
            contact_id = create_contact()
        for uid in missing:
            add_link(uid, contact_id)

    for uid in match_result.unmatched:
        if uid not in links:
            add_link(uid, create_contact())

    if review is not None and not review.same_person:
        for uid in (review.sf_id, review.hs_id):
            if uid not in links:
                add_link(uid, create_contact())

    current_links = {uid: links[uid] for uid in records if uid in links}
    groups = defaultdict(list)
    for uid, contact_id in current_links.items():
        groups[contact_id].append(records[uid])
    fields_by_contact = {
        contact_id: resolve_fields(group, match_result.shared_emails)
        for contact_id, group in groups.items()
    }
    apply_field_reviews(connection, fields_by_contact, field_reviews)
    entries = build_entries(groups, fields_by_contact, reviews, review, links, match_result.decisions)
    if split_entry:
        entries.insert(0, split_entry)
    updated_contacts = count_updated_contacts(connection, entries)
    run_id = save_entries(connection, entries)
    return LinkResult(
        current_links,
        created_contacts,
        len(new_source_ids),
        reviews,
        frozenset(new_source_ids),
        fields_by_contact,
        run_id,
        entries,
        len(checkpoint.changed),
        len(records) - len(checkpoint.changed),
        checkpoint.removed,
        match_result.reused_pairs,
        checkpoint.changed,
        updated_contacts,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data_dir", type=Path)
    parser.add_argument("--run", help="Optional subdirectory containing a named run")
    parser.add_argument("--db", type=Path, default=Path("contact_links.sqlite3"))
    args = parser.parse_args()
    try:
        result = sync_links(args.db, *load_run(args.data_dir, args.run))
    except (OSError, ValueError, sqlite3.Error) as exc:
        parser.exit(1, f"{exc}\n")
    print(f"Created {result.created_contacts} contacts and {result.created_links} links. "
          f"{len(result.links)} source records have saved links.")
    print(f"{len(result.reviews)} decisions need review.")
    print(f"{result.changed_rows} new or changed rows, {result.unchanged_rows} unchanged, "
          f"{result.omitted_rows} absent since last run, {result.reused_pairs} pair scores reused.")
    print(f"{result.updated_contacts} contacts with changed selected values.")
    for decision in result.reviews:
        print(f"{decision.sf_id or '-'} / {decision.hs_id or '-'}: {decision.reason}")
    print(f"Decision log run ID: {result.run_id}")


if __name__ == "__main__":
    main()
