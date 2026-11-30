"""Present the synthetic evaluation results in a desktop window."""

import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText


IDENTITY = {"match": "Link", "no_match": "Keep separate", "review": "Needs review"}


def _table(parent, columns, widths):
    frame = ttk.Frame(parent)
    frame.pack(fill="both", expand=True)
    table = ttk.Treeview(frame, columns=columns, show="headings", selectmode="browse")
    for column, width in zip(columns, widths):
        table.heading(column, text=column)
        table.column(column, width=width, stretch=column == columns[0] or column == "Scenario")
    scroll = ttk.Scrollbar(frame, command=table.yview)
    scroll.pack(side="right", fill="y")
    table.configure(yscrollcommand=scroll.set)
    table.pack(fill="both", expand=True)
    table.tag_configure("pass", foreground="#157348")
    table.tag_configure("fail", foreground="#B42318")
    return table


def _outcome(passed):
    return ("Pass", "pass") if passed else ("Fail", "fail")


def open_evaluation_results(root, report):
    cases, merges, checks, summaries = report
    window = tk.Toplevel(root)
    window.title("Evaluation results")
    window.geometry("860x550")
    window.minsize(650, 420)
    window.transient(root)
    frame = ttk.Frame(window, padding=16)
    frame.pack(fill="both", expand=True)

    ttk.Label(frame, text="Evaluation results", font=("Segoe UI", 17, "bold")).pack(anchor="w")
    passed = sum(not case["failures"] for case in cases)
    ttk.Label(frame, text=(
        f"{passed} of {len(cases)} cases passed   ·   "
        f"{sum(checks.values())} of {len(checks)} sync checks passed   ·   "
        f"{len(merges)} incorrect merges"
    )).pack(anchor="w", pady=(3, 12))
    ttk.Button(frame, text="Close", command=window.destroy).pack(side="bottom", anchor="e", pady=(10, 0))
    tabs = ttk.Notebook(frame)
    tabs.pack(fill="both", expand=True)
    case_panel = ttk.Frame(tabs, padding=8)
    check_panel = ttk.Frame(tabs, padding=8)
    run_panel = ttk.Frame(tabs, padding=8)
    tabs.add(case_panel, text="Cases")
    tabs.add(check_panel, text="Sync checks")
    tabs.add(run_panel, text="Run comparison")

    detail = ScrolledText(case_panel, height=5, wrap="word", state="disabled", font=("Segoe UI", 10))
    detail.pack(side="bottom", fill="x", pady=(8, 0))
    case_table = _table(case_panel, ("Case", "Scenario", "Result", "Status"), (65, 410, 105, 70))
    case_table.column("Case", stretch=False)
    by_id = {case["id"]: case for case in cases}
    for case in cases:
        status, tag = _outcome(not case["failures"])
        case_table.insert("", "end", iid=case["id"], tags=(tag,), values=(
            case["id"], case["why"], IDENTITY[case["observed"]], status
        ))

    def show_case(event=None):
        selection = case_table.selection()
        if not selection:
            return
        case = by_id[selection[0]]
        lines = [
            case["why"],
            f"Expected: {IDENTITY[case['expected']]}   ·   Actual: {IDENTITY[case['observed']]}",
            f"Field checks: {case['field_count']}",
            *case["failures"],
        ]
        detail.configure(state="normal")
        detail.delete("1.0", "end")
        detail.insert("1.0", "\n".join(lines))
        detail.configure(state="disabled")

    case_table.bind("<<TreeviewSelect>>", show_case)
    if cases:
        first = next((case for case in cases if case["failures"]), cases[0])["id"]
        case_table.selection_set(first)
        case_table.see(first)
        show_case()

    check_table = _table(check_panel, ("Check", "Status"), (460, 80))
    for label, passed in checks.items():
        status, tag = _outcome(passed)
        check_table.insert("", "end", values=(label, status), tags=(tag,))
    status, tag = _outcome(not merges)
    check_table.insert("", "end", values=("No incorrect merges", status), tags=(tag,))
    for merge in merges:
        ids = " / ".join(merge["source_ids"])
        check_table.insert("", "end", values=(f"Run {merge['run']}: {ids}", "Fail"), tags=("fail",))

    metrics = _table(run_panel, ("Metric", "Run 1", "Run 2", "Replay"), (300, 95, 95, 95))
    for metric in summaries[0]:
        metrics.insert("", "end", values=(metric, *(summary[metric] for summary in summaries)))
    return window
