"""Show a contact's fields side by side and stage reviewer choices."""

import json
import tkinter as tk
from tkinter import ttk

from .field_reviews import FieldReview


FIELD_LABELS = {
    "first": "First name", "last": "Last name", "email": "Email", "phone": "Phone",
    "title": "Job title", "company": "Company", "optout": "Email opt-out",
}


def _display(value):
    if value is None or value == "":
        return "—"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    return str(value)


def open_contact_review(root, basis, initial_field, save):
    window = tk.Toplevel(root)
    window.title(f"Review contact — {basis['person']}")
    window.geometry("980x550")
    window.minsize(760, 430)
    window.transient(root)
    window.grab_set()
    frame = ttk.Frame(window, padding=16)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text=basis["person"], font=("Segoe UI", 17, "bold")).pack(anchor="w")
    fields = basis["fields"]
    pending = [FIELD_LABELS[key] for key, field in fields.items() if field["status"] == "needs review"]
    message = "Needs review: " + ", ".join(pending) if pending else "No fields need review."
    ttk.Label(frame, text=message, wraplength=720).pack(anchor="w", pady=(2, 12))

    grid = ttk.Frame(frame)
    grid.pack(fill="both", expand=True)
    columns = ("Field", "Salesforce", "HubSpot", "Selected value", "Status")
    table = ttk.Treeview(grid, columns=columns, show="headings", selectmode="browse", height=7)
    for column, width in zip(columns, (112, 210, 210, 210, 115)):
        table.heading(column, text=column)
        table.column(column, width=width, minwidth=75)
    scrollbar = ttk.Scrollbar(grid, command=table.yview)
    scrollbar.pack(side="right", fill="y")
    table.configure(yscrollcommand=scrollbar.set)
    table.pack(fill="both", expand=True)
    table.tag_configure("pending", foreground="#895100")
    table.tag_configure("staged", foreground="#157348")
    staged = {}

    evidence = tk.StringVar()
    ttk.Label(frame, textvariable=evidence, wraplength=715, justify="left").pack(
        anchor="w", pady=(10, 6)
    )
    controls = ttk.Frame(frame)
    controls.pack(fill="x")
    source = ttk.Combobox(controls, state="readonly", width=43)
    source.pack(side="left", fill="x", expand=True)
    choices = []

    def render(field):
        record = fields[field]
        sides = [
            " | ".join(dict.fromkeys(_display(value) for uid, value in record["source_values"].items()
                                     if uid.startswith(prefix))) or "—"
            for prefix in ("sf:", "hs:")
        ]
        value = record["chosen_value"]
        status = {"needs review": "Needs review", "reviewed": "Approved", "proposed": "Automatic"}[record["status"]]
        tag = "pending" if record["status"] == "needs review" else ""
        if field in staged:
            uid = staged[field]
            value = record["usable_source_values"].get(uid)
            status = "Will approve" if uid else "Will reopen"
            tag = "staged"
        values = (FIELD_LABELS[field], *sides, _display(value), status)
        if table.exists(field):
            table.item(field, values=values, tags=(tag,))
        else:
            table.insert("", "end", iid=field, values=values, tags=(tag,))

    def select(event=None):
        selection = table.selection()
        if not selection:
            return
        field = selection[0]
        record = fields[field]
        usable = record["usable_source_values"]
        choices[:] = [
            uid for uid, value in usable.items()
            if field != "optout" or value or not any(usable.values())
        ]
        source.configure(values=[f"{uid} — {_display(usable[uid])}" for uid in choices])
        source.set("")
        preferred = staged.get(field, record["chosen_source"] or record.get("suggested_source"))
        if preferred in choices:
            source.current(choices.index(preferred))
        text = record["reason"]
        if record.get("suggested_source") and record["status"] == "needs review":
            text += f" Suggested: {_display(record['suggested_value'])} ({record['suggested_source']})."
        if not choices:
            text += " No usable CRM values are available to approve."
        evidence.set(text)
        use_button.state(["!disabled"] if choices else ["disabled"])

    def stage(reopen=False):
        field = table.selection()[0]
        if not reopen and source.current() < 0:
            source.focus_set()
            return
        staged[field] = None if reopen else choices[source.current()]
        render(field)
        save_button.state(["!disabled"])
        tally.configure(text=f"{len(staged)} unsaved")

    def apply():
        actions = tuple(FieldReview(basis["contact_id"], field, uid) for field, uid in staged.items())
        window.destroy()
        save(actions)

    def copy_evidence():
        root.clipboard_clear()
        root.clipboard_append(json.dumps(basis, indent=2, ensure_ascii=False))

    use_button = ttk.Button(controls, text="Use selected value", command=stage)
    use_button.pack(side="left", padx=(8, 0))
    ttk.Button(controls, text="Send to review", command=lambda: stage(True)).pack(side="left", padx=(8, 0))
    footer = ttk.Frame(frame)
    footer.pack(fill="x", pady=(12, 0))
    ttk.Button(footer, text="Copy evidence", command=copy_evidence).pack(side="left")
    ttk.Button(footer, text="Cancel", command=window.destroy).pack(side="right")
    save_button = ttk.Button(footer, text="Save choices", state="disabled", command=apply)
    save_button.pack(side="right", padx=8)
    tally = ttk.Label(footer)
    tally.pack(side="right")
    for field in fields:
        render(field)
    initial = initial_field or (next(key for key in fields if FIELD_LABELS[key] == pending[0])
                                if pending else next(iter(fields)))
    table.selection_set(initial)
    table.bind("<<TreeviewSelect>>", select)
    select()
