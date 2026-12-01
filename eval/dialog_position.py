"""Restore the last position of each ContactSync dialog."""

import re
import tkinter as tk


def window_position(window):
    match = re.search(r"[+-][+-]?\d+[+-][+-]?\d+$", window.geometry())
    return match.group() if match else None


def install_dialog_positions(root, settings):
    def on_map(event):
        window = event.widget
        if (not isinstance(window, tk.Toplevel) or window.overrideredirect()
                or window.winfo_name() == "contactsync_guide"
                or getattr(window, "_contactsync_position_tracked", False)):
            return
        title = window.title().partition(" — ")[0]
        if not title:
            return
        window._contactsync_position_tracked = True
        saved = settings.dialog_position(title)
        position = saved or window_position(window)
        if saved:
            window.geometry(saved)

        def moved(event):
            nonlocal position
            if event.widget is window and window.state() == "normal":
                position = window_position(window)

        def closed(event):
            if event.widget is window and position and position != saved:
                settings.save_dialog_position(title, position)

        window.bind("<Configure>", moved, add="+")
        window.bind("<Destroy>", closed, add="+")

    root.bind_all("<Map>", on_map, add="+")
