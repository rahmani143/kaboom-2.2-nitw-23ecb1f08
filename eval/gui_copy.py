"""Copy visible GUI text without changing records or selections."""

import csv
import io
import tkinter as tk


def _copy(widget, value):
    widget.clipboard_clear()
    widget.clipboard_append(value)


def _copy_rows(table, rows, *, headers=False):
    show_tree = "tree" in table["show"]
    columns = table["columns"]
    output = io.StringIO()
    writer = csv.writer(output, dialect="excel-tab", lineterminator="\n")
    if headers:
        titles = [table.heading(column, "text") for column in columns]
        writer.writerow([table.heading("#0", "text"), *titles] if show_tree else titles)
    for row in rows:
        values = list(table.item(row, "values"))
        writer.writerow([table.item(row, "text"), *values] if show_tree else values)
    _copy(table, output.getvalue().rstrip("\n"))


def copy_table_selection(event):
    table = event.widget
    if table.selection():
        _copy_rows(table, table.selection())
        return "break"


def add_table_copy_actions(menu, table, event):
    row = table.identify_row(event.y)
    column = table.identify_column(event.x)
    if row and column:
        value = table.item(row, "text") if column == "#0" else table.set(row, column)
        menu.add_command(label="Copy cell", command=lambda: _copy(table, value))
    if table.selection():
        menu.add_command(label="Copy selected rows", command=lambda: _copy_rows(table, table.selection()))
    if table.identify_region(event.x, event.y) == "heading" and column:
        label = table.heading(column, "text")
        menu.add_command(label="Copy heading", command=lambda: _copy(table, label))


def show_menu(menu, event):
    menu.bind("<Unmap>", lambda _: menu.after_idle(menu.destroy), add="+")
    try:
        menu.tk_popup(event.x_root, event.y_root)
    finally:
        menu.grab_release()
    return "break"


def _table_menu(event):
    table = event.widget
    row = table.identify_row(event.y)
    if row and row not in table.selection():
        table.selection_set(row)
    menu = tk.Menu(table, tearoff=False)
    add_table_copy_actions(menu, table, event)
    if menu.index("end") is None:
        menu.destroy()
        return
    return show_menu(menu, event)


def _text_menu(event):
    widget = event.widget
    menu = tk.Menu(widget, tearoff=False)
    if widget.tag_ranges("sel"):
        menu.add_command(label="Copy selection",
                         command=lambda: _copy(widget, widget.get("sel.first", "sel.last")))
    menu.add_command(label="Copy all text", command=lambda: _copy(widget, widget.get("1.0", "end-1c")))
    return show_menu(menu, event)


def _visible_text(widget):
    text_variable = widget.cget("textvariable") if "textvariable" in widget.keys() else ""
    return str(widget.getvar(text_variable) if text_variable else widget.cget("text"))


def _label_menu(event):
    widget = event.widget
    text = _visible_text(widget)
    if text:
        menu = tk.Menu(widget, tearoff=False)
        menu.add_command(label="Copy text", command=lambda: _copy(widget, text))
        return show_menu(menu, event)


def _tab_menu(event):
    notebook = event.widget
    try:
        tab = notebook.index(f"@{event.x},{event.y}")
    except tk.TclError:
        return
    menu = tk.Menu(notebook, tearoff=False)
    menu.add_command(label="Copy tab name", command=lambda: _copy(notebook, notebook.tab(tab, "text")))
    return show_menu(menu, event)


def _canvas_menu(event):
    canvas = event.widget
    labels = [canvas.itemcget(item, "text") for item in canvas.find_all() if canvas.type(item) == "text"]
    if labels:
        menu = tk.Menu(canvas, tearoff=False)
        menu.add_command(label="Copy text", command=lambda: _copy(canvas, "\n".join(labels)))
        return show_menu(menu, event)


def install_copy_controls(root):
    root.bind_class("Treeview", "<Control-c>", copy_table_selection, add="+")
    root.bind_class("Treeview", "<Button-3>", _table_menu, add="+")
    root.bind_class("Text", "<Button-3>", _text_menu, add="+")
    for widget_class in ("Label", "TLabel", "TButton", "TCheckbutton"):
        root.bind_class(widget_class, "<Button-3>", _label_menu, add="+")
    root.bind_class("TNotebook", "<Button-3>", _tab_menu, add="+")
    root.bind_class("Canvas", "<Button-3>", _canvas_menu, add="+")
