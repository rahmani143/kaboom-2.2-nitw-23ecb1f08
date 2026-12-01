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
    def __init__(self, parent, open_review):
        super().__init__(parent, bg=BG, padx=20, pady=18)
        self.entries, self.visible = [], []
        self.last_summary = None
        self.open_review = open_review
        tk.Label(self, text="What changed", bg=BG, fg=INK, font=("Segoe UI", 24, "bold")).pack(anchor="w")
        tk.Label(self, text="Every choice, with the reason.", bg=BG, fg=MUTED).pack(anchor="w")
        actions = tk.Frame(self, bg=BG)
        actions.pack(fill="x", pady=(8, 10))
        self.summary_button = RoundedButton(actions, "Last update summary", self.toggle_summary,
                                            fill=BLUE, color=WHITE, hover="#1B45B0")
        self.summary_button.pack(side="left")
        json_export_controls(actions, "decision-history.json", lambda: self.visible).pack(side="right")

        self.summary_card = RoundedCard(self, fill=WHITE, border=BORDER)
        self.summary_text = tk.StringVar(value="Run sync to see the latest counts here.")
        ttk.Label(self.summary_card.content, textvariable=self.summary_text, wraplength=590,
                  justify="left").pack(anchor="w")
        filters = RoundedCard(self, fill=WHITE, border=BORDER)
        filters.pack(fill="x", pady=(0, 10))
        self.search, self.kind, self.actor, self.start, self.end = (
            tk.StringVar(value=value) for value in ("", "All types", "Everyone", "", "")
        )
        self.earlier = tk.BooleanVar(value=False)
        search_bar = ttk.Frame(filters.content)
        search_bar.pack(fill="x")
        ttk.Label(search_bar, text="Find a name or ID").pack(side="left", padx=(0, 6))
        ttk.Entry(search_bar, textvariable=self.search, width=22).pack(side="left")
        self.filter_button = ttk.Button(search_bar, text="More filters", command=self.toggle_filters)
        self.filter_button.pack(side="right")
        self.extra_filters = ttk.Frame(filters.content)
        self.search.trace_add("write", lambda *_: self.filter())
        for index, (label, variable, options) in enumerate((
            ("Type", self.kind, ("All types", "Joined", "Kept apart", "Group saved", "Link undone",
                                 "Detail chosen", "Sent to review", "Reopened")),
            ("Decided by", self.actor, ("Everyone", "Automatic", "Reviewer")),
            ("From (YYYY-MM-DD)", self.start, ()), ("To (YYYY-MM-DD)", self.end, ()),
        )):
            host = self.extra_filters
            ttk.Label(host, text=label).grid(row=0, column=index, sticky="w", padx=3)
            if options:
                widget = ttk.Combobox(host, textvariable=variable, values=options, state="readonly", width=12)
            else:
                widget = ttk.Entry(host, textvariable=variable, width=15)
            widget.grid(row=1, column=index, sticky="ew", padx=3, pady=(2, 0))
            host.columnconfigure(index, weight=1)
            variable.trace_add("write", lambda *_: self.filter())
        ttk.Checkbutton(self.extra_filters, text="Include earlier runs", variable=self.earlier,
                        command=self.filter).grid(row=2, column=0, columnspan=4, sticky="w", pady=(5, 0))
        self.notice = tk.StringVar()
        ttk.Label(self, textvariable=self.notice).pack(anchor="w", pady=(0, 5))

        panes = ttk.Panedwindow(self, orient=tk.HORIZONTAL)
        panes.pack(fill="both", expand=True)
        columns = ("Person", "What happened", "Why", "Status")
        table = TraitTable(panes, columns, height=13)
        panes.add(table, weight=3)
        self.table = table.tree
        for label, width in zip(columns, (135, 145, 180, 76)):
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
                                        command=lambda: self.visit(next(iter(self.table.selection()), ""),
                                                                   open_dialog=True))
        self.review_button.pack(anchor="w", pady=(7, 0))
        json_export_controls(evidence, "decision-evidence.json", self.selected_entry).pack(anchor="w", pady=(6, 0))
        self.filter()

    def toggle_summary(self):
        if self.summary_card.winfo_manager():
            self.summary_card.pack_forget()
            self.summary_button.set_text("Last update summary")
        else:
            self.summary_card.pack(fill="x", after=self.summary_button.master, pady=(0, 10))
            self.summary_button.set_text("Hide update summary")

    def set_summary(self, result):
        self.last_summary = (result.run_id,
            f"{result.changed_rows} new or changed rows · {result.unchanged_rows} unchanged · "
            f"{result.omitted_rows} missing\n"
            f"{result.created_contacts} new people · {result.created_links} new links · "
            f"{result.updated_contacts} people with updated details\n"
            f"Waiting for your check: {result.identity_review_count} identity and {result.field_review_count} detail reviews."
        )

    def toggle_filters(self):
        if self.extra_filters.winfo_manager():
            self.extra_filters.pack_forget()
            self.filter_button.configure(text="More filters")
        else:
            self.extra_filters.pack(fill="x", pady=(8, 0))
            self.filter_button.configure(text="Hide filters")

    def load(self, entries):
        self.entries = entries
        if self.last_summary and entries and self.last_summary[0] == entries[-1]["run_id"]:
            self.summary_text.set(self.last_summary[1])
        else:
            self.summary_text.set("Run sync to see the latest counts here.")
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
        latest = self.entries[-1]["run_id"] if self.entries else None
        for entry in reversed(self.entries):
            kind, actor, state = _labels(entry)
            if not self.earlier.get() and entry["run_id"] != latest:
                continue
            if not query and self.kind.get() == "All types" and entry["status"] == "proposed":
                continue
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
                person, f"{kind} · {field}" if field else kind, entry["reason"], state,
            ))
            self.visible.append(entry)
        self.notice.set(f"{len(self.visible)} decisions shown." if self.entries else "Run sync to see decisions here.")
        self.show_evidence()

    def selected_entry(self):
        selection = self.table.selection()
        return self.visible[int(selection[0])] if selection else None

    def visit(self, row, *, open_dialog=False):
        if row and self.visible[int(row)]["status"] == "needs review":
            self.open_review(self.visible[int(row)], open_dialog=open_dialog)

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
            _, actor, _ = _labels(entry)
            text = "\n".join([entry["reason"], *entry.get("evidence", ()), f"Decided by: {actor}",
                              f"Recorded (UTC): {entry['recorded_at']}"])
        self.facts.set_rows(facts)
        self.reason.configure(state="normal")
        self.reason.delete("1.0", "end")
        self.reason.insert("1.0", text)
        self.reason.configure(state="disabled")
