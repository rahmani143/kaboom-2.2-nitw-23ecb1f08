"""Show pending identity and field reviews as actionable cards."""

import tkinter as tk
from dataclasses import dataclass
from tkinter import ttk

from .home_gui import BG, BLUE, BORDER, INK, MUTED, WHITE
from .rounded_widgets import RoundedButton, RoundedCard


@dataclass(frozen=True)
class QueueReview:
    row: str
    name: str
    reason: str
    kind: str
    reopened: bool = False


class ReviewQueuePage(tk.Frame):
    def __init__(self, parent, open_review, add_files, explain):
        super().__init__(parent, bg=BG, padx=20, pady=18)
        self.open_review, self.add_files, self.explain = open_review, add_files, explain
        self.reviews = []
        self.targets = {}
        self.loaded = False
        tk.Label(self, text="Needs your check", bg=BG, fg=INK,
                 font=("Segoe UI", 24, "bold")).pack(anchor="w")
        tk.Label(self, text="Compare the records and make a choice. Your answers are remembered.",
                 bg=BG, fg=MUTED).pack(anchor="w", pady=(3, 8))
        header = tk.Frame(self, bg=BG)
        header.pack(fill="x", pady=(0, 10))
        self.total = tk.StringVar()
        tk.Label(header, textvariable=self.total, bg=BG, fg=INK,
                 font=("Segoe UI", 11, "bold")).pack(side="left")
        self.only_reopened = tk.BooleanVar()
        ttk.Checkbutton(header, text="Show reopened only", variable=self.only_reopened,
                        command=self.render).pack(side="right")
        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True)
        self.panels = {}
        for kind, label in (("identity", "Identity check"), ("field", "Detail finalization")):
            panel = ttk.Frame(self.tabs)
            self.tabs.add(panel, text=label)
            canvas = tk.Canvas(panel, bg=BG, highlightthickness=0)
            scroll = ttk.Scrollbar(panel, command=canvas.yview)
            scroll.pack(side="right", fill="y")
            canvas.configure(yscrollcommand=scroll.set)
            canvas.pack(fill="both", expand=True)
            rows = tk.Frame(canvas, bg=BG, padx=8, pady=8)
            item = canvas.create_window(0, 0, window=rows, anchor="nw")
            canvas.bind("<Configure>", lambda event, c=canvas, i=item: c.itemconfigure(i, width=event.width))
            rows.bind("<Configure>", lambda _, c=canvas: c.configure(scrollregion=c.bbox("all")))
            self.panels[kind] = (label, panel, canvas, rows)
        self.render()

    def load(self, reviews, *, loaded):
        self.reviews, self.loaded = reviews, loaded
        self.render()

    def render(self):
        self.targets.clear()
        self.total.set(f"{len(self.reviews)} waiting" if self.loaded else "Start by adding your files.")
        for kind, (label, panel, canvas, rows) in self.panels.items():
            for child in rows.winfo_children():
                child.destroy()
            all_reviews = [review for review in self.reviews if review.kind == kind]
            visible = [review for review in all_reviews if review.reopened or not self.only_reopened.get()]
            self.tabs.tab(panel, text=f"{label} ({len(all_reviews)})")
            if not visible:
                if self.loaded:
                    message = "No reopened reviews here." if self.only_reopened.get() else "All clear here."
                else:
                    message = "Add Salesforce and HubSpot exports, then run sync."
                ttk.Label(rows, text=message).pack(anchor="w", padx=8, pady=8)
                if not self.loaded:
                    ttk.Button(rows, text="Add files", command=self.add_files).pack(anchor="w", padx=8)
            for review in visible:
                card = RoundedCard(rows, fill=WHITE, border=BORDER)
                card.pack(fill="x", pady=(0, 7))
                color = "#EEF2FA" if review.reopened else "#FFF1C2"
                label = "Reopened" if review.reopened else "Needs check"
                button = RoundedButton(card.content, "Open", lambda row=review.row: self.open_review(row),
                                       fill=BLUE, color=WHITE, hover="#1B45B0")
                button.pack(side="right", padx=(10, 0))
                chip = tk.Label(card.content, text=label, bg=color, fg=INK, padx=7, pady=3)
                chip.pack(side="right")
                if review.reopened:
                    self.explain(chip, "New information changed an old match or a previously approved value.")
                title = tk.Label(card.content, text=review.name, bg=WHITE, fg=INK,
                                 font=("Segoe UI", 11, "bold"), anchor="w")
                title.pack(anchor="w", fill="x")
                reason = tk.Label(card.content, text=review.reason, bg=WHITE, fg=MUTED, anchor="w")
                reason.pack(anchor="w", fill="x", pady=(2, 0))
                for cell in (card.content, title, reason):
                    cell.bind("<Double-1>", lambda _, row=review.row: self.open_review(row))
                self.targets[review.row] = (panel, canvas, rows, card, button)
            canvas.yview_moveto(0)

    def focus_review(self, row):
        if row not in self.targets and self.only_reopened.get():
            self.only_reopened.set(False)
            self.render()
        if row not in self.targets:
            return
        panel, canvas, rows, card, button = self.targets[row]
        self.tabs.select(panel)

        def scroll_to():
            if not card.winfo_exists():
                return
            canvas.yview_moveto(card.winfo_y() / max(1, rows.winfo_height()))
            button.focus_set()

        self.after_idle(scroll_to)
