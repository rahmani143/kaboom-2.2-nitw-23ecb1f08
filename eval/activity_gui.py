"""Filter and inspect the saved decision history."""

import tkinter as tk
from datetime import date, datetime
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText

from .contact_review_gui import FIELD_LABELS
from .home_gui import BG, BLUE, BORDER, INK, MUTED, WHITE
from .json_export_gui import json_export_controls
from .rounded_widgets import RoundedButton, RoundedCard
from .trait_tables import TraitTable, display_value


def _labels(entry):
    status = entry["status"]
    human = (status in {"same person", "different people", "grouped", "split", "reviewed"}
             or entry["reason"] == "A reviewer sent this field to review.")
    kind = {
        "linked": "Joined", "same person": "Joined", "grouped": "Group saved",
        "different people": "Kept apart", "split": "Link undone",
        "needs review": "Reopened" if entry.get("rule") == "saved_evidence_shared" else "Sent to review",
    }.get(status, "Detail chosen")
    state = "Waiting" if status == "needs review" else "Undone" if status == "split" else "Done"
    return kind, "Reviewer" if human else "Automatic", state


class ActivityPage(tk.Frame):
    def __init__(self, parent, summary, open_review):
        super().__init__(parent, bg=BG, padx=20, pady=18)
        self.entries, self.visible = [], []
        self.open_review = open_review
        tk.Label(self, text="What changed", bg=BG, fg=INK, font=("Segoe UI", 24, "bold")).pack(anchor="w")
        tk.Label(self, text="Every choice, with the reason.", bg=BG, fg=MUTED).pack(anchor="w")
        actions = tk.Frame(self, bg=BG)
        actions.pack(fill="x", pady=(8, 10))
        RoundedButton(actions, "Last update summary", summary, fill=BLUE, color=WHITE,
                      hover="#1B45B0").pack(side="left")
        json_export_controls(actions, "decision-history.json", lambda: self.visible).pack(side="right")

        filters = RoundedCard(self, fill=WHITE, border=BORDER)
        filters.pack(fill="x", pady=(0, 10))
        self.search, self.kind, self.actor, self.start, self.end = (
            tk.StringVar(value=value) for value in ("", "All types", "Everyone", "", "")
        )
        for index, (label, variable, options) in enumerate((
            ("Find a name or ID", self.search, ()),
            ("Type", self.kind, ("All types", "Joined", "Kept apart", "Group saved", "Link undone",
                                 "Detail chosen", "Sent to review", "Reopened")),
            ("Decided by", self.actor, ("Everyone", "Automatic", "Reviewer")),
            ("From (YYYY-MM-DD)", self.start, ()), ("To (YYYY-MM-DD)", self.end, ()),
        )):
            host = filters.content
            ttk.Label(host, text=label).grid(row=0, column=index, sticky="w", padx=3)
            if options:
                widget = ttk.Combobox(host, textvariable=variable, values=options, state="readonly", width=12)
            else:
                widget = ttk.Entry(host, textvariable=variable, width=15)
            widget.grid(row=1, column=index, sticky="ew", padx=3, pady=(2, 0))
            host.columnconfigure(index, weight=1)
            variable.trace_add("write", lambda *_: self.filter())
        self.notice = tk.StringVar()
        ttk.Label(self, textvariable=self.notice).pack(anchor="w", pady=(0, 5))

        panes = ttk.Panedwindow(self, orient=tk.HORIZONTAL)
        panes.pack(fill="both", expand=True)
        columns = ("When (UTC)", "Person", "What happened", "Why", "Decided by", "Status")
        table = TraitTable(panes, columns, height=13)
        panes.add(table, weight=3)
        self.table = table.tree
        for label, width in zip(columns, (125, 130, 125, 185, 85, 75)):
            self.table.column(label, width=width, minwidth=60)
        for tag, color in (("Done", "#E1F3E8"), ("Waiting", "#FFF1C2"), ("Undone", "#E9EEF5")):
            self.table.tag_configure(tag, background=color)
        self.table.bind("<<TreeviewSelect>>", self.show_evidence)
        self.table.bind("<Double-1>", lambda event: self.visit(self.table.identify_row(event.y)))
        self.table.bind("<Return>", lambda _: self.visit(next(iter(self.table.selection()), "")))

        evidence = ttk.Frame(panes, padding=(8, 0, 0, 0))
        panes.add(evidence, weight=2)
        ttk.Label(evidence, text="Evidence", font=("Segoe UI", 13, "bold")).pack(anchor="w")
        self.facts = TraitTable(evidence, ("Source or field", "Value"), height=6)
        self.facts.pack(fill="both", expand=True, pady=(4, 6))
        self.reason = ScrolledText(evidence, height=5, width=24, wrap="word", state="disabled")
        self.reason.pack(fill="x")
        self.review_button = ttk.Button(evidence, text="Open pending review",
                                        command=lambda: self.visit(next(iter(self.table.selection()), "")))
        self.review_button.pack(anchor="w", pady=(7, 0))
        json_export_controls(evidence, "decision-evidence.json", self.selected_entry).pack(anchor="w", pady=(6, 0))
        self.filter()

    def load(self, entries):
        self.entries = entries
        self.filter()

    def filter(self):
        if not hasattr(self, "table"):
            return
        self.table.delete(*self.table.get_children())
        self.visible = []
        try:
            start, end = (date.fromisoformat(var.get()) if var.get() else None for var in (self.start, self.end))
            if start and end and start > end:
                raise ValueError
        except ValueError:
            self.notice.set("Enter a valid date range in YYYY-MM-DD format.")
            self.show_evidence()
            return
        query = self.search.get().strip().casefold()
        for entry in reversed(self.entries):
            kind, actor, state = _labels(entry)
            timestamp = datetime.fromisoformat(entry["recorded_at"])
            person = entry.get("person", "Unknown name")
            if query not in " ".join([person, *entry["source_ids"]]).casefold():
                continue
            if self.kind.get() not in ("All types", kind) or self.actor.get() not in ("Everyone", actor):
                continue
            if (start and timestamp.date() < start) or (end and timestamp.date() > end):
                continue
            field = FIELD_LABELS.get(entry.get("field"))
            self.table.insert("", "end", iid=str(len(self.visible)), tags=(state,), values=(
                timestamp.strftime("%d %b %Y %H:%M"), person,
                f"{kind} · {field}" if field else kind, entry["reason"], actor, state,
            ))
            self.visible.append(entry)
        self.notice.set(f"{len(self.visible)} decisions shown." if self.entries else "Run sync to see decisions here.")
        self.show_evidence()

    def selected_entry(self):
        selection = self.table.selection()
        return self.visible[int(selection[0])] if selection else None

    def visit(self, row):
        if row and self.visible[int(row)]["status"] == "needs review":
            self.open_review(self.visible[int(row)])

    def show_evidence(self, event=None):
        entry = self.selected_entry()
        self.review_button.state(["!disabled"] if entry and entry["status"] == "needs review" else ["disabled"])
        facts = []
        text = "Select a decision to see the evidence."
        if entry:
            files = {"sf": "salesforce_contacts.csv", "hs": "hubspot_contacts.csv"}
            for uid in entry["source_ids"]:
                facts.append((uid, files.get(uid.partition(":")[0], "CRM export")))
                if uid in entry.get("source_values", {}):
                    facts.append(("Source value", display_value(entry["source_values"][uid])))
                facts.extend((label, display_value(value))
                             for label, value in entry.get("source_records", {}).get(uid, {}).items())
            if entry["kind"] == "field":
                facts.append(("Chosen value", display_value(entry["chosen_value"])))
                facts.append(("Chosen source", display_value(entry["chosen_source"])))
            text = "\n".join([entry["reason"], *entry.get("evidence", ()), f"Recorded: {entry['recorded_at']}"])
        self.facts.set_rows(facts)
        self.reason.configure(state="normal")
        self.reason.delete("1.0", "end")
        self.reason.insert("1.0", text)
        self.reason.configure(state="disabled")
