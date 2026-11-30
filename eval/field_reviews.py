"""Persist field-level review requests and source selections."""

import json
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class FieldReview:
    contact_id: str
    field: str
    source_id: str | None = None


def apply_field_reviews(connection, fields_by_contact, reviews):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS field_reviews (
            contact_id TEXT NOT NULL REFERENCES contacts(contact_id) ON DELETE CASCADE,
            field TEXT NOT NULL,
            source_id TEXT,
            basis TEXT NOT NULL,
            PRIMARY KEY (contact_id, field)
        )
    """)
    saved = {(contact_id, field): (source_id, basis)
             for contact_id, field, source_id, basis in connection.execute(
                 "SELECT contact_id, field, source_id, basis FROM field_reviews"
             )}
    requested = {}
    for review in reviews:
        if not any(d.field == review.field for d in fields_by_contact.get(review.contact_id, ())):
            raise ValueError("This contact or field is no longer available in the current exports.")
        requested[review.contact_id, review.field] = review

    for contact_id, decisions in fields_by_contact.items():
        for index, decision in enumerate(decisions):
            key = (contact_id, decision.field)
            basis = json.dumps(decision.usable_values, sort_keys=True)
            review = requested.get(key)
            if review is not None:
                if review.source_id is not None:
                    if review.source_id not in decision.usable_values:
                        raise ValueError("Choose a source with a usable value for this field.")
                    if (decision.field == "optout" and any(decision.usable_values.values())
                            and not decision.usable_values[review.source_id]):
                        raise ValueError("An opt-out is present. Choose a source that preserves it.")
                connection.execute(
                    "INSERT OR REPLACE INTO field_reviews VALUES (?, ?, ?, ?)",
                    (*key, review.source_id, basis),
                )
                saved[key] = (review.source_id, basis)
            if key not in saved:
                continue
            source_id, approved_basis = saved[key]
            if source_id is None or approved_basis != basis:
                reason = ("A reviewer sent this field to review." if source_id is None
                          else "Usable source values changed since this field was reviewed.")
                decisions[index] = replace(decision, value=None, source_id=None, aliases=(),
                                           needs_review=True, reason=reason)
                if source_id is not None:
                    connection.execute(
                        "UPDATE field_reviews SET source_id = NULL, basis = ? "
                        "WHERE contact_id = ? AND field = ?", (basis, *key)
                    )
            else:
                value = decision.usable_values[source_id]
                decisions[index] = replace(decision, value=value, source_id=source_id,
                                           reason="A reviewer selected this source value.",
                                           needs_review=False, reviewed=True, aliases=())
