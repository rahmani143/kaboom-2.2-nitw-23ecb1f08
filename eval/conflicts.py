"""Propose field values for records that share a resolved contact ID."""

import json
from dataclasses import dataclass, field
from pathlib import Path

from .normalize import NICKNAMES, company_tokens, fold, is_role_email, norm_email, norm_phone, title_key
from .records import Record


POLICY_PATH = Path(__file__).with_name("field_policy.json")
TEXT_FIELDS = ("first", "last", "email", "phone", "title", "company")
TEXT_STRATEGIES = ("review", "suggest_newest", "newest_wins")
FIELD_DIFFERENCES = {
    "first": "Different first names.", "last": "Different last names.",
    "email": "Different email addresses.", "phone": "Different phone numbers.",
    "title": "Different job titles.", "company": "Different employers.",
}


def load_field_policy() -> dict[str, str]:
    try:
        policy = json.loads(POLICY_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Fix field_policy.json at line {exc.lineno}: {exc.msg}") from exc
    if not isinstance(policy, dict) or policy.keys() != set(TEXT_FIELDS) | {"optout"}:
        raise ValueError("field_policy.json must contain first, last, email, phone, title, company, and optout.")
    for name in TEXT_FIELDS:
        if policy[name] not in TEXT_STRATEGIES:
            raise ValueError(f"Invalid policy for {name}. Choose review, suggest_newest, or newest_wins.")
    if policy["optout"] != "true_wins":
        raise ValueError("Set the optout policy to true_wins to preserve email opt-outs.")
    return policy


@dataclass(frozen=True)
class FieldDecision:
    field: str
    value: str | bool | None
    source_id: str | None
    reason: str
    needs_review: bool = False
    aliases: tuple[str, ...] = ()
    usable_values: dict[str, str | bool] = field(default_factory=dict)
    reviewed: bool = False
    suggested_value: str | bool | None = None
    suggested_source: str | None = None


def resolve_fields(records: list[Record], shared_emails=frozenset(), *, policy=None) -> list[FieldDecision]:
    """Resolve fields from the current exports and retain the chosen record's ID."""
    if policy is None:
        policy = load_field_policy()
    ordered = sorted(records, key=lambda record: record.uid)
    ordered.sort(key=lambda record: record.modified, reverse=True)

    def personal_email(value):
        email = norm_email(value)
        return email if email and email not in shared_emails and not is_role_email(email) else ""

    def first_name(value):
        first, separator, rest = fold(value).partition(" ")
        return NICKNAMES.get(first, first) + separator + rest

    def resolve(field, normalize):
        candidates = []
        for record in ordered:
            value = getattr(record, field)
            key = normalize(value)
            if key:
                candidates.append((record, value, key))
        if not candidates:
            return FieldDecision(field, None, None, "No usable source value.")

        chosen, value, key = candidates[0]
        usable = {record.uid: candidate for record, candidate, _ in candidates}
        distinct = {}
        for record, candidate, candidate_key in candidates:
            distinct.setdefault(candidate_key, candidate)
        if len(distinct) == 1:
            reason = ("Only one source record had a usable value." if len(candidates) == 1
                      else "Values match.")
            return FieldDecision(field, value, chosen.uid, reason, usable_values=usable)

        strategy = policy[field]
        difference = FIELD_DIFFERENCES[field]
        if strategy == "review":
            return FieldDecision(field, None, None, difference, needs_review=True,
                                 usable_values=usable)
        if any(record.modified == chosen.modified and candidate_key != key
               for record, _, candidate_key in candidates):
            return FieldDecision(field, None, None, f"{difference} Both were updated at the same time.",
                                 needs_review=True, usable_values=usable)
        if strategy == "newest_wins":
            return FieldDecision(field, value, chosen.uid, "Newest value wins.", usable_values=usable)
        return FieldDecision(
            field, None, None, f"{difference} The newest one is suggested.",
            needs_review=True, usable_values=usable, suggested_value=value, suggested_source=chosen.uid,
        )

    decisions = [
        resolve("first", first_name),
        resolve("last", fold),
        resolve("email", personal_email),
        resolve("phone", norm_phone),
        resolve("title", title_key),
        resolve("company", company_tokens),
    ]
    if ordered:
        opted_out = next((record for record in ordered if record.optout), None)
        source = opted_out or ordered[0]
        reason = ("At least one source has opted out." if opted_out
                  else "All available records show no opt-out.")
        decisions.append(FieldDecision("optout", bool(opted_out), source.uid, reason,
                                       usable_values={record.uid: record.optout for record in ordered}))
    return decisions
