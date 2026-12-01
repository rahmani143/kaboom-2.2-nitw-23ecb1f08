# Kaboom AI take-home | 2.2 Cross-CRM contact sync

- **Name:**
- **College and roll number:**
- **Problem:** 2.2 Cross-CRM contact sync

## Demo video

[Link to your 2 to 3 minute screen recording with your voice]

## Setup

Open a terminal in the cloned repository and check that Python 3.11 or later
is available with `python --version`. The command-line tools use Python's
standard library and the sample CSVs in `data/`.

```powershell
python -m eval.records data
python -m eval.links data
```

The first command should load 15 Salesforce and 14 HubSpot records. Run the
second command again against the same database to check that the replay
creates zero contacts and zero links.

## How to run the demo

Run the source adapters from the repository root with Python 3.11 or later.

```powershell
python -m eval.records data
```

The command reads both sample exports and prints their contact counts. If your
exports are in a subdirectory such as `data/run1`, pass `--run run1`.
Use `eval.records.load_run` in Python to get the two lists of mapped contacts,
including the original source IDs and CSV values.

Run the persistent contact linker twice to see the initial assignments and a replay.

```powershell
python -m eval.links data
python -m eval.links data
```

The linker saves CRM record IDs and their resolved contact IDs in
`contact_links.sqlite3`. Use `--db` to select a different database. Reuse the
same database across exports to keep existing contact IDs when values change.
Automatic matching sends proposed duplicate CRM links for review. A reviewer
can confirm that multiple records from a CRM belong to the same person.

Open the desktop interface with `python -m eval.gui`. Choose a folder that
contains both CSV exports. **Load exports** previews the mapped records and
their source values. **Run sync** writes to the selected database and refreshes
the linked contacts and review decisions. In **Contacts by person**, each row
shows which Salesforce and HubSpot IDs share a resolved contact. Select a row to
compare the original values from the current exports side by side. **Run summary**
shows the latest sync counts.

The app opens on **Home**. Choose **Add new files** to reach the import
controls, or **Preview first** to inspect the selected exports. After sync,
Home shows the latest counts and the reviews waiting for a decision.

Use **What changed** in the sidebar to browse the saved decision history.
Filter by person or CRM ID, the kind of decision, Automatic or Reviewer, or
date. Select a decision to see its evidence and double-click a waiting decision
from the current run to find it in **Needs your check**. You can copy or save
the filtered history or the selected evidence as JSON.

Click **How to use** for the step-by-step walkthrough, or open
[the written guide](HOW_TO_USE.md). Each tab explains what you can
do next. Hover over clipped text to read the full value. In the Decision log
and review queue, press **Enter** on a selected row to take the same action as
double-clicking it.

**Proposed values** shows the field choices for the selected contact and the
source record behind each choice. Blank and unusable values cannot replace
usable ones. When personal emails or titles disagree, the newest usable
record is suggested for review. Opted-out status takes precedence. Other
conflicting fields are also marked for review. The app calculates proposals
from the current exports each run.

Open **Decision log** after sync to inspect the latest run. Right-click a person
in **Decision log** or **Contacts by person** and choose **Review contact
fields**. The table shows Salesforce, HubSpot, the selected value, and the
status for each field. Select a row to see the reason and its usable sources.
Use the **Your choice** dropdown beside each field, then commit the selections
together with **Save all choices**. The dialog names the fields that
need attention. From **To be reviewed**, double-click a field to open the same
table. If the usable values change after approval, the field reopens.
Identity decision evidence stays available by selecting its row in the log.

Each run's entries are stored in the link database. To read the stored history
as JSON lines, run:

```powershell
python -m eval.decision_log contact_links.sqlite3
```

Add `--run RUN_ID` to filter the output to the ID shown in the entry details.

Reuse the same database when syncing a newer full export. The app fingerprints
each row and reports new or changed, unchanged, and absent rows. It reuses
matching evidence for unchanged pairs when the matching rules and shared
identifiers agree, then checks ambiguity across the current exports. An absent
row leaves its saved link available when it reappears. The checkpoint is saved
in the same transaction as the links and decision log.
Select **Rows absent from export** in **Run summary** to see which CRM IDs
were present in the previous run but missing from the current export.

If a saved link loses its matching support because its email or phone is shared,
the pair appears in **To be reviewed**. Its contact ID is preserved while an
admin confirms or splits the link.

### Preview a sync or undo a link

Use **Download JSON** or **Copy JSON** in a data dialog to save or copy the
record comparison, review, dry-run preview, or evaluation report. Download
opens a file picker. Unsaved field choices and group assignments are labeled
separately from saved values in the exported data.

Select text in a details panel and press **Ctrl+C**. In a table, select a row
and press **Ctrl+C**, or right-click to copy a single cell. Right-click labels
to copy their full text.

Click **Preview** to see new contacts, links, field changes, and pending
reviews for your selected exports. The **Before** and **After** columns show
what would change. Select a row for source evidence. The preview runs
on a temporary copy of your database, so it leaves the saved state intact.
**Apply these changes** saves using the exports loaded for that preview.
**Cancel** returns without saving. If the database or field rules change
before applying, run a new preview.

In **Contacts by person**, right-click a person with multiple CRM records and
choose **Split linked records**. Select the record to move to a separate contact.
The other records keep their current contact ID, and the app records the split
in the decision log and honors it on future syncs.

**Which ID survives?** If a pair review joins two existing contacts, the ID
linked to the Salesforce record survives. If only one has an ID, that ID
survives. When splitting, the remaining records keep the original ID and the
moved record receives a new one. In a group review, the app favors retaining
IDs with the largest overlap between the old contact and the new group.
Separations are stored against the CRM record IDs, so changes to email or
phone leave them in place.

### GUI layout and test resets

Drag the divider below the result table to give the details more height.
In **Contacts by person**, drag either divider between **Salesforce**,
**HubSpot**, and **Proposed values** to resize those panes independently.
Use the checkboxes above the panes to show or hide each one. They start
unchecked when the app opens.
The layout returns to its starting proportions after a successful load, sync,
or review.

To start a feature test with an empty sync state, close the GUI and run:

```powershell
python -m eval.reset_test_db
```

Pass a path after the command if the GUI uses a different test database. The
reset clears saved contacts, links, review decisions, run history, and
checkpoints. The CSV exports stay available for the next first run. This
command is a standalone development utility. Remove its entry point or omit the
module from a distribution when test resets are no longer needed.

In **To be reviewed**, double-click an identity row with both CRM IDs. Compare
the two source cards and the matching evidence, then choose **Yes, link them**
or **No, keep them separate**. **Decide later** leaves the review open for
another time. Decisions are saved in the link database and applied on replay.

If three or more records are connected to a single identity dispute, open the
**Group review** row in **To be reviewed**. The dialog shows each CRM ID and
its contact details. Use each row's **Belongs to** dropdown to group the
records. The live preview updates as you choose. Click **Save grouping** to
apply the whole group. Existing links start together, and unlinked records
start separately.

Edit `eval/matching_rules.json` to add known nicknames, title expansions and
aliases, or shared inbox names. Restart the GUI after editing the file.

### Edit field conflict rules

Edit `eval/field_policy.json`, then click **Run sync** or **Preview** to
load the new settings.

| Strategy | Result when usable values disagree |
|---|---|
| `review` | Ask an admin to choose a value. |
| `suggest_newest` | Show the newest value as a suggestion for approval. |
| `newest_wins` | Select the newest usable value. A tie goes to review. |

Opt-out uses `true_wins` so any source's opt-out is preserved. Blank or
unusable values are skipped before applying the strategy. Saved reviewer
choices still take precedence while their source values stay valid.

To test, use a fresh test database with the sample exports. Run sync and
find Jonathan Mercer in **Contacts by person**. Enable **Proposed values**
and find **Phone**, which starts in review. Change `"phone": "review"` to
`"phone": "newest_wins"`, save the file, and run sync again. His phone picks
the newest usable value automatically. Restore `review` before rerunning the
standard synthetic evaluation.

## How to run the evaluation set and your results

In the GUI, click **Run evaluation** to open the results window. **Cases** shows
each expected and actual outcome, **Sync checks** shows replay, merge,
fresh-import, and shuffled-row checks,
and **Run comparison** puts the three runs side by side.

You can also run the 16 synthetic cases from the terminal:

```powershell
python -m eval.evaluation
python -m unittest eval.test_match eval.test_normalize eval.test_links
```

The evaluation creates fresh exports and a temporary SQLite database. It
checks the saved link and review outcomes, field proposals, exact changed
source IDs, and final replay. It also compares linked source pairs with the
synthetic ground truth and prints the IDs of any incorrect merges.

The fresh-import check compares the incremental Run 2 result with Run 2 loaded
into a separate empty database. It compares source-record groups, field
decisions, and reviews. The shuffled-row check repeats the fresh import with a
fixed shuffle and compares the same outcomes.

The dry-run checks compare each previewed link, field change and review with
the actual Run 2 result, and verify that the preview left the database
byte-for-byte unchanged.

Current results are 16 of 16 cases passed and zero incorrect merges in the
synthetic data. Run 2 reported 6 new or changed rows, 26 unchanged rows,
3 new links, and 4 contacts with changed selected values. The replay reported
zero changes, new contacts, or new links.

The separate **Holdout cases** tab reports five new synthetic cases written
against the existing rules. The initial score was **4 of 5**. H01 exposed a
missed review for Abigail and Abby, who share an email but have different
first names. The engine now sends a matching non-role email with conflicting
names to review when that address appears once per CRM. All five holdout
cases now pass. The CLI prints the scores separately and uses the main
cases and sync checks for its exit status.

**Matching baselines** compares automatic Salesforce–HubSpot pairs against
the synthetic Run 2 ground truth. Email-only uses equal normalized emails.
Name-only uses equal normalized first and last names. On this dataset our
engine produced **0 wrong merges and 3 missed links**, email-only produced
**2 and 4**, and name-only produced **1 and 4**. All three missed links from
our engine were pending admin review. Select a matcher to see the exact
records behind its counts.

Match confidence describes the strength of evidence under our rules.
**High** means a personal email and compatible names agree, or a non-shared
phone, compatible names, and the employer agree. Conflicting saved links or
competing candidates can still require review. **Low** means the evidence is
weak, conflicting, or ambiguous, so the app asks for an admin decision.
These labels are based on the matching rules.

For an interactive run, open **Run summary** in the GUI after sync. It shows
changes, reused comparisons, saved links, and separate counts for identity and
field reviews. **Contacts with changed values** counts previously resolved
contacts whose selected field values differ from the previous logged run.
**Identity review rate** counts distinct CRM records in pending cases out of
the rows in the current exports. **Field review rate** counts fields needing
review out of all fields evaluated for resolved contacts.

## Architecture

The CSV adapters in `eval/records.py` map source rows into a common contact
model. `eval/match.py` and `eval/conflicts.py` evaluate identity and field
evidence. `eval/links.py` stores links, checkpoints, reviewer choices, and
the audit trail in SQLite. The Tkinter GUI and CLI call the same engine.

## Assumptions

- Each run receives two full contact exports. Stable CRM record IDs identify
  source rows across exports.
- A missing row can be an export omission, so its saved link is retained.
- Date comparisons use UTC. Phone normalization is designed for the formats
  in the sample data.

## Key design decisions and trade-offs

- Conflicting identity evidence goes to review. Admins can group records,
  keep them separate, or split a saved link.
- Field rules are configurable. The defaults preserve opt-outs and require
  approval when usable phone, title, or email values genuinely disagree.
- Dry run uses a temporary database copy. The real sync commits links,
  decisions, and checkpoints together.

## Synthetic data

The checked-in CSVs contain fictional contacts from two CRMs. The evaluation
uses `data/generate_data.py` to build two full exports with stable synthetic
ground truth. The five additional holdout cases are in `data/holdout/`.

## AI usage notes

I used OpenAI Codex to help implement the sync engine and desktop GUI, and to
write regression tests for the matching and review workflows.

The AI initially enforced a one-record-per-CRM limit for each person. I caught
the mistake while reviewing Hannah Brooks in the GUI. After linking
Salesforce record `0035e00000CON10` to HubSpot record `510010`, the app
rejected my attempt to confirm Salesforce record `0035e00000CON11` as the
same person.

We changed the review flow to let an admin confirm multiple records from the
same CRM. Automatic matching still sends competing records to review. We
verified the fix in the GUI and added a regression test that confirms all
three records share Hannah's existing contact ID after a rerun.

## Known limitations and what you would build next

The app works with local CSV exports and SQLite. Live CRM APIs, scheduled
sync, and CRM write-back would require separate integration work. The
synthetic tests exercise the listed scenarios. Production matching quality
and performance on large exports would need broader validation.
