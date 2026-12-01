"""Persist source-to-contact links using the current matching rules."""

import argparse
import sqlite3
from collections import defaultdict
from contextlib import closing
from dataclasses import dataclass, replace
from itertools import product
from pathlib import Path
from uuid import uuid4

from .checkpoints import load_checkpoint, save_checkpoint
from .conflicts import FieldDecision, load_field_policy, resolve_fields
from .decision_log import build_entries, count_updated_contacts, latest_run_id, save_entries
from .field_reviews import FieldReview, apply_field_reviews
from .group_reviews import GroupReview, review_groups, save_group_review
from .match import Decision, find_matches
from .normalize import norm_email, norm_phone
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
    omitted_source_ids: frozenset[str]
    reused_pairs: int
    changed_source_ids: frozenset[str]
    updated_contacts: int
    review_groups: list[tuple[str, ...]]

    @property
    def omitted_rows(self) -> int:
        return len(self.omitted_source_ids)

    @property
    def identity_review_count(self) -> int:
        grouped = {uid for group in self.review_groups for uid in group}
        return len(self.review_groups) + sum(
            d.sf_id not in grouped and d.hs_id not in grouped for d in self.reviews
        )

    @property
    def source_ids_in_review(self) -> set[str]:
        pending = {uid for group in self.review_groups for uid in group}
        pending.update(uid for decision in self.reviews
                       for uid in (decision.sf_id, decision.hs_id) if uid)
        return pending

    @property
    def field_review_count(self) -> int:
        return sum(d.needs_review for fields in self.fields_by_contact.values() for d in fields)

    def review_rates(self) -> dict[str, tuple[int, int]]:
        return {
            "Identity review rate": (len(self.source_ids_in_review), self.changed_rows + self.unchanged_rows),
            "Field review rate": (self.field_review_count, sum(map(len, self.fields_by_contact.values()))),
        }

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
            "Identity reviews": self.identity_review_count,
            "Field reviews": self.field_review_count,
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
               field_reviews: tuple[FieldReview, ...] = (), split: IdentitySplit | None = None,
               group_review: GroupReview | None = None, expected_preview=None) -> LinkResult:
    """Assign stable contact IDs to accepted pairs and distinct source records."""
    records = {record.uid: record for record in salesforce + hubspot}
    if len(records) != len(salesforce) + len(hubspot):
        raise ValueError("An export contains duplicate source record IDs")
    field_policy = load_field_policy()

    with closing(sqlite3.connect(database)) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        with connection:
            connection.execute("BEGIN IMMEDIATE")
            if expected_preview is not None and expected_preview != (latest_run_id(connection), field_policy):
                raise ValueError("The database or field rules changed. Run Preview again before applying.")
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
            grouped_entry = save_group_review(connection, group_review, records) if group_review else None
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
                connection, records, match_result, review, checkpoint, actions,
                separated, split_entry, excluded_pairs, grouped_entry, field_policy,
            )
            save_checkpoint(connection, checkpoint, match_result)
            return result


def _apply_links(connection, records, match_result, review, checkpoint, field_reviews,
                 separated, split_entry, excluded_pairs, grouped_entry, field_policy) -> LinkResult:
    links = {}
    occupied = set()
    for source, source_id, contact_id in connection.execute(
        "SELECT source, source_id, contact_id FROM contact_links"
    ):
        links[f"{source}:{source_id}"] = contact_id
        occupied.add((contact_id, source))

    created_contacts = int(split_entry is not None) + (grouped_entry["created_contacts"] if grouped_entry else 0)
    new_source_ids = set(grouped_entry["new_source_ids"] if grouped_entry else ())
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
    reviews.extend(_reviews_for_shared_evidence(groups, match_result, excluded_pairs))
    fields_by_contact = {
        contact_id: resolve_fields(group, match_result.shared_emails, policy=field_policy)
        for contact_id, group in groups.items()
    }
    apply_field_reviews(connection, fields_by_contact, field_reviews)
    entries = build_entries(groups, fields_by_contact, reviews, review, links, match_result.decisions)
    if split_entry:
        entries.insert(0, split_entry)
    if grouped_entry:
        entries.insert(0, grouped_entry)
    for entry in entries:
        if entry["kind"] == "identity":
            sources = [records[uid] for uid in entry["source_ids"] if uid in records]
            sources.sort(key=lambda record: record.source != "sf")
            entry["person"] = next(
                (f"{r.first} {r.last}".strip() for r in sources if r.first or r.last), "Unknown name"
            )
            entry["source_records"] = {r.uid: dict(r.raw) for r in sources}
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
        checkpoint.omitted,
        match_result.reused_pairs,
        checkpoint.changed,
        updated_contacts,
        review_groups(records, current_links, reviews),
    )


def _reviews_for_shared_evidence(groups, match_result, excluded_pairs):
    supported = {(d.sf_id, d.hs_id) for d in match_result.decisions if d.decision == "match"}
    for records in groups.values():
        salesforce = [record for record in records if record.source == "sf"]
        hubspot = [record for record in records if record.source == "hs"]
        for sf, hs in product(salesforce, hubspot):
            pair = (sf.uid, hs.uid)
            if pair in supported or pair in excluded_pairs:
                continue
            evidence = []
            email = norm_email(sf.email)
            if email == norm_email(hs.email) and email in match_result.shared_emails:
                evidence.append(f"Shared email: {email}")
            phone = norm_phone(sf.phone)
            if phone == norm_phone(hs.phone) and phone in match_result.shared_phones:
                evidence.append(f"Shared phone: {phone}")
            if evidence:
                yield Decision(
                    sf.uid, hs.uid, "review", "saved_evidence_shared", "low",
                    "A saved link uses shared contact details. Confirm or split the link.", evidence,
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
    for label, (pending, total) in result.review_rates().items():
        print(f"{label}: {pending} of {total}")
    for decision in result.reviews:
        print(f"{decision.sf_id or '-'} / {decision.hs_id or '-'}: {decision.reason}")
    print(f"Decision log run ID: {result.run_id}")


if __name__ == "__main__":
    main()
