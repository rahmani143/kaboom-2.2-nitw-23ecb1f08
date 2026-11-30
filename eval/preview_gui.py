"""Show a read-only preview of a prospective sync."""

import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText


def open_preview(root, preview):
    summary, rows = preview
    window = tk.Toplevel(root)
    window.title("Dry run")
    window.geometry("810x530")
    window.minsize(600, 400)
    window.transient(root)
    frame = ttk.Frame(window, padding=14)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text="Dry run", font=("Segoe UI", 17, "bold")).pack(anchor="w")
    ttk.Label(frame, text=(
        f"{summary['New links']} new links · {summary['Contacts with changed values']} contacts with changed values · "
        f"{summary['Unchanged rows']} unchanged input rows"
    ), wraplength=680).pack(anchor="w", pady=(4, 10))
    ttk.Button(frame, text="Close", command=window.destroy).pack(side="bottom", anchor="e", pady=(8, 0))
    detail = ScrolledText(frame, height=8, wrap="word", state="disabled", font=("Segoe UI", 10))
    detail.pack(side="bottom", fill="x", pady=(8, 0))
    panel = ttk.Frame(frame)
    panel.pack(fill="both", expand=True)
    table = ttk.Treeview(panel, columns=("Action", "Person", "Field or IDs"), show="headings", selectmode="browse")
    for column, width in (("Action", 130), ("Person", 190), ("Field or IDs", 350)):
        table.heading(column, text=column)
        table.column(column, width=width, minwidth=100)
    scroll = ttk.Scrollbar(panel, command=table.yview)
    scroll.pack(side="right", fill="y")
    table.configure(yscrollcommand=scroll.set)
    table.pack(fill="both", expand=True)
    for index, (action, name, field, _) in enumerate(rows):
        table.insert("", "end", iid=str(index), values=(action, name, field))

    def show_detail(event=None):
        selected = table.selection()
        contents = rows[int(selected[0])][3] if selected else "No changes or reviews in this preview."
        detail.configure(state="normal")
        detail.delete("1.0", "end")
        detail.insert("1.0", contents)
        detail.configure(state="disabled")

    table.bind("<<TreeviewSelect>>", show_detail)
    if rows:
        table.selection_set("0")
    show_detail()
    return window
