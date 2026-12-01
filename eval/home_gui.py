"""ContactSync home dashboard."""

from tkinter import Canvas, Frame, Label, StringVar, ttk

from .onboarding import GET_STARTED
from .rounded_widgets import RoundedButton, RoundedCard
from .trait_tables import TraitTable, display_value


BG = "#F4F6FA"
NAV = "#14213D"
BLUE = "#2457D6"
INK = "#1B2333"
MUTED = "#4A5568"
WHITE = "#FFFFFF"
BORDER = "#D8DEE9"


class HomePage(Frame):
    def __init__(self, parent, preview, add_files, open_review, decide, onboarding,
                 walkthrough_actions, mark):
        super().__init__(parent, background=BG)
        self.open_review = open_review
        self.decide = decide
        self.onboarding, self.mark = onboarding, mark
        self.cases = []
        self.index = 0
        self.canvas = Canvas(self, background=BG, highlightthickness=0)
        scrollbar = ttk.Scrollbar(self, command=self.canvas.yview)
        scrollbar.pack(side="right", fill="y")
        self.canvas.configure(yscrollcommand=scrollbar.set)
        self.canvas.pack(fill="both", expand=True)
        self.body = Frame(self.canvas, background=BG, padx=22, pady=20)
        self.body.columnconfigure(0, weight=1)
        body_id = self.canvas.create_window(0, 0, window=self.body, anchor="nw")
        self.body.bind("<Configure>", lambda _: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda event: self.canvas.itemconfigure(body_id, width=event.width))
        self.canvas.bind("<MouseWheel>", lambda event: self.canvas.yview_scroll(-event.delta // 120, "units"))

        header = Frame(self.body, background=BG)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 16))
        self._label(header, "Welcome back", size=26, bold=True, background=BG).pack(anchor="w")
        self._label(header, "See what changed and what needs your check.", background=BG).pack(anchor="w")
        actions = Frame(header, background=BG)
        actions.pack(anchor="w", pady=(10, 0))
        RoundedButton(actions, "Preview first", preview, fill=WHITE, color=INK,
                      hover="#EEF2FA", outline=BORDER).pack(side="left", padx=(0, 8))
        RoundedButton(actions, "Add new files", add_files, fill=BLUE, color=WHITE,
                      hover="#1B45B0").pack(side="left")

        self.setup = self._card(self.body)
        self.setup.grid(row=1, column=0, sticky="ew", pady=(0, 14))
        self.setup_title = StringVar(value="Get started")
        self._label(self.setup.content, self.setup_title, bold=True).pack(anchor="w")
        self.callout = Frame(self.setup.content, background="#EEF2FA", padx=7, pady=4)
        self._label(self.callout, "Start here. Choose your Salesforce and HubSpot lists.", size=10,
                    background="#EEF2FA", wrap=400).pack(side="left")
        ttk.Button(self.callout, text="Skip", command=self.close_callout).pack(side="right")
        self.setup_buttons = {}
        for key, title in GET_STARTED:
            button = ttk.Button(self.setup.content, command=walkthrough_actions[key])
            button.pack(anchor="w", pady=(3, 0))
            self.setup_buttons[key] = (button, title)
        self.dismiss_setup = ttk.Button(self.setup.content, text="Dismiss",
                                        command=lambda: self.mark("walkthrough_dismissed"))

        self.tiles = Frame(self.body, background=BG)
        self.tiles.grid(row=2, column=0, sticky="ew")
        self.counts = []
        self.tile_cards = []
        for title in ("CRM rows read", "Linked across CRMs", "In one CRM", "Need your check"):
            card = self._card(self.tiles)
            value = StringVar(value="—")
            self._label(card.content, value, size=24, bold=True).pack(anchor="w")
            self._label(card.content, title, size=10).pack(anchor="w")
            self.counts.append(value)
            self.tile_cards.append(card)
        self.updated = StringVar(value="Start by adding Salesforce and HubSpot files.")
        self._label(self.body, self.updated, size=10, background=BG).grid(
            row=3, column=0, sticky="w", pady=(7, 14)
        )

        self.cards = Frame(self.body, background=BG)
        self.cards.grid(row=4, column=0, sticky="nsew")
        self.review = self._card(self.cards)
        self.waiting = self._card(self.cards)
        review_body = self.review.content
        waiting_body = self.waiting.content
        self.counter = StringVar()
        self.question = StringVar()
        self.reason = StringVar()
        self._label(review_body, self.counter, size=10).pack(anchor="w")
        self._label(review_body, self.question, size=17, bold=True).pack(anchor="w", pady=(3, 5))
        self.reason_label = self._label(review_body, self.reason, wrap=425)
        self.reason_label.pack(anchor="w", pady=(0, 6))
        self.comparison = TraitTable(review_body, ("Field", "Salesforce", "HubSpot", "Comparison"), height=5)
        self.comparison.tree.tag_configure("different", background="#FFF6E0")
        self.review_actions = Frame(review_body, background=WHITE)
        self.review_actions.pack(side="bottom", anchor="w", pady=(8, 0))
        self.decision_actions = Frame(review_body, background=WHITE)
        self.open_button = ttk.Button(self.review_actions, text="Open review", command=self.open_current)
        self.defer_button = ttk.Button(self.review_actions, text="Decide later", command=self.next_case)
        self.link_button = RoundedButton(self.decision_actions, "Yes, same person", lambda: self.choose(True),
                                         fill=BLUE, color=WHITE, hover="#1B45B0")
        self.separate_button = RoundedButton(self.decision_actions, "No, different people", lambda: self.choose(False),
                                             fill=WHITE, color=INK, hover="#EEF2FA", outline=BORDER)
        self.open_button.pack(side="left", padx=(0, 8))
        self.defer_button.pack(side="left")
        self._label(waiting_body, "Also waiting for you", size=14, bold=True).pack(anchor="w")
        self.waiting_list = Frame(waiting_body, background=WHITE)
        self.waiting_list.pack(fill="x", pady=(7, 0))
        self.body.bind("<Configure>", self._layout, add="+")
        self._columns = None
        self.refresh(None, [])
        self.refresh_onboarding()

    def close_callout(self):
        self.mark("first_callout_seen")

    def replay_callout(self):
        if not self.setup.winfo_manager():
            self.setup.grid()
        self.callout.pack(fill="x", before=next(iter(self.setup_buttons.values()))[0], pady=(4, 5))

    def refresh_onboarding(self):
        if self.onboarding.has("walkthrough_dismissed"):
            self.setup.grid_remove()
            return
        self.setup.grid()
        if self.onboarding.has("first_callout_seen"):
            self.callout.pack_forget()
        else:
            self.replay_callout()
        complete = all(self.onboarding.has(key) for key in self.setup_buttons)
        self.setup_title.set("You're all set" if complete else "Get started")
        for key, (button, title) in self.setup_buttons.items():
            button.configure(text=f"✓  {title}" if self.onboarding.has(key) else f"○  {title}")
        if complete:
            self.dismiss_setup.pack(anchor="w", pady=(6, 0))

    @staticmethod
    def _label(parent, text, *, size=12, bold=False, background=WHITE, wrap=0):
        value = {"textvariable": text} if isinstance(text, StringVar) else {"text": text}
        return Label(parent, **value, bg=background, fg=INK if bold else MUTED,
                     font=("Segoe UI", size, "bold" if bold else "normal"), wraplength=wrap,
                     anchor="w", justify="left")

    @staticmethod
    def _card(parent):
        return RoundedCard(parent, fill=WHITE, border=BORDER)

    def _layout(self, event):
        wide = event.width >= 790
        if self._columns == wide:
            return
        self._columns = wide
        for panel, cards, columns in ((self.tiles, self.tile_cards, 4 if wide else 2),
                                      (self.cards, (self.review, self.waiting), 2 if wide else 1)):
            for col in range(4):
                panel.columnconfigure(col, weight=0, uniform="")
            for col in range(columns):
                panel.columnconfigure(col, weight=2 if panel is self.cards and col == 0 else 1,
                                      uniform="cards")
            for index, card in enumerate(cards):
                card.grid(row=index // columns, column=index % columns, sticky="nsew", padx=(0, 8), pady=(0, 6))

    def refresh(self, metrics, cases):
        self.cases = cases
        self.index = 0
        if metrics:
            rows, paired, single, changed, date = metrics
            for var, value in zip(self.counts, (rows, paired, single, len(cases))):
                var.set(str(value))
            self.updated.set(f"Last update: {date}. {changed} CRM rows were new or changed.")
        else:
            for value in self.counts:
                value.set("—")
            self.updated.set("Start by adding Salesforce and HubSpot files.")
        self.tile_cards[-1].set_border("#FFC24B" if cases else BORDER)
        self.show_case()

    def show_case(self):
        for child in self.waiting_list.winfo_children():
            child.destroy()
        self.link_button.pack(side="left", padx=(0, 6))
        self.separate_button.pack(side="left")
        self.decision_actions.pack_forget()
        if not self.cases:
            self.counter.set("")
            self.question.set("You're ready for the next update")
            self.reason.set("Add files to start, or open People after a sync to inspect the results.")
            self.comparison.pack_forget()
            self.open_button.state(["disabled"])
            self.defer_button.state(["disabled"])
            self._label(self.waiting_list, "No reviews waiting.").pack(anchor="w")
            return
        row, name, reason, records = self.cases[self.index]
        self.counter.set(f"Check {self.index + 1} of {len(self.cases)}")
        self.question.set("Are these the same person?" if records else name)
        self.reason.set(f"{name} · {reason}" if records else reason)
        self.open_button.state(["!disabled"])
        self.defer_button.state(["!disabled"] if len(self.cases) > 1 else ["disabled"])
        self.comparison.pack_forget()
        if records:
            self.comparison.set_rows([
                (label, display_value(left), display_value(right), "Same" if same else "Different")
                for label, left, right, same in records
            ])
            for item in self.comparison.tree.get_children():
                if self.comparison.tree.item(item, "values")[-1] == "Different":
                    self.comparison.tree.item(item, tags=("different",))
            self.comparison.pack(fill="both", expand=True)
            self.decision_actions.pack(side="bottom", anchor="w", pady=(8, 0))
        for index, (_, other, _, _) in enumerate(self.cases):
            if index != self.index and len(self.waiting_list.winfo_children()) < 2:
                ttk.Button(self.waiting_list, text=other, command=lambda i=index: self.show_other(i)).pack(
                    fill="x", pady=(0, 5)
                )
        self._label(self.waiting_list, "Nothing is changed in Salesforce or HubSpot.", size=10, wrap=210).pack(anchor="w")

    def show_other(self, index):
        self.index = index
        self.show_case()

    def next_case(self):
        self.show_other((self.index + 1) % len(self.cases))

    def open_current(self):
        if self.cases:
            self.open_review(self.cases[self.index][0])

    def choose(self, same_person):
        if self.cases:
            self.decide(self.cases[self.index][0], same_person)
