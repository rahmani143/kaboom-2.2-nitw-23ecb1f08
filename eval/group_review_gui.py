"""Show competing source records together and let an admin assign them to people."""

import tkinter as tk
from dataclasses import asdict
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText

from .group_reviews import GroupReview
from .home_gui import BG, BLUE, BORDER, INK, MUTED, WHITE
from .json_export_gui import json_export_controls
from .normalize import company_tokens, fold, norm_email, norm_phone, title_key
from .rounded_widgets import RoundedButton, RoundedCard
from .trait_tables import TraitTable, comparison_rows, record_export, record_heading


def open_pair_review(root, salesforce, hubspot, decision, submit):
    window = tk.Toplevel(root)
    window.title("Review identity match")
    window.geometry("880x540")
    window.minsize(660, 455)
    window.transient(root)
    window.grab_set()
    window.bind("<Escape>", lambda _: window.destroy())
    frame = tk.Frame(window, background=BG, padx=16, pady=14)
    frame.pack(fill="both", expand=True)
    tk.Label(frame, text="Are these the same person?", bg=BG, fg=INK,
             font=("Segoe UI", 18, "bold")).pack(anchor="w")
    tk.Label(frame, text=decision.reason, bg=BG, fg=MUTED, wraplength=615,
             justify="left").pack(anchor="w", pady=(4, 10))

    actions = tk.Frame(frame, background=BG)
    actions.pack(side="bottom", fill="x", pady=(10, 0))

    def choose(same_person):
        window.destroy()
        submit(same_person)

    ttk.Button(actions, text="Decide later", command=window.destroy).pack(side="left")
    RoundedButton(actions, "Yes, link them", lambda: choose(True), fill=BLUE, color=WHITE,
                  hover="#1B45B0").pack(side="right")
    RoundedButton(actions, "No, keep them separate", lambda: choose(False), fill=WHITE,
                  color="#6B4200", hover="#FFF6E0", outline="#B78D47").pack(side="right", padx=(0, 8))
    utility = tk.Frame(frame, background=BG)
    utility.pack(side="bottom", fill="x", pady=(7, 0))
    json_export_controls(utility, "identity-review.json", lambda: {
        "records": [record_export(salesforce), record_export(hubspot)],
        "review": asdict(decision),
    }).pack(side="left")
    tk.Label(utility, text=f"Match confidence: {decision.confidence.capitalize()} (rule-based)",
             bg=BG, fg=MUTED).pack(side="right")
    if decision.evidence:
        evidence = ScrolledText(frame, height=3, wrap="word", font=("Segoe UI", 10))
        evidence.pack(side="bottom", fill="x", pady=(8, 0))
        evidence.insert("1.0", "\n".join(decision.evidence))
        evidence.configure(state="disabled")

    comparisons = comparison_rows((salesforce, hubspot))
    normalizers = {
        "First name": fold, "Last name": fold, "Email": norm_email, "Phone": norm_phone,
        "Job title": title_key, "Company": company_tokens, "Email opt-out": fold,
    }
    panels = tk.Frame(frame, background=BG)
    panels.pack(fill="both", expand=True)
    for index, record in enumerate((salesforce, hubspot)):
        panels.columnconfigure(index, weight=1, uniform="pair")
        panels.rowconfigure(0, weight=1)
        card = RoundedCard(panels, fill=WHITE, border=BORDER)
        card.grid(row=0, column=index, sticky="nsew", padx=(0, 6) if index == 0 else (6, 0))
        tk.Label(card.content, text=record_heading(record), bg=WHITE, fg=INK,
                 font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(0, 3))
        tk.Label(card.content, text=f"{record.first} {record.last}".strip(), bg=WHITE, fg=MUTED).pack(anchor="w")
        table = TraitTable(card.content, ("Field", "Value", "Comparison"), height=7)
        table.tree.column("Comparison", width=85, minwidth=70)
        table.tree.tag_configure("different", background="#FFF6E0")
        table.tree.tag_configure("same", foreground="#14673A")
        for label, left, right in comparisons:
            normalize = normalizers.get(label)
            status = ""
            if normalize and (left, right) != ("—", "—"):
                matches = left == right or (
                    left != "—" and right != "—" and bool(normalize(left)) and normalize(left) == normalize(right)
                )
                status = "Same" if matches else "Different"
            table.tree.insert("", "end", tags=(status.casefold(),),
                              values=(label, (left, right)[index], status))
        table.pack(fill="both", expand=True, pady=(5, 0))
    return window


def open_group_review(root, records, links, decisions, submit):
    window = tk.Toplevel(root)
    window.title("Review competing records")
    window.geometry("1120x650")
    window.minsize(790, 520)
    window.transient(root)
    window.grab_set()
    window.bind("<Escape>", lambda _: window.destroy())
    frame = tk.Frame(window, bg=BG, padx=16, pady=14)
    frame.pack(fill="both", expand=True)
    tk.Label(frame, text="These records might belong together", bg=BG, fg=INK,
             font=("Segoe UI", 18, "bold")).pack(anchor="w")
    tk.Label(frame, text=f"{len(records)} CRM records. Assign records to the same person if they belong together.",
             bg=BG, fg=MUTED, wraplength=690, justify="left").pack(anchor="w", pady=(4, 10))

    footer = tk.Frame(frame, bg=BG)
    footer.pack(side="bottom", fill="x", pady=(10, 0))
    preview = tk.StringVar()
    tk.Label(frame, textvariable=preview, bg="#EEF2FA", fg="#194A75", wraplength=720, justify="left",
             anchor="w", padx=10, pady=8).pack(side="bottom", fill="x", pady=(8, 0))

    panes = ttk.Panedwindow(frame, orient=tk.VERTICAL)
    panes.pack(fill="both", expand=True)
    assignments_panel = tk.Frame(panes, bg=BG)
    panes.add(assignments_panel, weight=2)
    assignments_card = RoundedCard(assignments_panel, fill=WHITE, border=BORDER)
    assignments_card.pack(fill="both", expand=True)
    host = assignments_card.content
    canvas = tk.Canvas(host, background=WHITE, height=170, highlightthickness=0)
    scrollbar = ttk.Scrollbar(host, command=canvas.yview)
    scrollbar.pack(side="right", fill="y")
    canvas.configure(yscrollcommand=scrollbar.set)
    canvas.pack(fill="both", expand=True)
    rows = tk.Frame(canvas, bg=WHITE)
    content = canvas.create_window(0, 0, window=rows, anchor="nw")
    rows.bind("<Configure>", lambda _: canvas.configure(scrollregion=canvas.bbox("all")))
    titles = ("CRM record", "Name", "Email", "Phone", "Company", "Belongs to")
    weights = (2, 2, 3, 2, 2, 2)
    for col, (title, weight) in enumerate(zip(titles, weights)):
        tk.Label(rows, text=title, bg="#EEF2FA", fg=INK, font=("Segoe UI", 10, "bold"),
                 anchor="w", padx=6, pady=5).grid(row=0, column=col, sticky="nsew")
        rows.columnconfigure(col, weight=weight, uniform="records")

    evidence_tabs = ttk.Notebook(panes)
    panes.add(evidence_tabs, weight=3)
    comparison = TraitTable(evidence_tabs, ("Field", *(record_heading(record) for record in records)), height=6)
    comparison.set_rows(comparison_rows(records))
    evidence_tabs.add(comparison, text="Compare all details")
    reason_panel = ttk.Frame(evidence_tabs, padding=6)
    evidence_tabs.add(reason_panel, text="Why this needs review")
    evidence = ScrolledText(reason_panel, height=5, wrap="word", font=("Segoe UI", 10))
    evidence.pack(fill="both", expand=True)
    reasons = ["Existing links start together. Records without a link start separately."]
    for decision in decisions:
        reasons.append(f"{decision.sf_id or '—'} / {decision.hs_id or '—'} — {decision.reason}")
        reasons.extend(decision.evidence)
    evidence.insert("1.0", "\n".join(reasons))
    evidence.configure(state="disabled")

    starting_groups = {}
    assignments = {}
    selected_people = {}
    menus = {}
    labels = []

    def person_name(number):
        return f"Person {chr(64 + number)}" if number <= 26 else f"Person {number}"

    def grouping():
        groups = {}
        for uid, group in assignments.items():
            groups.setdefault(group, []).append(uid)
        return dict(sorted(groups.items()))

    def update_preview():
        groups = grouping()
        choices = [person_name(number) for number in groups] + ["New person"]
        for uid, menu in menus.items():
            menu.configure(values=choices)
            selected_people[uid].set(person_name(assignments[uid]))
        parts = [
            f"{person_name(number)}: {len(members)} {'record' if len(members) == 1 else 'records'}"
            for number, members in groups.items()
        ]
        preview.set("Live preview  ·  " + "  ·  ".join(parts))

    def assign(uid):
        chosen = selected_people[uid].get()
        groups = grouping()
        if chosen == "New person":
            if len(groups[assignments[uid]]) > 1:
                assignments[uid] = next(number for number in range(1, len(records) + 1) if number not in groups)
        else:
            assignments[uid] = next(number for number in groups if person_name(number) == chosen)
        update_preview()

    for index, record in enumerate(records, start=1):
        key = links.get(record.uid, record.uid)
        assignments[record.uid] = starting_groups.setdefault(key, len(starting_groups) + 1)
        background = "#F4F6FA" if index % 2 == 0 else WHITE
        for column, value in enumerate((
            record_heading(record), f"{record.first} {record.last}".strip(),
            record.email, record.phone, record.company,
        )):
            cell = tk.Label(rows, text=value or "—", bg=background, fg=INK,
                            anchor="w", justify="left", padx=6, pady=6)
            cell.grid(row=index, column=column, sticky="nsew")
            labels.append((cell, weights[column]))
        selected_people[record.uid] = tk.StringVar()
        picker = ttk.Combobox(rows, textvariable=selected_people[record.uid], width=12, state="readonly")
        picker.grid(row=index, column=5, sticky="ew", padx=5, pady=3)
        picker.bind("<<ComboboxSelected>>", lambda _, uid=record.uid: assign(uid))
        menus[record.uid] = picker

    def resize(event):
        canvas.itemconfigure(content, width=event.width)
        for label, weight in labels:
            label.configure(wraplength=max(65, event.width * weight // sum(weights) - 13))

    canvas.bind("<Configure>", resize)
    canvas.bind("<MouseWheel>", lambda event: canvas.yview_scroll(-(event.delta // 120), "units"))
    update_preview()

    def save():
        groups = tuple(tuple(members) for members in grouping().values())
        window.destroy()
        submit(GroupReview(groups, tuple((record.uid, links.get(record.uid)) for record in records)))

    RoundedButton(footer, "Save grouping", save, fill=BLUE, color=WHITE, hover="#1B45B0").pack(side="right")
    ttk.Button(footer, text="Cancel", command=window.destroy).pack(side="right", padx=8)
    json_export_controls(footer, "group-review.json", lambda: {
        "records": [record_export(record) for record in records],
        "reviews": [asdict(decision) for decision in decisions],
        "assigned_people": {uid: person_name(number) for uid, number in assignments.items()},
        "groups": {person_name(number): members for number, members in grouping().items()},
        "saved_contact_ids": {record.uid: links.get(record.uid) for record in records},
    }).pack(side="left")
    return window
