"""Desktop interface for inspecting CSV mappings and persistent contact links."""

import json
import sqlite3
import tkinter as tk
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from .activity_gui import ActivityPage
from .contact_review_gui import FIELD_LABELS, open_contact_review
from .decision_log import read_entries
from .dialog_position import install_dialog_positions
from .evaluation import evaluate_report
from .evaluation_gui import open_evaluation_results
from .group_review_gui import open_group_review, open_pair_review
from .gui_copy import add_table_copy_actions, install_copy_controls, show_menu
from .gui_help import TAB_GUIDE, HoverHelp, open_guide
from .home_gui import BG, BLUE, NAV, WHITE, HomePage
from .json_export_gui import json_export_controls
from .links import IdentityReview, IdentitySplit, sync_links
from .mouse_navigation import install_mouse_history
from .mouse_scroll import install_mouse_scroll
from .normalize import company_tokens, fold, norm_email, norm_phone
from .onboarding import GET_STARTED, Onboarding
from .preview import preview_plan
from .preview_gui import PreviewPage
from .records import load_exports
from .review_queue_gui import QueueReview, ReviewQueuePage
from .rounded_widgets import RoundedButton, RoundedCard
from .trait_tables import TraitTable, comparison_rows, display_value, record_export, record_heading
from .window_theme import install_titlebar_theme


class SyncWindow:
    def __init__(self, root):
        self.root = root
        install_titlebar_theme(root, NAV, WHITE)
        install_copy_controls(root)
        install_mouse_scroll(root)
        self.hover_help = HoverHelp(root)
        self.worker = ThreadPoolExecutor(max_workers=1)
        self.details = {}
        self.review_rows = {}
        self.group_rows = {}
        self.log_review_targets = {}
        self.bases = {}
        self.basis_rows = {}
        self.review_context = None
        self.active_run_id = None
        self.pending_preview = None
        self.onboarding = Onboarding()
        install_dialog_positions(root, self.onboarding)
        self.page_history = []
        self.history_position = -1
        self.busy = False
        root.title("ContactSync")
        self.main_window_geometry = self.onboarding.dialog_position("ContactSync main window") or ""
        if "x" not in self.main_window_geometry:
            self.main_window_geometry = f"1280x820{self.main_window_geometry}"
        root.geometry(self.main_window_geometry)
        root.bind("<Configure>", self.remember_main_window_geometry, add="+")
        root.minsize(780, 500)
        root.protocol("WM_DELETE_WINDOW", self.close)

        shell = tk.Frame(root, background=BG)
        shell.pack(fill="both", expand=True)
        shell.columnconfigure(1, weight=1)
        shell.rowconfigure(1, weight=1)
        guidance = tk.Frame(shell, background=BG)
        guidance.grid(row=0, column=1, sticky="ew")
        self.walkthrough_bar = tk.Frame(guidance, background=BG, padx=12, pady=5)
        self.walkthrough_text = tk.StringVar()
        tk.Label(self.walkthrough_bar, textvariable=self.walkthrough_text, background=BG, foreground="#194A75",
                 anchor="w").pack(side="left", fill="x", expand=True)
        self.walkthrough_button = ttk.Button(self.walkthrough_bar, text="Continue",
                                             command=self.continue_walkthrough)
        self.walkthrough_button.pack(side="right")
        self.page_hint = tk.Frame(guidance, background="#EEF2FA", padx=12, pady=5)
        self.page_hint.pack(fill="x")
        self.hint_text = tk.StringVar()
        tk.Label(self.page_hint, textvariable=self.hint_text, background="#EEF2FA", foreground="#194A75",
                 anchor="w", justify="left", wraplength=645).pack(side="left", fill="x", expand=True)
        ttk.Button(self.page_hint, text="Got it", command=self.dismiss_page_hint).pack(side="right")
        sidebar = tk.Frame(shell, background=NAV, width=220, padx=14, pady=18)
        sidebar.grid(row=0, column=0, rowspan=2, sticky="ns")
        sidebar.pack_propagate(False)
        history = tk.Frame(sidebar, background=NAV)
        history.pack(anchor="w", pady=(0, 10))
        history_colors = {"fill": "#223457", "color": WHITE, "hover": "#29416D", "radius": 18}
        self.back_button = RoundedButton(history, "← Back", lambda: self.move_history(-1), **history_colors)
        self.forward_button = RoundedButton(history, "Forward →", lambda: self.move_history(1), **history_colors)
        self.back_button.pack(side="left", padx=(0, 6))
        self.forward_button.pack(side="left")
        self.hover_help.explain(self.back_button, "Return to the previous page.")
        self.hover_help.explain(self.forward_button, "Return to the next page in your history.")
        root.bind("<Alt-Left>", lambda _: self.move_history(-1))
        root.bind("<Alt-Right>", lambda _: self.move_history(1))
        install_mouse_history(root, self.move_history)
        tk.Label(sidebar, text="ContactSync", bg=NAV, fg=WHITE,
                 font=("Segoe UI", 16, "bold")).pack(anchor="w", pady=(0, 16))
        self.nav = {}
        self.sections = {}
        for page, label in (
            ("Home", "Home"),
            ("Add files", "Add files"),
            ("People", "Updated list"),
            ("Needs your check", "Needs your check"),
            ("What changed", "Recent update"),
        ):
            button = RoundedButton(sidebar, label, lambda name=page: self.show_page(name),
                                   fill=NAV, color=WHITE, hover="#29416D", anchor="w")
            button.pack(fill="x", pady=2)
            self.nav[page] = button
        sidebar_help = RoundedCard(sidebar, fill="#1E2E50", border="#34496C")
        sidebar_help.pack(fill="x", side="bottom")
        tk.Label(sidebar_help.content, text="New here? Follow the steps on Home. Changes stay in this app.",
                 bg="#1E2E50", fg="#E5EDFA", wraplength=160, justify="left",
                 anchor="w").pack(fill="x")
        ttk.Button(sidebar_help.content, text="How to use",
                   command=lambda: open_guide(root, self.show_page, self.onboarding)).pack(fill="x", pady=(8, 0))
        self.home = HomePage(shell, self.start_preview, lambda: self.show_page("Add files"),
                             self.open_review_case, self.decide_home_case, self.onboarding,
                             self.walkthrough_actions(), self.mark_onboarding)
        self.home.grid(row=1, column=1, sticky="nsew")
        root.bind("<Escape>", self.dismiss_start_tip, add="+")
        self.activity = ActivityPage(shell, self.open_activity_review)
        self.activity.grid(row=1, column=1, sticky="nsew")
        self.review_queue = ReviewQueuePage(shell, self.open_review_case, lambda: self.show_page("Add files"),
                                            self.hover_help.explain)
        self.review_queue.grid(row=1, column=1, sticky="nsew")
        self.preview_page = PreviewPage(shell, self.apply_preview, self.cancel_preview)
        self.preview_page.grid(row=1, column=1, sticky="nsew")
        frame = ttk.Frame(shell, padding=16)
        self.workspace = frame
        frame.grid(row=1, column=1, sticky="nsew")
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(4, weight=1)
        ttk.Label(frame, text="CRM Contact Sync", font=("Segoe UI", 19, "bold")).grid(
            row=0, column=0, sticky="w", pady=(0, 12)
        )

        inputs = ttk.Frame(frame)
        inputs.grid(row=1, column=0, sticky="ew")
        inputs.columnconfigure(1, weight=1)
        self.export_inputs = ttk.Frame(inputs)
        self.export_inputs.grid(row=0, column=0, columnspan=4, sticky="ew")
        self.export_inputs.columnconfigure(1, weight=1)
        self.export_files = []
        self.file_buttons = []
        self.export_rows = []
        ttk.Style(root).configure("AddExport.TButton", font=("Segoe UI", 15, "bold"), padding=(4, 0))
        self.add_export_button = ttk.Button(self.export_inputs, text="+", width=2,
                                            style="AddExport.TButton",
                                            command=self.add_export_row)
        self.hover_help.explain(self.add_export_button, "Add another CRM CSV.")
        self.database = tk.StringVar(value=str(Path("contact_links.sqlite3").resolve()))
        self.add_export_row()
        self.add_export_row()
        ttk.Label(inputs, text="Link database").grid(row=2, column=0, sticky="w", padx=(0, 10))
        database_entry = ttk.Entry(inputs, textvariable=self.database, state="readonly")
        database_entry.grid(row=2, column=1, sticky="ew", pady=4)
        self.hover_help.explain(database_entry, "Reuse this database to keep saved links and reviews. "
                                "Choose a new filename for a fresh test.")
        database_actions = ttk.Frame(inputs)
        database_actions.grid(row=3, column=1, columnspan=3, sticky="w")
        ttk.Button(database_actions, text="Create new database", command=self.create_database).pack(
            side="left", padx=(0, 8)
        )
        ttk.Button(database_actions, text="Use existing database", command=self.choose_database).pack(side="left")
        ttk.Label(inputs, text="Start fresh for a new test, or use an existing database to keep saved links and reviews.",
                  wraplength=600).grid(row=4, column=1, columnspan=3, sticky="w", pady=(4, 0))

        actions = ttk.Frame(frame)
        actions.grid(row=2, column=0, sticky="ew", pady=12)
        self.load_button = ttk.Button(actions, text="Load exports", command=lambda: self.start(False))
        self.sync_button = ttk.Button(actions, text="Run sync", command=lambda: self.start(True))
        self.preview_button = ttk.Button(actions, text="Preview", command=self.start_preview)
        self.evaluation_button = ttk.Button(actions, text="Run evaluation", command=self.start_evaluation)
        self.load_button.pack(side="left", padx=(0, 8))
        self.sync_button.pack(side="left", padx=(0, 8))
        self.preview_button.pack(side="left", padx=(0, 8))
        self.evaluation_button.pack(side="left", padx=(0, 12))
        help_button = ttk.Button(actions, text="How to use",
                                 command=lambda: open_guide(root, self.show_page, self.onboarding))
        help_button.pack(side="right")
        for button, explanation in (
            (self.load_button, "Inspect the selected CRM files."),
            (self.sync_button, "Save links and field decisions to the selected database."),
            (self.preview_button, "Preview links, changes, and reviews."),
            (self.evaluation_button, "Run the synthetic tests in temporary databases."),
            (help_button, "See where to start and how to use each tab."),
        ):
            self.hover_help.explain(button, explanation)
        self.status = tk.StringVar(value="Choose two CRM CSVs. Use + to add more.")
        ttk.Label(actions, textvariable=self.status, wraplength=490).pack(side="left", fill="x", expand=True)
        self.tab_guide = tk.StringVar()
        ttk.Label(frame, textvariable=self.tab_guide, foreground="#405164", wraplength=740).grid(
            row=3, column=0, sticky="w", pady=(0, 5)
        )

        self.results_panes = ttk.Panedwindow(frame, orient=tk.VERTICAL)
        self.results_panes.grid(row=4, column=0, sticky="nsew")
        self.results_panes.bind("<B1-Motion>", self.schedule_contact_height_check, add="+")
        self.results_panes.bind("<ButtonRelease-1>", self.schedule_contact_height_check, add="+")
        self.results_panes.bind("<Configure>", self.schedule_contact_height_check, add="+")
        self.tabs = ttk.Notebook(self.results_panes)
        self.results_panes.add(self.tabs, weight=3)
        self.records = self.table("Mapped records", ("Source record", "Name", "Email", "Title", "Company"))
        self.links = self.table("Contacts by person", ("Person", "Salesforce IDs", "HubSpot IDs"))
        self.reviews = self.table("To be reviewed", ("What to check", "Type", "Details"))
        self.reviews.configure(show="tree headings")
        self.reviews.heading("#0", text="Person")
        self.reviews.column("#0", width=230, minwidth=180)
        self.reviews.column("Details", width=270)
        self.reviews.tag_configure("section", background="#F0F4F9", font=("Segoe UI", 10, "bold"))
        self.add_status_legend(self.reviews, (
            ("pair_review", "Pair review", "#FFF1C2", "#674600"),
            ("group_review", "Group review", "#EEE7FC", "#4E3477"),
            ("field_review", "Field review", "#E3F0FF", "#194A75"),
        ))
        self.log = self.table("Decision log", ("Name", "Decision", "Status", "Details"))
        self.log.bind("<Double-1>", self.open_log_review)
        self.log.bind("<Return>", self.open_log_review)
        self.style_decision_log()
        self.summary = self.table("Run summary", ("Metric", "Count"))
        self.sections = {
            "People": self.links, "Needs your check": self.reviews,
            "Decision log": self.log, "Add files": self.records, "Last update summary": self.summary,
        }
        for table in (self.links, self.log, self.reviews):
            table.bind("<Button-3>", lambda event, target=table: self.basis_menu(event, target))
        self.reviews.bind("<Double-1>", self.open_pending_review)
        self.reviews.bind("<Return>", self.open_pending_review)
        details_panel = ttk.Frame(self.results_panes, padding=(0, 4, 0, 0))
        self.results_panes.add(details_panel, weight=2)
        details_panel.rowconfigure(0, weight=1)
        details_panel.columnconfigure(0, weight=1)
        self.detail = ScrolledText(details_panel, height=10, wrap="word", state="disabled",
                                   font=("Consolas", 10))
        self.detail.grid(row=0, column=0, sticky="nsew")
        self.record_detail = TraitTable(details_panel, ("Field", "Value"))
        self.record_detail.grid(row=0, column=0, sticky="nsew")
        self.record_detail.grid_remove()
        self.comparison = ttk.Frame(details_panel)
        self.comparison.grid(row=0, column=0, sticky="nsew")
        self.comparison.rowconfigure(2, weight=1)
        self.comparison.columnconfigure(0, weight=1)
        self.contact_id = ttk.Label(self.comparison)
        self.contact_id.grid(row=0, column=0, sticky="w")
        self.pane_controls = ttk.Frame(self.comparison)
        self.pane_controls.grid(row=1, column=0, sticky="w", pady=(2, 5))
        self.contact_panes = ttk.Panedwindow(self.comparison, orient=tk.HORIZONTAL)
        self.contact_panes.grid(row=2, column=0, sticky="nsew")
        self.contact_panels = {}
        self.reset_contact_sizes = True
        self.source_details = {}
        self.source_details["sf"] = self.add_contact_pane("Salesforce")
        self.source_details["hs"] = self.add_contact_pane("HubSpot")
        self.resolution = self.add_contact_pane("Proposed values", ("Field", "Value", "Status", "Source", "Reason"))
        self.comparison.grid_remove()
        self.tabs.bind("<<NotebookTabChanged>>", self.workspace_tab_changed)
        self.tab_guide.set(TAB_GUIDE["Mapped records"])
        self.root.after_idle(self.reset_layout)
        self.show_page("Home")

    def remember_page(self, page):
        if self.history_position < 0 or self.page_history[self.history_position] != page:
            self.page_history[self.history_position + 1:] = [page]
            self.history_position += 1

    def update_history_buttons(self):
        back = not self.busy and (self.pending_preview is not None or self.history_position > 0)
        forward = (not self.busy and self.pending_preview is None
                   and self.history_position + 1 < len(self.page_history))
        self.back_button.set_enabled(back)
        self.forward_button.set_enabled(forward)

    def move_history(self, offset):
        if self.busy:
            return "break"
        if self.pending_preview is not None:
            if offset < 0:
                self.cancel_preview()
            return "break"
        position = self.history_position + offset
        if 0 <= position < len(self.page_history):
            self.history_position = position
            self.show_page(self.page_history[position], remember=False)
        return "break"

    def update_sidebar(self, page):
        selected = "What changed" if page in {"Decision log", "Last update summary"} else page
        for label, button in self.nav.items():
            button.set_fill(BLUE if label == selected else NAV)

    def workspace_tab_changed(self, event):
        if self.workspace.winfo_manager():
            tab = self.tabs.select()
            page = next((name for name, table in self.sections.items() if str(table.master) == tab), None)
            if page and page != "Needs your check":
                self.current_page = page
                self.remember_page(page)
                self.update_sidebar(page)
                self.update_history_buttons()
                self.show_page_hint(page)
                if page == "People" and self.bases:
                    self.mark_onboarding("people_seen")
        self.show_detail()

    def show_page(self, page, *, remember=True):
        if self.pending_preview is not None and self.busy:
            return
        self.pending_preview = None
        if page != "Home" and getattr(self, "current_page", None) == "Home":
            self.dismiss_start_tip()
        self.current_page = page
        if remember:
            self.remember_page(page)
        self.preview_page.grid_remove()
        self.review_queue.grid_remove()
        self.update_sidebar(page)
        self.activity.grid_remove()
        if page == "Home":
            self.workspace.grid_remove()
            self.home.grid()
        elif page == "What changed":
            self.home.grid_remove()
            self.workspace.grid_remove()
            try:
                database = self.database.get().strip()
                self.activity.load(read_entries(database) if database else [])
            except (OSError, ValueError, sqlite3.Error) as exc:
                self.activity.load([])
                self.activity.notice.set(f"Could not read the decision history. {exc}")
            self.activity.grid()
            if self.activity.entries:
                self.mark_onboarding("history_seen")
        elif page == "Needs your check":
            self.home.grid_remove()
            self.workspace.grid_remove()
            self.review_queue.grid()
        else:
            self.home.grid_remove()
            self.workspace.grid()
            self.tabs.select(self.sections[page].master)
            if page == "People" and self.bases:
                self.mark_onboarding("people_seen")
        self.update_history_buttons()
        self.show_page_hint(page)

    def mark_onboarding(self, flag):
        self.onboarding.mark(flag)
        self.home.refresh_onboarding()
        self.update_walkthrough()

    def walkthrough_actions(self):
        return {
            "files_added": lambda: self.show_page("Add files"),
            "previewed": self.start_preview,
            "first_answer": self.start_first_check,
            "people_seen": lambda: self.show_page("People"),
            "history_seen": lambda: self.show_page("What changed"),
        }

    def start_first_check(self):
        if self.pending_preview is not None:
            self.apply_preview()
        elif self.review_context is None:
            self.start_preview()
        else:
            self.show_page("Needs your check")

    def continue_walkthrough(self):
        pending = self.onboarding.next_step()
        if pending and not self.busy:
            self.walkthrough_actions()[pending[0]]()

    def update_walkthrough(self):
        pending = self.onboarding.next_step()
        if not pending or (getattr(self, "current_page", None) == "Home" and self.pending_preview is None):
            self.walkthrough_bar.pack_forget()
            return
        total = len(GET_STARTED)
        done = sum(self.onboarding.has(flag) for flag, _ in GET_STARTED)
        self.walkthrough_text.set(f"Get started · {done} of {total} complete · Next: {pending[1]}")
        label = "Apply these changes" if pending[0] == "first_answer" and self.pending_preview is not None else "Continue"
        self.walkthrough_button.configure(text=label)
        self.walkthrough_button.state(["disabled"] if self.busy else ["!disabled"])
        if not self.walkthrough_bar.winfo_manager():
            options = {"before": self.page_hint} if self.page_hint.winfo_manager() else {}
            self.walkthrough_bar.pack(fill="x", **options)

    def dismiss_start_tip(self, event=None):
        if self.home.callout.winfo_ismapped():
            self.mark_onboarding("first_callout_seen")

    def show_page_hint(self, page):
        hints = {
            "Home": "Use Get started to guide your first update.",
            "Add files": "Choose one CSV for each CRM, then preview what will change.",
            "Preview": "Look through the proposed changes. Apply saves them to your local database.",
            "People": "Select a person, then choose which CRM details to compare.",
            "Needs your check": "Open a card to check who belongs together or choose a detail to keep.",
            "What changed": "Select a decision to see what happened and why.",
            "Decision log": "Select a decision to see its reason and supporting records.",
            "Last update summary": "See what changed or went missing during the latest update.",
        }
        self.hint_page = page
        if self.onboarding.has(f"hint:{page}"):
            self.page_hint.pack_forget()
        else:
            self.hint_text.set(hints[page])
            self.page_hint.pack(fill="x")
        self.update_walkthrough()

    def dismiss_page_hint(self):
        self.mark_onboarding(f"hint:{self.hint_page}")
        self.page_hint.pack_forget()

    def open_activity_review(self, entry, *, open_dialog=False):
        if self.busy or entry["run_id"] != self.active_run_id:
            if self.active_run_id is None:
                self.activity.notice.set("Run sync to load the current review queue.")
            else:
                self.activity.notice.set("This is past history. Open a review from the latest run.")
            return
        target = None
        if entry["kind"] == "field":
            target = next((row for (table, row), basis in self.basis_rows.items()
                           if table is self.reviews and basis == (entry["contact_id"], entry["field"])), None)
        else:
            source_ids = set(entry["source_ids"])
            target = next((row for row, payload in self.group_rows.items()
                           if source_ids <= {record.uid for record in payload[0]}), None)
            if target is None:
                target = next((row for row, decision in self.review_rows.items() if source_ids == {
                    uid for uid in (decision.sf_id, decision.hs_id) if uid
                }), None)
        if target is None:
            self.activity.notice.set("This review is no longer waiting.")
            return
        if open_dialog:
            self.open_review_case(target)
            return
        self.show_page("Needs your check")
        self.review_queue.focus_review(target)

    def add_contact_pane(self, title, columns=("Field", "Value")):
        panel = ttk.Frame(self.contact_panes, padding=(4, 0))
        visible = tk.BooleanVar(value=False)
        self.contact_panels[title] = (panel, visible)
        ttk.Checkbutton(self.pane_controls, text=title, variable=visible,
                        command=lambda: self.toggle_contact_pane(title)).pack(side="left", padx=(0, 12))
        ttk.Label(panel, text=title).pack(anchor="w")
        pane = TraitTable(panel, columns)
        pane.pack(fill="both", expand=True)
        return pane

    def toggle_contact_pane(self, title):
        panel, visible = self.contact_panels[title]
        if visible.get():
            position = 0
            for label, (_, enabled) in self.contact_panels.items():
                if label == title:
                    break
                position += enabled.get()
            if position == len(self.contact_panes.panes()):
                self.contact_panes.add(panel, weight=1)
            else:
                self.contact_panes.insert(position, panel, weight=1)
        else:
            self.contact_panes.forget(panel)
        self.reset_contact_sizes = True
        self.root.after_idle(self.reset_contact_layout)
        self.schedule_contact_height_check()

    def reset_layout(self):
        self.results_panes.sashpos(0, self.results_panes.winfo_height() * 3 // 5)
        self.reset_contact_sizes = True
        self.reset_contact_layout()

    def reset_contact_layout(self, event=None):
        if not self.reset_contact_sizes or not self.contact_panes.winfo_ismapped():
            return
        self.reset_contact_sizes = False
        # Tk must finish mapping newly added panes before moving their dividers.
        self.contact_panes.update_idletasks()
        width = self.contact_panes.winfo_width()
        count = len(self.contact_panes.panes())
        for index in range(count - 1):
            self.contact_panes.sashpos(index, width * (index + 1) // count)
        for index in reversed(range(count - 1)):
            self.contact_panes.sashpos(index, width * (index + 1) // count)

    def schedule_contact_height_check(self, event=None):
        self.root.after_idle(self.keep_contact_details_visible)

    def keep_contact_details_visible(self):
        if not self.comparison.winfo_ismapped() or not self.contact_panes.panes():
            return
        height = self.results_panes.winfo_height()
        max_sash = max(height - 150, height // 2)
        if self.results_panes.sashpos(0) > max_sash:
            self.results_panes.sashpos(0, max_sash)

    def table(self, title, columns):
        panel = ttk.Frame(self.tabs, padding=4)
        self.tabs.add(panel, text=title)
        table = ttk.Treeview(panel, columns=columns, show="headings", selectmode="browse")
        for column in columns:
            table.heading(column, text=column)
            table.column(column, width=160, minwidth=85)
        scrollbar = ttk.Scrollbar(panel, command=table.yview)
        scrollbar.pack(side="right", fill="y")
        table.configure(yscrollcommand=scrollbar.set)
        table.pack(fill="both", expand=True)
        table.bind("<<TreeviewSelect>>", lambda event: self.show_detail())
        self.details[table] = {}
        return table

    def style_decision_log(self):
        style = ttk.Style(self.root)
        style.configure("DecisionLog.Treeview", rowheight=25)
        self.log.configure(style="DecisionLog.Treeview")
        for column, width in (("Name", 175), ("Decision", 120), ("Status", 125), ("Details", 440)):
            self.log.column(column, width=width, stretch=column == "Details")

        self.add_status_legend(self.log, (
            ("resolved", "Complete", "#E4F5E9", "#175C35"),
            ("needs_review", "Needs review", "#FFF1C2", "#674600"),
        ))

    @staticmethod
    def add_status_legend(table, entries):
        legend = ttk.Frame(table.master)
        legend.pack(side="top", anchor="w", before=table, pady=(0, 6))
        for tag, label, background, foreground in entries:
            table.tag_configure(tag, background=background, foreground=foreground)
            tk.Label(legend, text=label, background=background, foreground=foreground,
                     padx=8, pady=2).pack(side="left", padx=(0, 6))

    def add_export_row(self):
        row = len(self.export_files)
        variable = tk.StringVar()
        label = ttk.Label(self.export_inputs, text=f"CRM file {row + 1}")
        label.grid(row=row, column=0, sticky="w", padx=(0, 10))
        entry = ttk.Entry(self.export_inputs, textvariable=variable, state="readonly")
        entry.grid(row=row, column=1, sticky="ew", pady=4)
        button = ttk.Button(self.export_inputs, text="Choose file",
                            command=lambda: self.choose_export(self.export_files.index(variable)))
        button.grid(row=row, column=2, sticky="ew", padx=(8, 0))
        remove = ttk.Button(self.export_inputs, text="−", width=2, style="AddExport.TButton",
                            command=lambda: self.remove_export(variable))
        remove.grid(row=row, column=3, padx=(6, 0))
        self.hover_help.explain(remove, "Remove this file from the list.")
        self.export_files.append(variable)
        self.file_buttons.append(button)
        self.export_rows.append((label, entry, button, remove))
        self.add_export_button.grid(row=row, column=4, padx=(6, 0))

    def remove_export(self, variable):
        row = self.export_files.index(variable)
        if len(self.export_files) == 2:
            variable.set("")
        else:
            self.export_files.pop(row)
            self.file_buttons.pop(row)
            for widget in self.export_rows.pop(row):
                widget.destroy()
            for index, widgets in enumerate(self.export_rows[row:], start=row):
                widgets[0].configure(text=f"CRM file {index + 1}")
                for widget in widgets:
                    widget.grid_configure(row=index)
            self.add_export_button.grid_configure(row=len(self.export_rows) - 1)
        self.status.set("Choose at least two CRM files before opening Preview.")

    def choose_export(self, row):
        current = self.export_files[row].get()
        initial_dir = Path(current).parent if current else Path("data").resolve()
        value = filedialog.askopenfilename(
            parent=self.root, title=f"Choose CRM file {row + 1}", initialdir=initial_dir,
            filetypes=[("CSV files", "*.csv")],
        )
        if value:
            self.export_files[row].set(value)
            self.status.set("Open Preview when your files are ready.")

    def selected_exports(self):
        missing = [row for row, path in enumerate(self.export_files[:2]) if not path.get().strip()]
        if missing:
            self.show_page("Add files")
            prompt = " and ".join(f"CRM file {row + 1}" for row in missing)
            self.status.set(f"Choose {prompt} before continuing.")
            self.file_buttons[missing[0]].focus_set()
            return None
        paths = tuple(Path(path.get()).resolve() for path in self.export_files if path.get().strip())
        if len(paths) != len(set(paths)):
            self.show_page("Add files")
            self.status.set("Choose a different CSV in each row.")
            return None
        return paths

    def create_database(self):
        value = filedialog.asksaveasfilename(
            parent=self.root, title="Choose a name for your new database",
            defaultextension=".sqlite3", confirmoverwrite=False
        )
        if value:
            if Path(value).exists():
                self.status.set("That database already exists. Choose a new name or click Use existing database.")
                return
            self.database.set(value)
            self.status.set("Your new database will be created when you save a sync.")

    def choose_database(self):
        value = filedialog.askopenfilename(
            parent=self.root, title="Choose an existing link database",
            filetypes=[("SQLite databases", "*.sqlite3 *.sqlite *.db"), ("All files", "*.*")]
        )
        if value:
            self.database.set(value)
            self.status.set("Using the selected database and its saved links and reviews.")

    def start(self, persist):
        exports = self.selected_exports()
        database = self.database.get().strip()
        if exports is None:
            return
        if persist and not database:
            self.status.set("Choose a link database before running sync.")
            return
        self.status.set("Running contact sync…" if persist else "Loading exports…")
        future = self.worker.submit(self.run, exports, database if persist else None)
        self.wait_for_run(future, database if persist else None)

    def wait_for_run(self, future, database, review=None, field_review=None, split=None, grouping=None):
        self.set_busy(True)
        self.root.after(50, self.finish, future, database, review, field_review, split, grouping)

    def set_busy(self, busy):
        self.busy = busy
        self.update_history_buttons()
        self.update_walkthrough()
        for button in (self.load_button, self.sync_button, self.preview_button, self.evaluation_button):
            button.state(["disabled" if busy else "!disabled"])

    def start_evaluation(self):
        self.start_report("Evaluation", evaluate_report, open_evaluation_results)

    def start_preview(self):
        exports = self.selected_exports()
        database = self.database.get().strip()
        if exports is None:
            return
        if not database:
            self.show_page("Add files")
            self.status.set("Choose a link database before opening Preview.")
            return
        database = Path(database).resolve()
        origin = self.current_page

        def prepare():
            salesforce, hubspot = load_exports(exports)
            summary, rows, revision = preview_plan(database, salesforce, hubspot)
            return summary, rows, revision, salesforce, hubspot

        def display(root, report):
            summary, rows, revision, salesforce, hubspot = report
            self.pending_preview = (database, salesforce, hubspot, revision, origin)
            self.home.grid_remove()
            self.workspace.grid_remove()
            self.activity.grid_remove()
            self.review_queue.grid_remove()
            self.preview_page.load(summary, rows)
            self.preview_page.grid()
            self.mark_onboarding("files_added")
            self.mark_onboarding("previewed")
            self.mark_onboarding("first_callout_seen")
            self.show_page_hint("Preview")
            self.update_history_buttons()

        self.start_report("Preview", prepare, display)

    def cancel_preview(self):
        if self.pending_preview is not None and not self.busy:
            self.show_page(self.pending_preview[-1])

    def apply_preview(self):
        if self.pending_preview is None or self.busy:
            return
        database, salesforce, hubspot, revision, _ = self.pending_preview
        self.preview_page.notice.set("Applying the previewed changes…")
        future = self.worker.submit(lambda: (
            salesforce, hubspot, sync_links(database, salesforce, hubspot, expected_preview=revision)
        ))
        self.wait_for_run(future, database)

    def start_report(self, title, run, display):
        if self.busy:
            return
        previous_status = self.status.get()
        self.set_busy(True)
        self.status.set(f"{title} in progress…")
        future = self.worker.submit(run)
        self.root.after(50, self.finish_report, future, previous_status, title, display)

    def finish_report(self, future, previous_status, title, display):
        if not future.done():
            self.root.after(50, self.finish_report, future, previous_status, title, display)
            return
        self.set_busy(False)
        self.status.set(previous_status)
        self.show_detail()
        try:
            report = future.result()
        except (OSError, ValueError, sqlite3.Error, AssertionError) as exc:
            messagebox.showerror(f"{title} failed", str(exc), parent=self.root)
            return
        display(self.root, report)

    def resolve_review(self, decision, same_person):
        if self.busy or self.review_context is None:
            return
        if decision.rule == "saved_evidence_shared" and not same_person:
            contact_id = next(contact_id for contact_id, basis in self.bases.items()
                              if decision.sf_id in basis["all_available_records"])
            self.show_split(contact_id)
            return
        database, salesforce, hubspot = self.review_context
        review = IdentityReview(decision.sf_id, decision.hs_id, same_person)
        self.status.set("Saving review decision…")
        future = self.worker.submit(
            lambda: (salesforce, hubspot, sync_links(database, salesforce, hubspot, review))
        )
        self.wait_for_run(future, database, review)

    @staticmethod
    def run(exports, database):
        salesforce, hubspot = load_exports(exports)
        result = sync_links(database, salesforce, hubspot) if database is not None else None
        return salesforce, hubspot, result

    def finish(self, future, database, review, field_review, split, grouping):
        if not future.done():
            self.root.after(50, self.finish, future, database, review, field_review, split, grouping)
            return
        self.set_busy(False)
        try:
            salesforce, hubspot, result = future.result()
        except (OSError, ValueError, sqlite3.Error) as exc:
            self.status.set(str(exc))
            if self.pending_preview is not None:
                self.preview_page.notice.set(str(exc))
            self.show_detail()
            return

        self.review_context = (database, salesforce, hubspot) if result is not None else None
        self.mark_onboarding("files_added")
        if review or grouping or split or (field_review and field_review.source_id):
            self.mark_onboarding("first_answer")
        self.active_run_id = result.run_id if result is not None else None
        self.root.after_idle(self.reset_layout)
        self.review_rows.clear()
        self.group_rows.clear()
        self.log_review_targets.clear()
        self.bases.clear()
        self.basis_rows.clear()
        for table, details in self.details.items():
            table.delete(*table.get_children())
            details.clear()
        self.show_detail()
        for record in salesforce + hubspot:
            row = self.records.insert("", "end", values=(
                record.uid, f"{record.first} {record.last}".strip(), record.email,
                record.title, record.company,
            ))
            self.details[self.records][row] = record

        if result is None:
            self.home.refresh(None, [])
            self.review_queue.load([], loaded=False)
            self.nav["Needs your check"].set_badge(0)
            self.tabs.select(0)
            self.status.set(f"Loaded {len(salesforce)} Salesforce and {len(hubspot)} HubSpot records. "
                            "Next: Preview or Run sync.")
            return
        groups = defaultdict(lambda: defaultdict(list))
        merging_section = self.reviews.insert("", "end", text="Person merging review",
                                              open=True, tags=("section",))
        field_section = self.reviews.insert("", "end", text="Person field review",
                                            open=True, tags=("section",))
        logged_fields = defaultdict(dict)
        log_sources = {}
        pending_by_source = defaultdict(list)
        identity_rows = set()
        identity_pending = result.source_ids_in_review
        for entry in result.log_entries:
            if entry["kind"] == "field":
                logged_fields[entry["contact_id"]][entry["field"]] = {
                    key: entry[key] for key in ("status", "source_values", "usable_source_values",
                                                "chosen_value", "chosen_source", "aliases", "reason",
                                                "suggested_value", "suggested_source")
                }
        for record in salesforce + hubspot:
            contact_id = result.links.get(record.uid)
            if contact_id is not None:
                groups[contact_id][record.source].append(record)
        for contact_id, sources in groups.items():
            sf, hs = sources.get("sf", ()), sources.get("hs", ())
            person = (sf or hs)[0]
            name = f"{person.first} {person.last}".strip() or person.uid
            row = self.links.insert("", "end", values=(
                name, ", ".join(record.source_id for record in sf),
                ", ".join(record.source_id for record in hs),
            ))
            self.details[self.links][row] = (contact_id, sources, result.fields_by_contact[contact_id])
            self.basis_rows[self.links, row] = (contact_id, None)
            available = {
                record.uid: {"modified_at": record.modified.isoformat(), "values": dict(record.raw)}
                for record in (*sf, *hs)
            }
            self.bases[contact_id] = {
                "person": name, "contact_id": contact_id, "run_id": result.run_id,
                "all_available_records": available, "fields": logged_fields[contact_id],
            }
            decisions = result.fields_by_contact[contact_id]
            pending = [d for d in decisions if d.needs_review]
            identity_review = any(record.uid in identity_pending for record in (*sf, *hs))
            issues = [FIELD_LABELS[d.field] for d in pending]
            if identity_review:
                issues.insert(0, "Identity")
            log_row = self.log.insert("", "end", tags=("needs_review" if issues else "resolved",), values=(
                name, "Contact fields", "Needs review" if issues else "Complete",
                ", ".join(issues) if issues else "No pending issues"
            ))
            self.basis_rows[self.log, log_row] = (contact_id, None)
            log_sources[log_row] = [record.uid for record in (*sf, *hs)]
            details = []
            if identity_review:
                details.append("Identity — see Needs your check.")
            details.extend(f"{FIELD_LABELS[d.field]} — {d.reason}" for d in pending)
            if not details:
                details.append("No pending issues.")
            self.details[self.log][log_row] = "\n".join([
                *details, "", "Double-click to open a pending review." if issues
                else "Right-click to compare source values.", f"Run ID: {result.run_id}",
            ])
            for decision in decisions:
                if decision.needs_review:
                    field_row = self.reviews.insert(field_section, "end", text=name, tags=("field_review",), values=(
                        FIELD_LABELS[decision.field], "Field review", decision.reason
                    ))
                    self.basis_rows[self.reviews, field_row] = (contact_id, decision.field)
                    for uid in log_sources[log_row]:
                        pending_by_source[uid].append(field_row)
                    self.details[self.reviews][field_row] = (
                        f"{decision.reason}\n\nDouble-click to review the available source values."
                    )
        input_records = {record.uid: record for record in salesforce + hubspot}
        input_names = {uid: f"{record.first} {record.last}".strip()
                       for uid, record in input_records.items()}
        grouped = {uid for group in result.review_groups for uid in group}
        for members in result.review_groups:
            records = [input_records[uid] for uid in members]
            decisions = [d for d in result.reviews if d.sf_id in members or d.hs_id in members]
            names = dict.fromkeys(f"{record.first} {record.last}".strip() or record.uid for record in records)
            row = self.reviews.insert(merging_section, "end", text=" / ".join(names),
                                      tags=("group_review",), values=(
                f"{len(members)} CRM records", "Group review", "Double-click to group records"
            ))
            self.group_rows[row] = (records, result.links, decisions)
            identity_rows.add(row)
            for uid in members:
                pending_by_source[uid].append(row)
            self.details[self.reviews][row] = "\n".join([*members, "", "Double-click to review the whole group."])
        for decision in result.reviews:
            if decision.sf_id in grouped or decision.hs_id in grouped:
                continue
            source_ids = [uid for uid in (decision.sf_id, decision.hs_id) if uid]
            name = next((input_names[uid] for uid in source_ids if input_names.get(uid)), "Unknown name")
            row = self.reviews.insert(merging_section, "end", text=name, tags=("pair_review",), values=(
                " / ".join(source_ids), "Pair review" if len(source_ids) == 2 else "Record review", decision.reason
            ))
            self.details[self.reviews][row] = "\n".join([
                decision.reason, "", *decision.evidence,
                *(["", "Double-click to compare both CRM records."] if decision.sf_id and decision.hs_id else []),
            ])
            self.review_rows[row] = decision
            identity_rows.add(row)
            for uid in (decision.sf_id, decision.hs_id):
                if uid:
                    pending_by_source[uid].append(row)
        for entry in result.log_entries:
            if entry["kind"] == "field":
                continue
            source_ids = sorted(entry["source_ids"], key=lambda uid: not uid.startswith("sf:"))
            name = next((input_names[uid] for uid in source_ids if input_names.get(uid)), "Unknown name")
            status = entry["status"]
            row = self.log.insert("", "end", tags=("needs_review" if status == "needs review" else "resolved",), values=(
                name,
                "Identity", status.capitalize(), entry["reason"],
            ))
            self.details[self.log][row] = (
                f"Run ID: {result.run_id}\n\n" + json.dumps(entry, indent=2, ensure_ascii=False)
            )
            log_sources[row] = source_ids
        for log_row, source_ids in log_sources.items():
            overlap = defaultdict(int)
            for uid in source_ids:
                for review_row in pending_by_source[uid]:
                    overlap[review_row] += 1
            if overlap:
                self.log_review_targets[log_row] = max(
                    overlap, key=lambda row: (row in identity_rows, overlap[row])
                )
        for label, count in result.summary().items():
            row = self.summary.insert("", "end", values=(label, count))
            lines = [f"Run ID: {result.run_id}"]
            if label == "Rows absent from export":
                if result.omitted_source_ids:
                    lines = ["Missing since the previous run. Saved links are kept.",
                             *sorted(result.omitted_source_ids), "", *lines]
                else:
                    lines.insert(0, "No rows went missing since the previous run.")
            self.details[self.summary][row] = "\n".join(lines)
        rate_help = {
            "Identity review rate": "CRM records in identity review out of all CRM records in this run.",
            "Field review rate": "Fields needing review out of all fields checked across resolved contacts.",
        }
        for label, (pending, total) in result.review_rates().items():
            row = self.summary.insert("", "end", values=(label, f"{pending} of {total}"))
            self.details[self.summary][row] = f"{rate_help[label]}\n\nRun ID: {result.run_id}"
        self.refresh_home(result, input_records)
        if grouping or field_review or (review and not review.same_person):
            self.show_page("Needs your check")
        elif review or split:
            self.show_page("People")
        else:
            self.show_page("Home")
        rows = self.links.get_children()
        if rows:
            paired = next((row for row in rows if len(self.details[self.links][row][1]) == 2), rows[0])
            if review is not None and review.same_person:
                contact_id = result.links[review.sf_id]
                paired = next(row for row in rows if self.details[self.links][row][0] == contact_id)
            if split is not None:
                contact_id = result.links[split.source_id]
                paired = next(row for row in rows if self.details[self.links][row][0] == contact_id)
            self.links.selection_set(paired)
            self.links.see(paired)
        prefix = ""
        if review is not None:
            prefix = "Saved as same person. " if review.same_person else "Saved as different people. "
        if split is not None:
            prefix = "Moved record to a separate contact. "
        if grouping:
            prefix = "Saved contact grouping. "
        if field_review:
            prefix = "Saved field choices. "
            affected = next((row for row in self.reviews.get_children(field_section)
                             if self.basis_rows.get((self.reviews, row)) ==
                             (field_review.contact_id, field_review.field)), None)
            if affected:
                self.reviews.selection_set(affected)
                self.reviews.see(affected)
                self.review_queue.focus_review(affected)
        self.status.set(
            f"{prefix}{result.created_contacts} new contacts · {result.created_links} new links · "
            f"{result.identity_review_count} identity reviews · {result.field_review_count} field reviews\n"
            f"{result.changed_rows} new or changed rows · {result.unchanged_rows} unchanged · "
            f"{result.omitted_rows} absent · {result.reused_pairs} pair scores reused\n"
            + ("Next: open Needs your check." if result.identity_review_count or result.field_review_count
               else "Next: check Run summary.")
        )

    def basis_menu(self, event, table):
        row = table.identify_row(event.y)
        basis = self.basis_rows.get((table, row))
        if self.busy or basis is None:
            return
        table.selection_set(row)
        menu = tk.Menu(table, tearoff=False)
        menu.add_command(label="Review contact fields", command=lambda: self.show_basis(*basis))
        if len(self.bases[basis[0]]["all_available_records"]) > 1:
            menu.add_command(label="Split linked records…", command=lambda: self.show_split(basis[0]))
        menu.add_separator()
        add_table_copy_actions(menu, table, event)
        return show_menu(menu, event)

    @staticmethod
    def review_event_row(table, event):
        if getattr(event, "keysym", "") == "Return":
            return next(iter(table.selection()), "")
        return table.identify_row(event.y)

    def open_log_review(self, event):
        target = self.log_review_targets.get(self.review_event_row(self.log, event))
        if target is None or self.busy:
            return
        self.show_page("Needs your check")
        self.review_queue.focus_review(target)

    def open_pending_review(self, event):
        self.open_review_case(self.review_event_row(self.reviews, event))

    def decide_home_case(self, row, same_person):
        decision = self.review_rows.get(row)
        if decision and decision.sf_id and decision.hs_id:
            self.resolve_review(decision, same_person)

    def open_review_case(self, row):
        if self.busy or self.review_context is None:
            return
        group = self.group_rows.get(row)
        if group:
            open_group_review(self.root, *group, self.save_grouping)
            return
        decision = self.review_rows.get(row)
        if decision and decision.sf_id and decision.hs_id:
            _, salesforce, hubspot = self.review_context
            sf = next(record for record in salesforce if record.uid == decision.sf_id)
            hs = next(record for record in hubspot if record.uid == decision.hs_id)
            open_pair_review(self.root, sf, hs, decision, lambda same: self.resolve_review(decision, same))
            return
        if decision:
            _, salesforce, hubspot = self.review_context
            uid = decision.sf_id or decision.hs_id
            record = next(record for record in salesforce + hubspot if record.uid == uid)
            popup = tk.Toplevel(self.root)
            popup.title("Review CRM record")
            popup.geometry("650x380")
            popup.transient(self.root)
            frame = ttk.Frame(popup, padding=14)
            frame.pack(fill="both", expand=True)
            ttk.Label(frame, text="Add a name, email, or phone in the CRM, then load a new export.",
                      wraplength=560).pack(anchor="w", pady=(0, 8))
            table = TraitTable(frame, ("Field", record_heading(record)))
            table.set_rows(comparison_rows((record,)))
            table.pack(fill="both", expand=True)
            json_export_controls(frame, "record-review.json",
                                 lambda: {"record": record_export(record), "reason": decision.reason}).pack(
                                     anchor="w", pady=(6, 0)
                                 )
            return
        basis = self.basis_rows.get((self.reviews, row))
        if basis:
            self.show_basis(*basis)

    def refresh_home(self, result, records):
        linked = defaultdict(set)
        for uid, contact_id in result.links.items():
            linked[contact_id].add(records[uid].source)
        paired = sum(len(sources) > 1 for sources in linked.values())
        cases = []
        queue = []
        for section in self.reviews.get_children():
            for row in self.reviews.get_children(section):
                name = self.reviews.item(row, "text")
                reason = self.reviews.item(row, "values")[-1]
                decision = self.review_rows.get(row)
                group = self.group_rows.get(row)
                field = self.basis_rows.get((self.reviews, row))
                reopened = bool(decision and decision.rule == "saved_evidence_shared")
                if group:
                    reopened = any(d.rule == "saved_evidence_shared" for d in group[2])
                    reason = f"{len(group[0])} CRM records may belong together."
                if field:
                    reopened = reason.startswith("Usable source values changed since")
                    reason = f"{FIELD_LABELS[field[1]]} — {reason}"
                queue.append(QueueReview(row, name, reason, "field" if field else "identity", reopened))
                traits = ()
                if decision and decision.sf_id and decision.hs_id:
                    left, right = records[decision.sf_id], records[decision.hs_id]
                    traits = [
                        (label, sf, hs, normalize(sf) == normalize(hs))
                        for label, sf, hs, normalize in (
                            ("Name", f"{left.first} {left.last}", f"{right.first} {right.last}", fold),
                            ("Email", left.email, right.email, norm_email),
                            ("Phone", left.phone, right.phone, norm_phone),
                            ("Company", left.company, right.company, company_tokens),
                        )
                    ]
                cases.append((row, name, reason, traits))
        cases.sort(key=lambda case: not case[3])
        self.home.refresh((len(records), paired, len(linked) - paired, result.changed_rows,
                           datetime.now().strftime("%d %b %Y")), cases)
        self.review_queue.load(queue, loaded=True)
        self.activity.set_summary(result)
        self.nav["Needs your check"].set_badge(len(cases))

    def save_grouping(self, grouping):
        database, salesforce, hubspot = self.review_context
        self.status.set("Saving contact grouping…")
        future = self.worker.submit(lambda: (
            salesforce, hubspot, sync_links(database, salesforce, hubspot, group_review=grouping)
        ))
        self.wait_for_run(future, database, grouping=grouping)

    def show_basis(self, contact_id, field=None):
        if not self.busy and self.review_context is not None:
            open_contact_review(self.root, self.bases[contact_id], field, self.save_field_choices)

    def show_split(self, contact_id):
        if self.busy or self.review_context is None:
            return
        basis = self.bases[contact_id]
        window = tk.Toplevel(self.root)
        window.title(f"Split linked records — {basis['person']}")
        window.transient(self.root)
        window.grab_set()
        frame = ttk.Frame(window, padding=16)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Choose the CRM record to move to a separate contact.",
                  wraplength=460).pack(anchor="w")
        ttk.Label(frame, text="The other records will keep their contact ID.",
                  wraplength=460).pack(anchor="w", pady=(3, 12))
        ids = list(basis["all_available_records"])
        database, salesforce, hubspot = self.review_context
        records = {record.uid: record for record in salesforce + hubspot}
        members = [records[uid] for uid in ids]
        choices = [record_heading(record) for record in members]
        comparison = TraitTable(frame, ("Field", *choices), height=7)
        comparison.set_rows(comparison_rows(members))
        comparison.pack(fill="both", expand=True, pady=(0, 10))
        record = ttk.Combobox(frame, state="readonly", values=choices, width=45)
        record.pack(fill="x")
        buttons = ttk.Frame(frame)
        buttons.pack(fill="x", pady=(12, 0))

        def submit():
            split = IdentitySplit(contact_id, ids[record.current()])
            window.destroy()
            self.status.set("Saving contact split…")
            future = self.worker.submit(lambda: (
                salesforce, hubspot, sync_links(database, salesforce, hubspot, split=split)
            ))
            self.wait_for_run(future, database, split=split)

        move = ttk.Button(buttons, text="Move to separate contact", state="disabled", command=submit)
        move.pack(side="right")
        ttk.Button(buttons, text="Cancel", command=window.destroy).pack(side="right", padx=8)
        json_export_controls(buttons, "split-review.json", lambda: {
            "contact_id": contact_id, "records": [record_export(member) for member in members],
            "selected_record": ids[record.current()] if record.current() >= 0 else None,
        }).pack(side="left")
        record.bind("<<ComboboxSelected>>", lambda event: move.state(["!disabled"]))

    def save_field_choices(self, actions):
        database, salesforce, hubspot = self.review_context
        self.status.set("Saving field choices…")
        future = self.worker.submit(lambda: (
            salesforce, hubspot, sync_links(database, salesforce, hubspot, field_reviews=actions)
        ))
        self.wait_for_run(future, database, field_review=next(
            (action for action in actions if action.source_id), actions[0]
        ))

    def show_detail(self):
        self.tab_guide.set(TAB_GUIDE.get(self.tabs.tab("current", "text"), ""))
        table = (self.records, self.links, self.reviews, self.log, self.summary)[self.tabs.index("current")]
        selected = table.selection()
        value = self.details[table].get(selected[0]) if selected else None
        self.record_detail.grid_remove()
        if table is self.links:
            self.detail.grid_remove()
            self.comparison.grid()
            self.root.after_idle(self.reset_contact_layout)
            self.schedule_contact_height_check()
            self.contact_id.configure(text=f"Resolved contact ID: {value[0]}" if value else "")
            for source, pane in self.source_details.items():
                records = value[1].get(source, ()) if value else ()
                if records:
                    pane.set_columns(("Field", *(record.source_id for record in records)))
                    pane.set_rows(comparison_rows(records))
                else:
                    pane.set_columns(("Field", "Value"))
                    pane.set_rows((("CRM record", "No record in this export"),) if value else ())
            decisions = value[2] if value else ()
            rows = []
            for decision in decisions:
                status = "Needs review" if decision.needs_review else "Approved" if decision.reviewed else "Automatic"
                rows.append((FIELD_LABELS[decision.field], display_value(decision.value), status,
                             display_value(decision.source_id), decision.reason))
            self.resolution.set_rows(rows)
        elif table is self.records:
            self.comparison.grid_remove()
            self.detail.grid_remove()
            self.record_detail.grid()
            self.record_detail.set_rows(comparison_rows((value,)) if value else ())
        else:
            self.comparison.grid_remove()
            self.detail.grid()
            self.set_text(self.detail, value or "")

    @staticmethod
    def set_text(widget, contents):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", contents)
        widget.configure(state="disabled")

    def remember_main_window_geometry(self, event):
        if event.widget is self.root and self.root.state() == "normal":
            self.main_window_geometry = self.root.geometry()

    def close(self):
        if self.root.state() == "normal":
            self.main_window_geometry = self.root.geometry()
        self.onboarding.save_dialog_position("ContactSync main window", self.main_window_geometry)
        self.worker.shutdown(wait=False)
        self.root.destroy()


def main():
    root = tk.Tk()
    SyncWindow(root)
    root.mainloop()


if __name__ == "__main__":
    main()
