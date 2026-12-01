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
SESSION_STEPS = {flag for flag, _ in GET_STARTED}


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
                        self.flags.update(key for (key,) in connection.execute("SELECT key FROM ui_settings")
                                          if key not in SESSION_STEPS)
            except sqlite3.Error as exc:
                LOGGER.warning("Could not load app tips: %s", exc)

    def has(self, flag):
        return flag in self.flags

    def next_step(self):
        return next(((flag, title) for flag, title in GET_STARTED if not self.has(flag)), None)

    def subscribe(self, callback):
        self.listeners.append(callback)
        return lambda: self.listeners.remove(callback)

    def guide_geometry(self):
        if not self.path.is_file():
            return None
        try:
            with closing(sqlite3.connect(self.path)) as connection:
                table = connection.execute(
                    "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'guide_window'"
                ).fetchone()
                if table:
                    columns = {row[1] for row in connection.execute("PRAGMA table_info(guide_window)")}
                    position = "position" if "position" in columns else "NULL"
                    return connection.execute(
                        f"SELECT width, height, {position} FROM guide_window WHERE id = 1"
                    ).fetchone()
        except sqlite3.Error as exc:
            LOGGER.warning("Could not load guide window settings: %s", exc)
        return None

    def save_guide_geometry(self, geometry):
        try:
            with closing(sqlite3.connect(self.path)) as connection, connection:
                connection.execute("""
                    CREATE TABLE IF NOT EXISTS guide_window (
                        id INTEGER PRIMARY KEY CHECK (id = 1),
                        width INTEGER NOT NULL,
                        height INTEGER NOT NULL,
                        position TEXT
                    )
                """)
                columns = {row[1] for row in connection.execute("PRAGMA table_info(guide_window)")}
                if "position" not in columns:
                    connection.execute("ALTER TABLE guide_window ADD COLUMN position TEXT")
                connection.execute(
                    "INSERT OR REPLACE INTO guide_window (id, width, height, position) VALUES (1, ?, ?, ?)",
                    geometry,
                )
        except sqlite3.Error as exc:
            LOGGER.warning("Could not save guide window settings: %s", exc)

    def dialog_position(self, title):
        if self.path.is_file():
            try:
                with closing(sqlite3.connect(self.path)) as connection:
                    table = connection.execute(
                        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'dialog_positions'"
                    ).fetchone()
                    if table:
                        row = connection.execute(
                            "SELECT position FROM dialog_positions WHERE title = ?", (title,)
                        ).fetchone()
                        return row[0] if row else None
            except sqlite3.Error as exc:
                LOGGER.warning("Could not load dialog position: %s", exc)
        return None

    def save_dialog_position(self, title, position):
        try:
            with closing(sqlite3.connect(self.path)) as connection, connection:
                connection.execute("""
                    CREATE TABLE IF NOT EXISTS dialog_positions (
                        title TEXT PRIMARY KEY,
                        position TEXT NOT NULL
                    )
                """)
                connection.execute("INSERT OR REPLACE INTO dialog_positions VALUES (?, ?)", (title, position))
        except sqlite3.Error as exc:
            LOGGER.warning("Could not save dialog position: %s", exc)

    def mark(self, flag):
        if self.has(flag):
            return
        self.flags.add(flag)
        if flag not in SESSION_STEPS:
            try:
                with closing(sqlite3.connect(self.path)) as connection, connection:
                    connection.execute("CREATE TABLE IF NOT EXISTS ui_settings (key TEXT PRIMARY KEY)")
                    connection.execute("INSERT OR IGNORE INTO ui_settings VALUES (?)", (flag,))
            except sqlite3.Error as exc:
                LOGGER.warning("Could not save app tips: %s", exc)
        for callback in tuple(self.listeners):
            callback()
