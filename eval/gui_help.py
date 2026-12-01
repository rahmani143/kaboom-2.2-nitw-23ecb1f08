"""First-use instructions and previews for clipped desktop text."""

import tkinter as tk
from tkinter import font, ttk

from .home_gui import BG, BLUE, BORDER, INK, MUTED, NAV, WHITE
from .onboarding import GET_STARTED
from .rounded_widgets import RoundedButton, RoundedCard


class HoverHelp:
    def __init__(self, root):
        self.root = root
        self.popup = None
        self.pending = None
        self.target = None
        root.bind_class("Treeview", "<Motion>", self._table_cell, add="+")
        for widget_class in ("Treeview", "TLabel", "Label", "TEntry"):
            root.bind_class(widget_class, "<Leave>", self.hide, add="+")
            root.bind_class(widget_class, "<ButtonPress>", self.hide, add="+")
        for widget_class in ("TLabel", "Label", "TEntry"):
            root.bind_class(widget_class, "<Motion>", self._clipped_text, add="+")

    def explain(self, widget, text):
        widget.bind("<Enter>", lambda event: self.schedule(event, "help", text), add="+")
        widget.bind("<Leave>", self.hide, add="+")
        widget.bind("<ButtonPress>", self.hide, add="+")

    def _table_cell(self, event):
        table = event.widget
        row, column = table.identify_row(event.y), table.identify_column(event.x)
        if not column:
            self.hide()
            return
        if table.identify_region(event.x, event.y) == "heading":
            text = table.heading(column, "text")
            style = table.cget("style") or "Treeview"
            width = int(table.column(column, "width"))
        elif row and table.bbox(row, column):
            text = table.item(row, "text") if column == "#0" else table.set(row, column)
            style = table.cget("style") or "Treeview"
            _, _, width, _ = table.bbox(row, column)
            if column == "#0":
                width -= 20
        else:
            self.hide()
            return
        face = ttk.Style(table).lookup(style, "font") or "TkDefaultFont"
        if text and ("\n" in text or font.Font(root=table, font=face).measure(text) > width - 12):
            self.schedule(event, (row, column), text)
        else:
            self.hide()

    def _clipped_text(self, event):
        widget = event.widget
        if widget.winfo_class() == "TEntry":
            text = widget.get()
            clipped = font.Font(root=widget, font=widget.cget("font") or "TkDefaultFont").measure(text)
            clipped = clipped > widget.winfo_width() - 12
        else:
            variable = widget.cget("textvariable")
            text = str(widget.getvar(variable) if variable else widget.cget("text"))
            clipped = (widget.winfo_reqwidth() > widget.winfo_width()
                       or widget.winfo_reqheight() > widget.winfo_height())
        if text and clipped:
            self.schedule(event, "text", text)
        else:
            self.hide()

    def schedule(self, event, key, text):
        target = (event.widget, key)
        if target == self.target:
            return
        self.hide()
        self.target = target
        self.pending = self.root.after(450, self._show, event.widget, event.x_root, event.y_root, text)

    def _show(self, widget, x, y, text):
        self.pending = None
        if not widget.winfo_exists():
            return
        popup = tk.Toplevel(widget.winfo_toplevel())
        self.popup = popup
        popup.overrideredirect(True)
        popup.attributes("-topmost", True)
        tk.Label(popup, text=text, background="#FFF9E8", foreground="#242424", justify="left",
                 padx=10, pady=6, relief="solid", borderwidth=1, wraplength=530).pack()
        popup.update_idletasks()
        left = max(0, min(x + 12, popup.winfo_screenwidth() - popup.winfo_reqwidth()))
        top = y + 18
        if top + popup.winfo_reqheight() > popup.winfo_screenheight():
            top = max(0, y - popup.winfo_reqheight() - 8)
        popup.geometry(f"+{left}+{top}")

    def hide(self, event=None):
        self.target = None
        if self.pending is not None:
            self.root.after_cancel(self.pending)
            self.pending = None
        if self.popup is not None:
            if self.popup.winfo_exists():
                self.popup.destroy()
            self.popup = None


TAB_GUIDE = {
    "Mapped records": "Select a row to see the original CRM fields.",
    "Contacts by person": "Select a person, then tick the panes you want to compare. Right-click for field review or a split.",
    "To be reviewed": "Select a row to see why it needs attention. Double-click or press Enter to open the review.",
    "Decision log": "Select a row to see the reason. Double-click or press Enter to jump to a pending review.",
    "Run summary": "Select a metric to see what it counts or which CRM records went missing.",
}


TOUR_STEPS = (
    ("Add your files", "Choose the folder containing the Salesforce and HubSpot CSVs. "
     "Click Load exports if you want to inspect the records first.", "Add files"),
    ("Preview the changes", "Click Preview to see links, field changes, and pending reviews. "
     "Choose Apply these changes when you are ready, or Cancel to go back.", "Add files"),
    ("Check uncertain matches", "Open Identity check to decide whether records belong to the same person. "
     "Open Detail finalization to choose between conflicting CRM values.", "Needs your check"),
    ("Look up a person", "Select a name in People. Tick Salesforce, HubSpot, or Proposed values "
     "to compare those panes. Right-click the person for field review or to split a link.", "People"),
    ("See why things changed", "Open What changed and select a decision to see its evidence. "
     "Use Last update summary for the run counts.", "What changed"),
)


def open_guide(root, navigate, onboarding=None):
    existing = root.children.get("contactsync_guide")
    if existing is not None:
        existing.lift()
        return existing
    window = tk.Toplevel(root, name="contactsync_guide")
    window.title("How to use ContactSync")
    window.geometry("770x420")
    window.minsize(690, 400)
    window.transient(root)
    window.bind("<Escape>", lambda _: window.destroy())
    frame = tk.Frame(window, background=BG)
    frame.pack(fill="both", expand=True)
    sidebar = tk.Frame(frame, background=NAV, padx=14, pady=16)
    sidebar.pack(side="left", fill="y")
    tk.Label(sidebar, text="ContactSync", background=NAV, foreground=WHITE,
             font=("Segoe UI", 16, "bold")).pack(anchor="w", pady=(0, 14))
    outline = tk.Frame(sidebar, background=NAV)
    outline.pack(fill="x")
    main = tk.Frame(frame, background=BG, padx=18, pady=16)
    main.pack(side="left", fill="both", expand=True)
    tk.Label(main, text="How to use ContactSync", background=BG, foreground=INK,
             font=("Segoe UI", 20, "bold")).pack(anchor="w")
    progress = tk.StringVar()
    step = tk.IntVar()
    heading = tk.StringVar()
    description = tk.StringVar()
    tk.Label(main, textvariable=progress, background=BG, foreground=MUTED).pack(anchor="w", pady=(5, 3))
    ttk.Progressbar(main, maximum=len(TOUR_STEPS), variable=step).pack(fill="x", pady=(0, 12))
    card = RoundedCard(main, fill=WHITE, border=BORDER)
    card.pack(fill="both", expand=True)
    tk.Label(card.content, textvariable=heading, background=WHITE, foreground=INK,
             font=("Segoe UI", 15, "bold"), anchor="w", justify="left").pack(fill="x")
    paragraph = tk.Label(card.content, textvariable=description, background=WHITE, foreground=MUTED,
                         anchor="w", justify="left")
    paragraph.pack(fill="x", pady=(6, 12))
    card.content.bind("<Configure>", lambda event: paragraph.configure(wraplength=max(260, event.width - 15)))
    controls = tk.Frame(main, background=BG)
    controls.pack(side="bottom", fill="x", pady=(10, 0))
    index = 0

    def render():
        title, steps, page = TOUR_STEPS[index]
        completed = sum(onboarding.has(flag) for flag, _ in GET_STARTED) if onboarding else 0
        progress.set(f"Step {index + 1} of {len(TOUR_STEPS)} · {completed} steps completed")
        step.set(index + 1)
        heading.set(title)
        description.set(steps)
        back.state(["!disabled"] if index else ["disabled"])
        forward.set_text("Finish" if index == len(TOUR_STEPS) - 1 else "Next")
        jump.set_text(f"Open {page}")
        for position, button in enumerate(step_buttons):
            button.set_fill(BLUE if position == index else NAV)
            done = onboarding and onboarding.has(GET_STARTED[position][0])
            button.set_text(f"{'✓' if done else str(position + 1) + '.'} {TOUR_STEPS[position][0]}")

    def select(position):
        nonlocal index
        index = position
        render()

    def move(step):
        if index + step == len(TOUR_STEPS):
            window.destroy()
        elif 0 <= index + step < len(TOUR_STEPS):
            select(index + step)

    def open_page():
        page = TOUR_STEPS[index][2]
        navigate(page)

    step_buttons = []
    for position, (title, _, _) in enumerate(TOUR_STEPS):
        button = RoundedButton(outline, f"{position + 1}. {title}", lambda i=position: select(i),
                               fill=NAV, color=WHITE, hover="#29416D", anchor="w")
        button.pack(fill="x", pady=2)
        step_buttons.append(button)

    jump = RoundedButton(card.content, "Open page", open_page,
                         fill=WHITE, color=BLUE, hover="#EEF2FA", outline=BORDER)
    jump.pack(anchor="w")
    ttk.Button(controls, text="Close guide", command=window.destroy).pack(side="left")
    forward = RoundedButton(controls, "Next", lambda: move(1), fill=BLUE, color=WHITE, hover="#1B45B0")
    forward.pack(side="right")
    back = ttk.Button(controls, text="Back", command=lambda: move(-1))
    back.pack(side="right", padx=6)
    if onboarding:
        stop_updates = onboarding.subscribe(render)
        window.bind("<Destroy>", lambda event: stop_updates() if event.widget is window else None, add="+")
    render()
    forward.focus_set()
    return window
