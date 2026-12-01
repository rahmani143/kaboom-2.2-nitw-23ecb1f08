"""Build connected identity review cases and save an admin's grouping."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import combinations
from uuid import uuid4

from .normalize import is_role_email, norm_email, norm_phone


@dataclass(frozen=True)
class GroupReview:
    groups: tuple[tuple[str, ...], ...]
    expected_links: tuple[tuple[str, str | None], ...] = ()


def review_groups(records, links, reviews):
    """Return groups of three or more records connected to an identity review."""
    adjacency = defaultdict(set)

    def connect(members):
        if members:
            first, *others = members
            for uid in others:
                adjacency[first].add(uid)
                adjacency[uid].add(first)

    linked = defaultdict(list)
    for uid, contact_id in links.items():
        linked[contact_id].append(uid)
    for members in linked.values():
        connect(members)

    seeds = set()
    for review in reviews:
        pair = [uid for uid in (review.sf_id, review.hs_id) if uid]
        connect(pair)
        seeds.update(pair)
        if review.rule == "saved_evidence_shared":
            sf, hs = (records[uid] for uid in pair)
            email, phone = norm_email(sf.email), norm_phone(sf.phone)
            if email and email == norm_email(hs.email) and not is_role_email(email):
                connect([uid for uid, record in records.items() if norm_email(record.email) == email])
            if phone and phone == norm_phone(hs.phone):
                connect([uid for uid, record in records.items() if norm_phone(record.phone) == phone])

    groups = []
    while seeds:
        stack = [min(seeds)]
        members = set()
        while stack:
            uid = stack.pop()
            if uid not in members:
                members.add(uid)
                stack.extend(adjacency[uid] - members)
        seeds.difference_update(members)
        if len(members) > 2:
            groups.append(tuple(sorted(members)))
    return groups


def save_group_review(connection, review, records):
    groups = tuple(sorted(tuple(sorted(group)) for group in review.groups))
    members = [uid for group in groups for uid in group]
    if (not groups or any(not group for group in groups) or len(members) < 3
            or len(set(members)) != len(members) or any(uid not in records for uid in members)):
        raise ValueError("Assign each record in this review to exactly one person.")
    ids = set(members)
    old = {}
    for source, source_id, contact_id in connection.execute(
        "SELECT source, source_id, contact_id FROM contact_links"
    ):
        old[f"{source}:{source_id}"] = contact_id
    existing = {old[uid] for uid in members if uid in old}
    if any(old.get(uid) != contact_id for uid, contact_id in review.expected_links):
        raise ValueError("The saved links changed while this review was open. Run sync and try again.")
    if any(contact_id in existing and uid not in ids for uid, contact_id in old.items()):
        raise ValueError("A linked record is missing from this export. Load the full exports before regrouping.")

    # Retain existing IDs where possible, favoring the group with the most existing members.
    assignments = {}
    used = set()
    ranked = sorted(
        (-count, index, contact_id)
        for index, group in enumerate(groups)
        for contact_id, count in Counter(old[uid] for uid in group if uid in old).items()
    )
    for _, index, contact_id in ranked:
        if index not in assignments and contact_id not in used:
            assignments[index] = contact_id
            used.add(contact_id)

    contact_ids = {}
    for index, group in enumerate(groups):
        contact_id = assignments.get(index)
        if contact_id is None:
            contact_id = str(uuid4())
            connection.execute("INSERT INTO contacts VALUES (?)", (contact_id,))
        for uid in group:
            record = records[uid]
            connection.execute(
                "INSERT INTO contact_links VALUES (?, ?, ?) "
                "ON CONFLICT(source, source_id) DO UPDATE SET contact_id = excluded.contact_id",
                (record.source, record.source_id, contact_id),
            )
            contact_ids[uid] = contact_id
    for contact_id in existing - used:
        connection.execute("DELETE FROM contacts WHERE contact_id = ?", (contact_id,))

    for left, right in combinations(sorted(ids), 2):
        together = contact_ids[left] == contact_ids[right]
        if together:
            connection.execute("DELETE FROM identity_separations WHERE first_id = ? AND second_id = ?",
                               (left, right))
        else:
            connection.execute("INSERT OR IGNORE INTO identity_separations VALUES (?, ?)", (left, right))
        if records[left].source != records[right].source:
            sf, hs = (right, left) if records[left].source == "hs" else (left, right)
            connection.execute("INSERT OR REPLACE INTO identity_reviews VALUES (?, ?, ?)", (sf, hs, together))

    return {
        "kind": "identity", "status": "grouped", "rule": "group_review", "source_ids": members,
        "contact_ids": contact_ids, "groups": groups, "created_contacts": len(groups) - len(used),
        "new_source_ids": sorted(ids - old.keys()), "reason": "A reviewer grouped competing CRM records.",
    }
