"""Route wheel scrolling to the scrollable widget under the pointer."""

import tkinter as tk


def install_mouse_scroll(root):
    tag = "ContactSyncMouseScroll"

    def scroll(event):
        if event.num == 4:
            steps = -1
        elif event.num == 5:
            steps = 1
        elif event.delta:
            steps = max(1, abs(event.delta) // 120)
            if event.delta > 0:
                steps = -steps
        else:
            return

        widget = root.winfo_containing(event.x_root, event.y_root) or event.widget
        while widget is not None:
            if hasattr(widget, "yview_scroll"):
                first, last = widget.yview()
                if (steps < 0 and first > 0) or (steps > 0 and last < 1):
                    widget.yview_scroll(steps, "units")
                    return "break"
            widget = widget.master

    def register(event):
        widget = event.widget
        if isinstance(widget, tk.Misc) and tag not in widget.bindtags():
            widget.bindtags((tag, *widget.bindtags()))

    for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        root.bind_class(tag, sequence, scroll)
    root.bind_all("<Map>", register, add="+")
