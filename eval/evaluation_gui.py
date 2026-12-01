"""Present the synthetic evaluation results in a desktop window."""

import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText

from .json_export_gui import json_export_controls

IDENTITY = {"match": "Link", "no_match": "Keep separate", "review": "Needs review"}


def _table(parent, columns, widths, *, expand=True):
    frame = ttk.Frame(parent)
    frame.pack(fill="both" if expand else "x", expand=expand)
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


def _fill_cases(panel, cases):
    detail = ScrolledText(panel, height=5, wrap="word", state="disabled", font=("Segoe UI", 10))
    detail.pack(side="bottom", fill="x", pady=(8, 0))
    case_table = _table(panel, ("Case", "Scenario", "Result", "Status"), (65, 410, 105, 70))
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


def _fill_baselines(panel, baselines):
    ttk.Label(panel, text="Synthetic Run 2 · A missed link is a true pair that was not automatically linked.",
              wraplength=690).pack(anchor="w", pady=(0, 8))
    overview = _table(panel, ("Matcher", "Wrong merges", "Missed links"), (280, 120, 120), expand=False)
    overview.configure(height=len(baselines))
    for index, baseline in enumerate(baselines):
        overview.insert("", "end", iid=str(index), values=(
            baseline["matcher"], len(baseline["incorrect_merges"]), len(baseline["missed_links"]),
        ))
    ttk.Label(panel, text="Select a matcher to see its record pairs.").pack(anchor="w", pady=(10, 6))
    details = _table(panel, ("Issue", "Salesforce record", "HubSpot record", "Outcome"), (110, 225, 195, 110))

    def show_pairs(event=None):
        details.delete(*details.get_children())
        if not overview.selection():
            return
        baseline = baselines[int(overview.selection()[0])]
        for key, label in (("incorrect_merges", "Wrong merge"), ("missed_links", "Missed link")):
            for pair in baseline[key]:
                details.insert("", "end", values=(
                    label, f"{pair['salesforce_name']} ({pair['salesforce_id']})",
                    f"{pair['hubspot_name']} ({pair['hubspot_id']})", pair["outcome"],
                ))

    overview.bind("<<TreeviewSelect>>", show_pairs)
    if baselines:
        overview.selection_set("0")
        show_pairs()


def open_evaluation_results(root, report):
    cases, merges, checks, summaries, holdout, baselines, testbench = report
    window = tk.Toplevel(root)
    window.title("Evaluation results")
    window.geometry("860x550")
    window.minsize(650, 420)
    window.transient(root)
    frame = ttk.Frame(window, padding=16)
    frame.pack(fill="both", expand=True)

    ttk.Label(frame, text="Evaluation results", font=("Segoe UI", 17, "bold")).pack(anchor="w")
    passed = sum(not case["failures"] for case in cases)
    holdout_passed = sum(not case["failures"] for case in holdout)
    ttk.Label(frame, text=(
        f"Main cases: {passed}/{len(cases)}   ·   Holdout: {holdout_passed}/{len(holdout)}   ·   "
        f"{sum(checks.values())} of {len(checks)} sync checks passed   ·   "
        f"{len(merges)} incorrect merges on main set\n"
        f"Testbench: {sum(not case['failures'] for case in testbench)}/{len(testbench)} passed"
    ), wraplength=750).pack(anchor="w", pady=(3, 12))
    footer = ttk.Frame(frame)
    footer.pack(side="bottom", fill="x", pady=(10, 0))
    ttk.Button(footer, text="Close", command=window.destroy).pack(side="right")
    json_export_controls(footer, "evaluation-results.json", lambda: {
        "cases": cases, "holdout_cases": holdout, "incorrect_merges": merges, "sync_checks": checks,
        "runs": dict(zip(("run1", "run2", "replay"), summaries)),
        "baselines": baselines,
        "testbench_cases": testbench,
    }).pack(side="left")
    tabs = ttk.Notebook(frame)
    tabs.pack(fill="both", expand=True)
    case_panel = ttk.Frame(tabs, padding=8)
    holdout_panel = ttk.Frame(tabs, padding=8)
    check_panel = ttk.Frame(tabs, padding=8)
    run_panel = ttk.Frame(tabs, padding=8)
    baseline_panel = ttk.Frame(tabs, padding=8)
    testbench_panel = ttk.Frame(tabs, padding=8)
    tabs.add(case_panel, text="Cases")
    tabs.add(holdout_panel, text="Holdout cases")
    tabs.add(check_panel, text="Sync checks")
    tabs.add(run_panel, text="Run comparison")
    tabs.add(baseline_panel, text="Matching baselines")
    tabs.add(testbench_panel, text="Testbench")

    _fill_cases(case_panel, cases)
    _fill_cases(holdout_panel, holdout)
    _fill_baselines(baseline_panel, baselines)
    _fill_cases(testbench_panel, testbench)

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
