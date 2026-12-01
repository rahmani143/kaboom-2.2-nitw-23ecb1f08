# Data notes
- The contact fixtures are deterministic and hand-authored. Run `python data/generate_data.py` from the repository root to generate both runs under `data/data/`.
- The main dataset has 10 fictional accounts and 32 distinct CRM records across the two runs. All email addresses use the reserved `.example` domain.
- Run 2 is a full re-export. The engine compares row contents with the previous export so it can detect changes even when their timestamp stays the same.
- `opportunities.csv` contains one hand-authored deal per fictional account. `AccountId` matches the generator's account list. `PrimaryContactCRM` and `PrimaryContactId` identify the primary contact in the sample exports. The deal names, dates, amounts, and stages are fictional. This file provides CRM context for the fixture and stays outside the contact sync workflow.
- `data/ground_truth.json`: record id -> true person id (used only by evaluation, never by the sync logic).
- `data/expected_incremental.json`: what each run should process.
- `eval_cases.json`: 16 cases, each with expected link decision (match / no_match / review), field-level expectation and a reason.
- To add a case: append a row to both CSVs in `generate_data.py`, add its truth id, add an entry in `cases`.
- Minimum mess covered: job change (E05), shared inbox (E06-E08), title spelled 3 ways (E01, E02, run 2).
