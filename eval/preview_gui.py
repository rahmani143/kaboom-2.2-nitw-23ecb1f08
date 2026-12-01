"""Show proposed sync changes before the user applies them."""

import tkinter as tk
from dataclasses import asdict
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText

from .contact_review_gui import FIELD_LABELS
from .home_gui import BG, BLUE, BORDER, INK, MUTED, WHITE
from .json_export_gui import json_export_controls
from .rounded_widgets import RoundedButton, RoundedCard
from .trait_tables import TraitTable, display_value


class PreviewPage(tk.Frame):
    def __init__(self, parent, apply, cancel):
        super().__init__(parent, background=BG, padx=20, pady=16)
        self.summary = {}
        self.rows = []
        tk.Label(self, text="Preview only. Nothing has been saved yet.", background="#EEF2FA",
                 foreground="#194A75", padx=10, pady=8, anchor="w").pack(fill="x", pady=(0, 10))
        header = tk.Frame(self, background=BG)
        header.pack(fill="x", pady=(0, 12))
        tk.Label(header, text="Preview of changes", background=BG, foreground=INK,
                 font=("Segoe UI", 23, "bold")).pack(side="left")
        RoundedButton(header, "Apply these changes", apply, fill=BLUE, color=WHITE,
                      hover="#1B45B0").pack(side="right")
        RoundedButton(header, "Cancel", cancel, fill=WHITE, color=INK,
                      hover="#EEF2FA", outline=BORDER).pack(side="right", padx=8)
        self.stats = {}
        tiles = tk.Frame(self, background=BG)
        tiles.pack(fill="x", pady=(0, 10))
        for index, title in enumerate(("New people", "New links", "Detail changes", "Waiting for you")):
            tile = RoundedCard(tiles, fill=WHITE, border=BORDER)
            tile.grid(row=0, column=index, sticky="nsew", padx=(0, 6))
            tiles.columnconfigure(index, weight=1, uniform="tiles")
            count = tk.StringVar(value="0")
            tk.Label(tile.content, textvariable=count, background=WHITE, foreground=INK,
                     font=("Segoe UI", 21, "bold")).pack(anchor="w")
            tk.Label(tile.content, text=title, background=WHITE, foreground=MUTED).pack(anchor="w")
            self.stats[title] = count
        footer = tk.Frame(self, background=BG)
        footer.pack(side="bottom", fill="x", pady=(8, 0))
        json_export_controls(footer, "sync-preview.json", lambda: {
            "summary": self.summary, "changes": [asdict(change) for change in self.rows],
        }).pack(side="left")
        self.notice = tk.StringVar(value="Apply saves the previewed changes to the selected database.")
        tk.Label(footer, textvariable=self.notice, background=BG, foreground=MUTED,
                 wraplength=595).pack(side="left", padx=(10, 0))
        self.detail = ScrolledText(self, height=4, wrap="word", state="disabled", font=("Segoe UI", 10))
        self.detail.pack(side="bottom", fill="x", pady=(8, 0))
        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True)
        self.tables = {}
        for title, columns in (
            ("New people", ("Person", "CRM records")),
            ("New links", ("Person", "CRM record to link")),
            ("Detail changes", ("Person", "Detail", "Before", "After", "Why")),
            ("Waiting for you", ("Person", "What needs review", "Why")),
        ):
            table = TraitTable(self.tabs, columns)
            self.tabs.add(table, text=title)
            table.tree.tag_configure("detail", background="#EEF2FA")
            table.tree.bind("<<TreeviewSelect>>", lambda _, key=title: self.show_detail(key))
            self.tables[title] = table
        self.tabs.bind("<<NotebookTabChanged>>", lambda _: self.show_detail())
        self.details = {}

    def load(self, summary, rows):
        self.summary, self.rows = summary, rows
        self.notice.set("Apply saves the previewed changes to the selected database.")
        items = {title: [] for title in self.tables}
        for change in rows:
            why = change.detail.splitlines()[0]
            if change.action == "New contact":
                items["New people"].append(((change.person, ", ".join(change.source_ids)), change.detail))
            for uid in change.added_ids:
                items["New links"].append(((change.person, uid), change.detail))
            if change.action == "Update field":
                items["Detail changes"].append(((
                    change.person, FIELD_LABELS.get(change.field, change.field),
                    display_value(change.before), display_value(change.after), why,
                ), change.detail))
            elif change.action.endswith("review"):
                field = FIELD_LABELS.get(change.field, "Identity")
                items["Waiting for you"].append(((change.person, field, why), change.detail))
        self.details.clear()
        for title, table in self.tables.items():
            entries = items[title]
            self.stats[title].set(str(len(entries)))
            self.tabs.tab(table, text=f"{title} ({len(entries)})")
            table.tree.delete(*table.tree.get_children())
            for values, detail in entries:
                row = table.tree.insert("", "end", values=values, tags=("detail",) if title == "Detail changes" else ())
                self.details[title, row] = detail
        first = next((title for title, entries in items.items() if entries), "Detail changes")
        self.tabs.select(self.tables[first])
        self.show_detail()

    def show_detail(self, title=None):
        if title is None:
            active = self.tabs.select()
            title = next((key for key, table in self.tables.items() if str(table) == active), None)
        selected = self.tables[title].tree.selection() if title else ()
        contents = (self.details.get((title, selected[0]), "") if selected
                    else "Select a row to see its source records and evidence.")
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("1.0", contents)
        self.detail.configure(state="disabled")
