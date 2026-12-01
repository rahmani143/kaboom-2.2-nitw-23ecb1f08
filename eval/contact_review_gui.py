"""Show a contact's fields side by side and stage reviewer choices."""

import tkinter as tk
from tkinter import ttk

from .field_reviews import FieldReview
from .json_export_gui import json_export_controls
from .trait_tables import display_value


FIELD_LABELS = {
    "first": "First name", "last": "Last name", "email": "Email", "phone": "Phone",
    "title": "Job title", "company": "Company", "optout": "Email opt-out",
}


def _crm(uid):
    return "Salesforce" if uid.startswith("sf:") else "HubSpot"


def open_contact_review(root, basis, initial_field, save):
    window = tk.Toplevel(root)
    window.title(f"Review contact — {basis['person']}")
    window.geometry("1120x655")
    window.minsize(800, 475)
    window.transient(root)
    window.grab_set()
    window.bind("<Escape>", lambda _: window.destroy())
    frame = ttk.Frame(window, padding=16)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text=f"Review details for {basis['person']}",
              font=("Segoe UI", 18, "bold")).pack(anchor="w")
    ttk.Label(frame, text="Compare the two lists and choose what to keep for each detail.").pack(
        anchor="w", pady=(4, 2)
    )
    ttk.Label(frame, text=" · ".join(basis["all_available_records"]), wraplength=750).pack(anchor="w")
    fields = basis["fields"]
    pending = [FIELD_LABELS[key] for key, field in fields.items() if field["status"] == "needs review"]
    note = "Needs your check: " + ", ".join(pending) if pending else "No details need your check."
    ttk.Label(frame, text=note, wraplength=750, foreground="#674600" if pending else "#175C35").pack(
        anchor="w", pady=(3, 10)
    )

    staged = {}
    footer = ttk.Frame(frame)
    footer.pack(side="bottom", fill="x", pady=(12, 0))
    json_export_controls(footer, "contact-fields.json", lambda: {
        **basis, "unsaved_choices": staged,
    }).pack(side="left")
    ttk.Button(footer, text="Cancel", command=window.destroy).pack(side="right")

    def apply():
        actions = tuple(FieldReview(basis["contact_id"], field, uid) for field, uid in staged.items())
        window.destroy()
        save(actions)

    save_button = ttk.Button(footer, text="Save all choices", state="disabled", command=apply)
    save_button.pack(side="right", padx=8)
    tally = ttk.Label(footer)
    tally.pack(side="right")

    body = ttk.Frame(frame)
    body.pack(fill="both", expand=True)
    canvas = tk.Canvas(body, background="white", highlightthickness=0)
    scrollbar = ttk.Scrollbar(body, command=canvas.yview)
    scrollbar.pack(side="right", fill="y")
    canvas.configure(yscrollcommand=scrollbar.set)
    canvas.pack(fill="both", expand=True)
    rows = tk.Frame(canvas, background="white")
    content = canvas.create_window(0, 0, window=rows, anchor="nw")
    rows.bind("<Configure>", lambda _: canvas.configure(scrollregion=canvas.bbox("all")))
    controls = {}
    for col, title in enumerate(("Detail", "Salesforce", "HubSpot", "Suggested / kept", "Your choice")):
        tk.Label(rows, text=title, background="#EEF2FA", foreground="#1B2333",
                 font=("Segoe UI", 10, "bold"), padx=8, pady=8, anchor="w").grid(
                     row=0, column=col, sticky="nsew"
                 )
        rows.columnconfigure(col, weight=(1, 2, 2, 2, 2)[col], uniform="field_review")

    def show_row(index, field, decision):
        pending = decision["status"] == "needs review"
        background = "#FFF6E0" if pending else "white"
        cells = []
        values = [FIELD_LABELS[field]]
        for prefix in ("sf:", "hs:"):
            values.append(" | ".join(dict.fromkeys(
                display_value(value) for uid, value in decision["source_values"].items() if uid.startswith(prefix)
            )) or "—")
        suggested = decision.get("suggested_value")
        suggestion_id = decision.get("suggested_source")
        chosen = decision["chosen_value"]
        proposed = display_value(chosen)
        if pending:
            proposed = f"{display_value(suggested)} ({_crm(suggestion_id)})" if suggestion_id else "Needs your check"
        values.append(proposed)
        for col, value in enumerate(values):
            cell = tk.Label(rows, text=value, background=background, foreground="#1B2333",
                            anchor="w", justify="left", padx=8, pady=7)
            cell.grid(row=index * 2 + 1, column=col, sticky="nsew")
            cells.append(cell)
        why = tk.Label(rows, text=decision["reason"], background=background, foreground="#4A5568",
                       anchor="w", justify="left", padx=8, pady=3)
        why.grid(row=index * 2 + 2, column=0, columnspan=5, sticky="ew")
        if field == "optout":
            tk.Label(rows, text="Kept for safety", background=background, foreground="#175C35",
                     anchor="w", padx=8).grid(row=index * 2 + 1, column=4, sticky="nsew")
            return cells, why

        usable = decision["usable_source_values"]
        choices = [("Leave as shown", None)]
        for uid, value in usable.items():
            crm = _crm(uid)
            if sum(_crm(other) == crm for other in usable) > 1:
                crm = f"{crm} · {uid.split(':', 1)[1]}"
            choices.append((f"{display_value(value)} ({crm})", uid))
        choices.append(("Send back to review", None))
        menu = ttk.Combobox(rows, state="readonly", width=18, values=[label for label, _ in choices])
        menu.grid(row=index * 2 + 1, column=4, sticky="ew", padx=6, pady=4)
        menu.current(0)
        controls[field] = menu

        def choose(event=None):
            option = menu.current()
            if option <= 0:
                staged.pop(field, None)
                cells[3].configure(text=proposed)
            else:
                uid = choices[option][1]
                staged[field] = uid
                cells[3].configure(text=display_value(usable[uid]) if uid else "Back to review")
            tally.configure(text=f"{len(staged)} unsaved" if staged else "")
            save_button.state(["!disabled"] if staged else ["disabled"])

        menu.bind("<<ComboboxSelected>>", choose)
        return cells, why

    row_labels = [show_row(index, field, decision) for index, (field, decision) in enumerate(fields.items())]

    def resize(event):
        canvas.itemconfigure(content, width=event.width)
        for cells, why in row_labels:
            for cell in cells:
                col = int(cell.grid_info()["column"])
                width = event.width // 9 * (1 if col == 0 else 2)
                cell.configure(wraplength=max(70, width - 22))
            why.configure(wraplength=max(200, event.width - 28))

    canvas.bind("<Configure>", resize)
    if initial_field in controls:
        window.after_idle(controls[initial_field].focus_set)
    return window
