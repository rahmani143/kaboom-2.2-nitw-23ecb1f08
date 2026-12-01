"""Track changes in full CRM exports and cache pairwise matching evidence."""

import hashlib
import json
from dataclasses import dataclass

from .normalize import rules


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Checkpoint:
    sources: dict
    changed: frozenset[str]
    omitted: frozenset[str]
    pair_cache: dict
    shared_emails: set[str]
    shared_phones: set[str]


RULE_VERSION = _digest({"version": 3, "rules": rules})


def load_checkpoint(connection, salesforce, hubspot):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS source_checkpoints (
            source TEXT PRIMARY KEY,
            fingerprints TEXT NOT NULL
        )
    """)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS matching_checkpoint (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            rule_version TEXT NOT NULL,
            pair_cache TEXT NOT NULL,
            shared_emails TEXT NOT NULL,
            shared_phones TEXT NOT NULL
        )
    """)
    previous = {
        source: json.loads(payload)
        for source, payload in connection.execute("SELECT source, fingerprints FROM source_checkpoints")
    }
    sources = {}
    changed = set()
    omitted = set()
    for source, records in (("sf", salesforce), ("hs", hubspot)):
        current = {
            record.uid: _digest([
                record.modified.isoformat(), record.first, record.last, record.email,
                record.phone, record.title, record.company, record.optout, dict(record.raw),
            ])
            for record in records
        }
        old = previous.get(source, {})
        changed.update(uid for uid, fingerprint in current.items() if old.get(uid) != fingerprint)
        omitted.update(old.keys() - current.keys())
        sources[source] = current

    saved = connection.execute(
        "SELECT pair_cache, shared_emails, shared_phones FROM matching_checkpoint "
        "WHERE id = 1 AND rule_version = ?", (RULE_VERSION,)
    ).fetchone()
    if saved is None:
        return Checkpoint(sources, frozenset(changed), frozenset(omitted), {}, set(), set())
    cache, emails, phones = map(json.loads, saved)
    return Checkpoint(
        sources, frozenset(changed), frozenset(omitted),
        {(sf_id, hs_id): evidence for sf_id, hs_id, evidence in cache},
        set(emails), set(phones),
    )


def save_checkpoint(connection, checkpoint, result):
    connection.executemany(
        "INSERT OR REPLACE INTO source_checkpoints VALUES (?, ?)",
        ((source, json.dumps(rows)) for source, rows in checkpoint.sources.items()),
    )
    connection.execute(
        "INSERT OR REPLACE INTO matching_checkpoint VALUES (1, ?, ?, ?, ?)",
        (RULE_VERSION,
         json.dumps([(sf_id, hs_id, entry) for (sf_id, hs_id), entry in result.pair_cache.items()]),
         json.dumps(sorted(result.shared_emails)), json.dumps(sorted(result.shared_phones))),
    )
