"""Desktop interface for inspecting CSV mappings and persistent contact links."""

import json
import sqlite3
import tkinter as tk
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from .contact_review_gui import FIELD_LABELS, open_contact_review
from .evaluation import evaluate
from .evaluation_gui import open_evaluation_results
from .links import IdentityReview, IdentitySplit, sync_links
from .preview import preview_sync
from .preview_gui import open_preview
from .records import load_run


class SyncWindow:
    def __init__(self, root):
        self.root = root
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.details = {}
        self.review_rows = {}
        self.bases = {}
        self.basis_rows = {}
        self.review_context = None
        self.busy = False
        root.title("CRM Contact Sync")
        root.geometry("1080x700")
        root.minsize(780, 500)
        root.protocol("WM_DELETE_WINDOW", self.close)

        frame = ttk.Frame(root, padding=16)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(3, weight=1)
        ttk.Label(frame, text="CRM Contact Sync", font=("Segoe UI", 19, "bold")).grid(
            row=0, column=0, sticky="w", pady=(0, 12)
        )

        inputs = ttk.Frame(frame)
        inputs.grid(row=1, column=0, sticky="ew")
        inputs.columnconfigure(1, weight=1)
        self.exports = tk.StringVar(value=str(Path("data").resolve()))
        self.database = tk.StringVar(value=str(Path("contact_links.sqlite3").resolve()))
        for row, (label, variable, picker) in enumerate((
            ("Export folder", self.exports, self.choose_exports),
            ("Link database", self.database, self.choose_database),
        )):
            ttk.Label(inputs, text=label).grid(row=row, column=0, sticky="w", padx=(0, 10))
            ttk.Entry(inputs, textvariable=variable).grid(row=row, column=1, sticky="ew", pady=4)
            ttk.Button(inputs, text="Browse", command=picker).grid(row=row, column=2, padx=(8, 0))

        actions = ttk.Frame(frame)
        actions.grid(row=2, column=0, sticky="ew", pady=12)
        self.load_button = ttk.Button(actions, text="Load exports", command=lambda: self.start(False))
        self.sync_button = ttk.Button(actions, text="Run sync", command=lambda: self.start(True))
        self.preview_button = ttk.Button(actions, text="Dry run", command=self.start_preview)
        self.evaluation_button = ttk.Button(actions, text="Run evaluation", command=self.start_evaluation)
        self.load_button.pack(side="left", padx=(0, 8))
        self.sync_button.pack(side="left", padx=(0, 8))
        self.preview_button.pack(side="left", padx=(0, 8))
        self.evaluation_button.pack(side="left", padx=(0, 12))
        self.status = tk.StringVar(value="Load exports to inspect their field mappings.")
        ttk.Label(actions, textvariable=self.status, wraplength=650).pack(side="left", fill="x", expand=True)

        self.results_panes = ttk.Panedwindow(frame, orient=tk.VERTICAL)
        self.results_panes.grid(row=3, column=0, sticky="nsew")
        self.tabs = ttk.Notebook(self.results_panes)
        self.results_panes.add(self.tabs, weight=3)
        self.records = self.table("Mapped records", ("Source record", "Name", "Email", "Title", "Company"))
        self.links = self.table("Contacts by person", ("Person", "Salesforce IDs", "HubSpot IDs", "This run"))
        self.reviews = self.table("To be reviewed", ("Person or Salesforce ID", "Field or HubSpot ID",
                                                     "Confidence or type", "Rule or reason"))
        self.log = self.table("Decision log", ("Person or pair", "Decision", "Status", "Details"))
        self.summary = self.table("Run summary", ("Metric", "Count"))
        for table in (self.links, self.log, self.reviews):
            table.bind("<Button-3>", lambda event, target=table: self.basis_menu(event, target))
        self.reviews.bind("<Double-1>", self.open_field_review)
        details_panel = ttk.Frame(self.results_panes, padding=(0, 4, 0, 0))
        self.results_panes.add(details_panel, weight=2)
        details_panel.rowconfigure(0, weight=1)
        details_panel.columnconfigure(0, weight=1)
        self.detail = ScrolledText(details_panel, height=10, wrap="word", state="disabled",
                                   font=("Consolas", 10))
        self.detail.grid(row=0, column=0, sticky="nsew")
        self.comparison = ttk.Frame(details_panel)
        self.comparison.grid(row=0, column=0, sticky="nsew")
        self.comparison.rowconfigure(1, weight=1)
        self.comparison.columnconfigure(0, weight=1)
        self.contact_id = ttk.Label(self.comparison)
        self.contact_id.grid(row=0, column=0, sticky="w")
        self.contact_panes = ttk.Panedwindow(self.comparison, orient=tk.HORIZONTAL)
        self.contact_panes.grid(row=1, column=0, sticky="nsew")
        self.reset_contact_sizes = True
        self.contact_panes.bind("<Configure>", self.reset_contact_layout)
        self.source_details = {}
        self.source_details["sf"] = self.add_contact_pane("Salesforce")
        self.source_details["hs"] = self.add_contact_pane("HubSpot")
        self.resolution = self.add_contact_pane("Proposed values")
        self.comparison.grid_remove()
        self.review_actions = ttk.Frame(frame)
        self.review_actions.grid(row=4, column=0, sticky="w", pady=(8, 0))
        self.add_review_button("They are different people", "#B42318", False)
        self.add_review_button("They are the same person", "#157348", True)
        self.review_actions.grid_remove()
        self.tabs.bind("<<NotebookTabChanged>>", lambda event: self.show_detail())
        self.root.after_idle(self.reset_layout)

    def add_contact_pane(self, title):
        panel = ttk.Frame(self.contact_panes, padding=(4, 0))
        self.contact_panes.add(panel, weight=1)
        ttk.Label(panel, text=title).pack(anchor="w")
        pane = ScrolledText(panel, width=1, height=10, wrap="word",
                            state="disabled", font=("Consolas", 10))
        pane.pack(fill="both", expand=True)
        return pane

    def reset_layout(self):
        self.results_panes.sashpos(0, self.results_panes.winfo_height() * 3 // 5)
        self.reset_contact_sizes = True
        self.reset_contact_layout()

    def reset_contact_layout(self, event=None):
        width = self.contact_panes.winfo_width()
        if self.reset_contact_sizes and self.contact_panes.winfo_ismapped() and width > 1:
            self.contact_panes.sashpos(1, 2 * width // 3)
            self.contact_panes.sashpos(0, width // 3)
            self.contact_panes.sashpos(1, 2 * width // 3)
            self.reset_contact_sizes = False

    def add_review_button(self, label, color, same_person):
        button = tk.Canvas(self.review_actions, width=208, height=36, cursor="hand2",
                           takefocus=True, highlightthickness=0,
                           background=ttk.Style().lookup("TFrame", "background"))
        button.pack(side="left", padx=(0, 8))
        button.create_oval(2, 2, 34, 34, fill=color, outline=color)
        button.create_rectangle(18, 2, 190, 34, fill=color, outline=color)
        button.create_oval(174, 2, 206, 34, fill=color, outline=color)
        button.create_text(104, 18, text=label, fill="white", font=("Segoe UI", 10, "bold"))
        focus = button.create_rectangle(0, 0, 207, 35, outline="#1D4ED8", width=2, state="hidden")
        button.bind("<FocusIn>", lambda event: button.itemconfigure(focus, state="normal"))
        button.bind("<FocusOut>", lambda event: button.itemconfigure(focus, state="hidden"))
        for event in ("<Button-1>", "<Return>", "<space>"):
            button.bind(event, lambda event: self.resolve_review(same_person))

    def table(self, title, columns):
        panel = ttk.Frame(self.tabs, padding=4)
        self.tabs.add(panel, text=title)
        table = ttk.Treeview(panel, columns=columns, show="headings", selectmode="browse")
        for column in columns:
            table.heading(column, text=column)
            table.column(column, width=160, minwidth=85)
        scrollbar = ttk.Scrollbar(panel, command=table.yview)
        scrollbar.pack(side="right", fill="y")
        table.configure(yscrollcommand=scrollbar.set)
        table.pack(fill="both", expand=True)
        table.bind("<<TreeviewSelect>>", lambda event: self.show_detail())
        self.details[table] = {}
        return table

    def choose_exports(self):
        value = filedialog.askdirectory(parent=self.root)
        if value:
            self.exports.set(value)

    def choose_database(self):
        value = filedialog.asksaveasfilename(
            parent=self.root, defaultextension=".sqlite3", confirmoverwrite=False
        )
        if value:
            self.database.set(value)

    def start(self, persist):
        exports = self.exports.get().strip()
        database = self.database.get().strip()
        if not exports or (persist and not database):
            self.status.set("Select an export folder and, for sync, a database path.")
            return
        self.status.set("Running contact sync…" if persist else "Loading exports…")
        future = self.worker.submit(self.run, exports, database if persist else None)
        self.wait_for_run(future, database if persist else None)

    def wait_for_run(self, future, database, review=None, field_review=None, split=None):
        self.set_busy(True)
        self.root.after(50, self.finish, future, database, review, field_review, split)

    def set_busy(self, busy):
        self.busy = busy
        for button in (self.load_button, self.sync_button, self.preview_button, self.evaluation_button):
            button.state(["disabled" if busy else "!disabled"])
        if busy:
            self.review_actions.grid_remove()

    def start_evaluation(self):
        self.start_report("Evaluation", evaluate, open_evaluation_results)

    def start_preview(self):
        exports = self.exports.get().strip()
        database = self.database.get().strip()
        if not exports or not database:
            self.status.set("Select an export folder and a database path for the preview.")
            return
        self.start_report("Dry run", lambda: preview_sync(database, *load_run(exports)), open_preview)

    def start_report(self, title, run, display):
        if self.busy:
            return
        previous_status = self.status.get()
        self.set_busy(True)
        self.status.set(f"{title} in progress…")
        future = self.worker.submit(run)
        self.root.after(50, self.finish_report, future, previous_status, title, display)

    def finish_report(self, future, previous_status, title, display):
        if not future.done():
            self.root.after(50, self.finish_report, future, previous_status, title, display)
            return
        self.set_busy(False)
        self.status.set(previous_status)
        self.show_detail()
        try:
            report = future.result()
        except (OSError, ValueError, sqlite3.Error, AssertionError) as exc:
            messagebox.showerror(f"{title} failed", str(exc), parent=self.root)
            return
        display(self.root, report)

    def resolve_review(self, same_person):
        selected = self.reviews.selection()
        if self.busy or not selected or self.review_context is None:
            return
        decision = self.review_rows.get(selected[0])
        if decision is None or not decision.sf_id or not decision.hs_id:
            return
        database, salesforce, hubspot = self.review_context
        review = IdentityReview(decision.sf_id, decision.hs_id, same_person)
        self.status.set("Saving review decision…")
        future = self.worker.submit(
            lambda: (salesforce, hubspot, sync_links(database, salesforce, hubspot, review))
        )
        self.wait_for_run(future, database, review)

    @staticmethod
    def run(exports, database):
        salesforce, hubspot = load_run(exports)
        result = sync_links(database, salesforce, hubspot) if database is not None else None
        return salesforce, hubspot, result

    def finish(self, future, database, review, field_review, split):
        if not future.done():
            self.root.after(50, self.finish, future, database, review, field_review, split)
            return
        self.set_busy(False)
        try:
            salesforce, hubspot, result = future.result()
        except (OSError, ValueError, sqlite3.Error) as exc:
            self.status.set(str(exc))
            self.show_detail()
            return

        self.review_context = (database, salesforce, hubspot) if result is not None else None
        self.root.after_idle(self.reset_layout)
        self.review_rows.clear()
        self.bases.clear()
        self.basis_rows.clear()
        for table, details in self.details.items():
            table.delete(*table.get_children())
            details.clear()
        self.show_detail()
        for record in salesforce + hubspot:
            row = self.records.insert("", "end", values=(
                record.uid, f"{record.first} {record.last}".strip(), record.email,
                record.title, record.company,
            ))
            raw = json.dumps(dict(record.raw), indent=2, ensure_ascii=False)
            self.details[self.records][row] = f"Modified in UTC: {record.modified.isoformat()}\n\n{raw}"

        if result is None:
            self.tabs.select(0)
            self.status.set(f"Loaded {len(salesforce)} Salesforce and {len(hubspot)} HubSpot records.")
            return
        groups = defaultdict(lambda: defaultdict(list))
        logged_fields = defaultdict(dict)
        for entry in result.log_entries:
            if entry["kind"] == "field":
                logged_fields[entry["contact_id"]][entry["field"]] = {
                    key: entry[key] for key in ("status", "source_values", "usable_source_values",
                                                "chosen_value", "chosen_source", "aliases", "reason",
                                                "suggested_value", "suggested_source")
                }
        for record in salesforce + hubspot:
            contact_id = result.links.get(record.uid)
            if contact_id is not None:
                groups[contact_id][record.source].append(record)
        for contact_id, sources in groups.items():
            sf, hs = sources.get("sf", ()), sources.get("hs", ())
            person = (sf or hs)[0]
            name = f"{person.first} {person.last}".strip() or person.uid
            new_links = sum(record.uid in result.new_source_ids for record in (*sf, *hs))
            status = f"{new_links} new" if new_links else "Reused"
            row = self.links.insert("", "end", values=(
                name, ", ".join(record.source_id for record in sf),
                ", ".join(record.source_id for record in hs), status
            ))
            self.details[self.links][row] = (contact_id, sources, result.fields_by_contact[contact_id])
            self.basis_rows[self.links, row] = (contact_id, None)
            available = {
                record.uid: {"modified_at": record.modified.isoformat(), "values": dict(record.raw)}
                for record in (*sf, *hs)
            }
            self.bases[contact_id] = {
                "person": name, "contact_id": contact_id, "run_id": result.run_id,
                "all_available_records": available, "fields": logged_fields[contact_id],
            }
            decisions = result.fields_by_contact[contact_id]
            pending = [decision for decision in decisions if decision.needs_review]
            log_row = self.log.insert("", "end", values=(
                name, "Contact fields", f"{len(pending)} fields to review",
                ", ".join(FIELD_LABELS[d.field] for d in pending) or "No fields need review"
            ))
            self.basis_rows[self.log, log_row] = (contact_id, None)
            self.details[self.log][log_row] = "\n".join(
                ["Fields that need an admin decision:", *
                 (f"{FIELD_LABELS[d.field]} — {d.reason}" for d in pending),
                 "", "Right-click the person to compare and choose values.", f"Run ID: {result.run_id}"]
                if pending else ["No fields need review.", f"Run ID: {result.run_id}"]
            )
            for decision in decisions:
                if decision.needs_review:
                    field_row = self.reviews.insert("", "end", values=(
                        name, decision.field, "Field review", decision.reason
                    ))
                    self.basis_rows[self.reviews, field_row] = (contact_id, decision.field)
                    self.details[self.reviews][field_row] = (
                        f"{decision.reason}\n\nDouble-click to review the available source values."
                    )
        for decision in result.reviews:
            row = self.reviews.insert("", "end", values=(
                decision.sf_id or "", decision.hs_id or "", decision.confidence, decision.rule
            ))
            self.details[self.reviews][row] = "\n".join([decision.reason, "", *decision.evidence])
            self.review_rows[row] = decision
        for entry in result.log_entries:
            if entry["kind"] == "field":
                continue
            row = self.log.insert("", "end", values=(
                entry.get("person") or " / ".join(entry["source_ids"]),
                entry.get("field", "Identity"), entry["status"], entry["reason"],
            ))
            self.details[self.log][row] = (
                f"Run ID: {result.run_id}\n\n" + json.dumps(entry, indent=2, ensure_ascii=False)
            )
        for label, count in result.summary().items():
            row = self.summary.insert("", "end", values=(label, count))
            self.details[self.summary][row] = f"Run ID: {result.run_id}"
        self.tabs.select(2 if field_review or (review and not review.same_person) else 1)
        rows = self.links.get_children()
        if rows:
            paired = next((row for row in rows if len(self.details[self.links][row][1]) == 2), rows[0])
            if review is not None and review.same_person:
                contact_id = result.links[review.sf_id]
                paired = next(row for row in rows if self.details[self.links][row][0] == contact_id)
            if split is not None:
                contact_id = result.links[split.source_id]
                paired = next(row for row in rows if self.details[self.links][row][0] == contact_id)
            self.links.selection_set(paired)
            self.links.see(paired)
        prefix = ""
        if review is not None:
            prefix = "Saved as same person. " if review.same_person else "Saved as different people. "
        if split is not None:
            prefix = "Moved record to a separate contact. "
        if field_review:
            prefix = "Saved field choices. "
            affected = next((row for row in self.reviews.get_children()
                             if self.basis_rows.get((self.reviews, row)) ==
                             (field_review.contact_id, field_review.field)), None)
            if affected:
                self.reviews.selection_set(affected)
                self.reviews.see(affected)
        field_count = sum(d.needs_review for fields in result.fields_by_contact.values() for d in fields)
        self.status.set(
            f"{prefix}{result.created_contacts} new contacts · {result.created_links} new links · "
            f"{len(result.reviews)} identity reviews · {field_count} field reviews\n"
            f"{result.changed_rows} new or changed rows · {result.unchanged_rows} unchanged · "
            f"{result.omitted_rows} absent · {result.reused_pairs} pair scores reused"
        )

    def basis_menu(self, event, table):
        row = table.identify_row(event.y)
        basis = self.basis_rows.get((table, row))
        if self.busy or basis is None:
            return
        table.selection_set(row)
        menu = tk.Menu(table, tearoff=False)
        menu.add_command(label="Review contact fields", command=lambda: self.show_basis(*basis))
        if len(self.bases[basis[0]]["all_available_records"]) > 1:
            menu.add_command(label="Split linked records…", command=lambda: self.show_split(basis[0]))
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def open_field_review(self, event):
        basis = self.basis_rows.get((self.reviews, self.reviews.identify_row(event.y)))
        if basis and not self.busy:
            self.show_basis(*basis)

    def show_basis(self, contact_id, field=None):
        if not self.busy and self.review_context is not None:
            open_contact_review(self.root, self.bases[contact_id], field, self.save_field_choices)

    def show_split(self, contact_id):
        if self.busy or self.review_context is None:
            return
        basis = self.bases[contact_id]
        window = tk.Toplevel(self.root)
        window.title(f"Split linked records — {basis['person']}")
        window.transient(self.root)
        window.grab_set()
        frame = ttk.Frame(window, padding=16)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Choose the CRM record to move to a separate contact.",
                  wraplength=460).pack(anchor="w")
        ttk.Label(frame, text="The other records will keep their contact ID.",
                  wraplength=460).pack(anchor="w", pady=(3, 12))
        ids = list(basis["all_available_records"])
        choices = [
            f"{'Salesforce' if uid.startswith('sf:') else 'HubSpot'}  ·  {uid.split(':', 1)[1]}"
            for uid in ids
        ]
        record = ttk.Combobox(frame, state="readonly", values=choices, width=45)
        record.pack(fill="x")
        buttons = ttk.Frame(frame)
        buttons.pack(anchor="e", pady=(12, 0))
        ttk.Button(buttons, text="Cancel", command=window.destroy).pack(side="left", padx=(0, 8))

        def submit():
            split = IdentitySplit(contact_id, ids[record.current()])
            database, salesforce, hubspot = self.review_context
            window.destroy()
            self.status.set("Saving contact split…")
            future = self.worker.submit(lambda: (
                salesforce, hubspot, sync_links(database, salesforce, hubspot, split=split)
            ))
            self.wait_for_run(future, database, split=split)

        move = ttk.Button(buttons, text="Move to separate contact", state="disabled", command=submit)
        move.pack(side="left")
        record.bind("<<ComboboxSelected>>", lambda event: move.state(["!disabled"]))

    def save_field_choices(self, actions):
        database, salesforce, hubspot = self.review_context
        self.status.set("Saving field choices…")
        future = self.worker.submit(lambda: (
            salesforce, hubspot, sync_links(database, salesforce, hubspot, field_reviews=actions)
        ))
        self.wait_for_run(future, database, field_review=actions[0])

    def show_detail(self):
        table = (self.records, self.links, self.reviews, self.log, self.summary)[self.tabs.index("current")]
        selected = table.selection()
        value = self.details[table].get(selected[0]) if selected else None
        decision = self.review_rows.get(selected[0]) if table is self.reviews and selected else None
        if not self.busy and decision and decision.sf_id and decision.hs_id:
            self.review_actions.grid()
        else:
            self.review_actions.grid_remove()
        if table is self.links:
            self.detail.grid_remove()
            self.comparison.grid()
            self.root.after_idle(self.reset_contact_layout)
            self.contact_id.configure(text=f"Resolved contact ID: {value[0]}" if value else "")
            for source, pane in self.source_details.items():
                records = value[1].get(source, ()) if value else ()
                contents = ""
                if records:
                    contents = "\n\n".join(
                        f"{record.source_id}\n{json.dumps(dict(record.raw), indent=2, ensure_ascii=False)}"
                        for record in records
                    )
                elif value:
                    contents = "No linked record from this CRM in the selected export."
                self.set_text(pane, contents)
            decisions = value[2] if value else ()
            pending_fields = [FIELD_LABELS[d.field] for d in decisions if d.needs_review]
            blocks = ["Needs review: " + ", ".join(pending_fields)] if pending_fields else []
            for decision in decisions:
                chosen = "Needs field review" if decision.needs_review else decision.value
                if chosen is None:
                    chosen = "No usable value"
                lines = [f"{FIELD_LABELS[decision.field]}: {chosen}", decision.reason]
                if decision.source_id:
                    lines.append(f"From {decision.source_id}")
                if decision.aliases:
                    lines.append("Aliases: " + ", ".join(decision.aliases))
                blocks.append("\n".join(lines))
            self.set_text(self.resolution, "\n\n".join(blocks))
        else:
            self.comparison.grid_remove()
            self.detail.grid()
            self.set_text(self.detail, value or "")

    @staticmethod
    def set_text(widget, contents):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", contents)
        widget.configure(state="disabled")

    def close(self):
        self.worker.shutdown(wait=False)
        self.root.destroy()


def main():
    root = tk.Tk()
    SyncWindow(root)
    root.mainloop()


if __name__ == "__main__":
    main()
