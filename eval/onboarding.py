"""Remember first-use progress independently of the selected link database."""

import sqlite3
import logging
from contextlib import closing
from pathlib import Path


SETTINGS_DATABASE = Path(".contactsync_ui.sqlite3")
LOGGER = logging.getLogger(__name__)
GET_STARTED = (
    ("files_added", "Add your two files"),
    ("previewed", "Preview what will change"),
    ("first_answer", "Answer your first check"),
    ("people_seen", "Look up a person"),
    ("history_seen", "See what changed"),
)


class Onboarding:
    def __init__(self):
        self.path = SETTINGS_DATABASE
        self.flags = set()
        self.listeners = []
        if self.path.is_file():
            try:
                with closing(sqlite3.connect(self.path)) as connection:
                    table = connection.execute(
                        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'ui_settings'"
                    ).fetchone()
                    if table:
                        self.flags.update(key for (key,) in connection.execute("SELECT key FROM ui_settings"))
            except sqlite3.Error as exc:
                LOGGER.warning("Could not load app tips: %s", exc)

    def has(self, flag):
        return flag in self.flags

    def next_step(self):
        return next(((flag, title) for flag, title in GET_STARTED if not self.has(flag)), None)

    def subscribe(self, callback):
        self.listeners.append(callback)
        return lambda: self.listeners.remove(callback)

    def mark(self, flag):
        if self.has(flag):
            return
        self.flags.add(flag)
        try:
            with closing(sqlite3.connect(self.path)) as connection, connection:
                connection.execute("CREATE TABLE IF NOT EXISTS ui_settings (key TEXT PRIMARY KEY)")
                connection.execute("INSERT OR IGNORE INTO ui_settings VALUES (?)", (flag,))
        except sqlite3.Error as exc:
            LOGGER.warning("Could not save app tips: %s", exc)
        for callback in tuple(self.listeners):
            callback()
