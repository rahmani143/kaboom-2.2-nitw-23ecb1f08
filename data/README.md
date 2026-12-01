# Synthetic contact exports

For the video demo, choose these two files in **Add files**:

| App row | File |
| --- | --- |
| CRM file 1 | [salesforce_contacts.csv](salesforce_contacts.csv) |
| CRM file 2 | [hubspot_contacts.csv](hubspot_contacts.csv) |

The generator builds the
two runs used by the evaluation. The expected outcomes are in
`eval_cases.json`, and the separate holdout fixtures are in `holdout/`.

`opportunities.csv` gives each fictional account a sample deal and connects
it to a contact from one of the CRM exports. The app syncs contact records.

`python -m data.generate_test_dataset --people 50` creates a new folder
under `test_runs/` with two fictional CSVs, a synced SQLite database,
ground truth, and a test report. Add `--seed 42` to reproduce the exports.
