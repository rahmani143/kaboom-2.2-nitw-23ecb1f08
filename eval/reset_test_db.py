"""Clear the contact-sync state in a local test database."""

import argparse
import sqlite3
from contextlib import closing
from pathlib import Path


SYNC_TABLES = (
    "decision_log",
    "matching_checkpoint",
    "source_checkpoints",
    "identity_reviews",
    "identity_separations",
    "field_reviews",
    "contact_links",
    "contacts",
)


def reset_test_database(database: Path) -> bool:
    if not database.exists():
        return False
    uri = database.resolve().as_uri() + "?mode=rw"
    with closing(sqlite3.connect(uri, uri=True)) as connection, connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("BEGIN IMMEDIATE")
        tables = {name for (name,) in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        )}
        if not {"contacts", "contact_links"} <= tables:
            raise ValueError(f"{database} is not an initialized contact-sync database.")
        for table in SYNC_TABLES:
            if table in tables:
                connection.execute(f"DELETE FROM {table}")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path, nargs="?", default=Path("contact_links.sqlite3"),
                        help="Test database to clear (default: contact_links.sqlite3)")
    args = parser.parse_args()
    try:
        reset = reset_test_database(args.database)
    except (OSError, sqlite3.Error, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    if reset:
        print(f"Cleared contact-sync state in {args.database}.")
    else:
        print(f"No database exists at {args.database}. The next sync will start fresh.")


if __name__ == "__main__":
    main()
