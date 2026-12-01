"""Reusable tables for contact details and side-by-side comparisons."""

from tkinter import ttk

from .records import HUBSPOT_FIELDS, SALESFORCE_FIELDS


class TraitTable(ttk.Frame):
    def __init__(self, parent, columns, *, height=8):
        super().__init__(parent)
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(self, show="headings", height=height, selectmode="browse")
        self.set_columns(columns)
        vertical = ttk.Scrollbar(self, command=self.tree.yview)
        horizontal = ttk.Scrollbar(self, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vertical.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")

    def set_columns(self, columns):
        if tuple(self.tree["columns"]) != columns:
            self.tree.configure(columns=columns)
            for index, column in enumerate(columns):
                self.tree.heading(column, text=column)
                width = 105 if index == 0 else {"Value": 155, "Status": 108, "Reason": 260}.get(column, 180)
                self.tree.column(column, width=width, minwidth=min(width, 100), stretch=index > 0)

    def set_rows(self, rows):
        self.tree.delete(*self.tree.get_children())
        for values in rows:
            self.tree.insert("", "end", values=values)


def display_value(value):
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if value is None or value == "":
        return "—"
    return str(value)


def record_traits(record):
    fields = {
        "First name": record.first, "Last name": record.last, "Email": record.email,
        "Phone": record.phone, "Job title": record.title, "Company": record.company,
        "Email opt-out": record.optout, "CRM record ID": record.source_id,
        "Last modified": record.modified.isoformat(),
    }
    mapping = SALESFORCE_FIELDS if record.source == "sf" else HUBSPOT_FIELDS
    columns = set(mapping.values())
    fields.update((key, value) for key, value in record.raw.items() if key not in columns)
    return fields


def comparison_rows(records):
    traits = [record_traits(record) for record in records]
    labels = dict.fromkeys(label for record in traits for label in record)
    return [(label, *(display_value(record.get(label)) for record in traits)) for label in labels]


def record_heading(record):
    crm = "Salesforce" if record.source == "sf" else "HubSpot"
    return f"{crm} · {record.source_id}"


def record_export(record):
    return {"source_id": record.uid, "details": record_traits(record), "original_values": dict(record.raw)}
