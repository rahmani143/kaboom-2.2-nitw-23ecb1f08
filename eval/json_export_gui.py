"""Shared JSON save and clipboard controls for data dialogs."""

import json
from pathlib import Path
from tkinter import filedialog, messagebox, ttk


def json_export_controls(parent, filename, payload):
    controls = ttk.Frame(parent)
    window = parent.winfo_toplevel()

    def render():
        return json.dumps(payload(), ensure_ascii=False, indent=2) + "\n"

    def download():
        path = filedialog.asksaveasfilename(
            parent=window, title="Download JSON", initialfile=filename,
            defaultextension=".json", filetypes=[("JSON files", "*.json")],
        )
        if not path:
            return
        try:
            Path(path).write_text(render(), encoding="utf-8")
        except OSError as exc:
            messagebox.showerror("Could not save JSON", str(exc), parent=window)
        else:
            save_button.configure(text="JSON saved")

    def copy():
        contents = render()
        window.clipboard_clear()
        window.clipboard_append(contents)
        copy_button.configure(text="JSON copied")

    save_button = ttk.Button(controls, text="Download JSON", command=download)
    save_button.pack(side="left", padx=(0, 6))
    copy_button = ttk.Button(controls, text="Copy JSON", command=copy)
    copy_button.pack(side="left")
    return controls
