# Kaboom AI take-home: [problem ID and title]

- **Name:**
- **College and roll number:**
- **Problem:** [for example, 2.1 Order form terms extraction and account linking]

## Demo video

[Link to your 2 to 3 minute screen recording with your voice]

## Setup

[Steps to run this from a fresh clone]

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
compare the original values from the current exports side by side. **This run**
shows whether the sync added links or reused them.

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
Stage choices using **Use selected value** or **Send to review**, then commit
them together with **Save choices**. The details panel names the fields that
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

### Preview a sync or undo a link

Click **Dry run** to see new contacts, links, field changes, and pending
reviews for your selected exports. Select a row for details. The preview runs
on a temporary copy of your database, so it leaves the saved state intact.
**Run sync** recalculates and saves the result using the current exports.

In **Contacts by person**, right-click a person with multiple CRM records and
choose **Split linked records**. Select the record to move to a separate contact.
The other records keep their current contact ID, and the app records the split
in the decision log and honors it on future syncs.

### GUI layout and test resets

Drag the divider below the result table to give the details more height.
In **Contacts by person**, drag either divider between **Salesforce**,
**HubSpot**, and **Proposed values** to resize those panes independently.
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

In **To be reviewed**, select an identity row with both CRM IDs and choose
**They are different people** or **They are the same person**. The choice is
saved in the same link database and applied on replay.

Edit `eval/matching_rules.json` to add known nicknames, title expansions and
aliases, or shared inbox names. Restart the GUI after editing the file.

## How to run the evaluation set and your results

In the GUI, click **Run evaluation** to open the results window. **Cases** shows
each expected and actual outcome, **Sync checks** shows replay and merge checks,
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

Current results are 16 of 16 cases passed and zero incorrect merges in the
synthetic data. Run 2 reported 6 new or changed rows, 26 unchanged rows,
3 new links, and 4 contacts with changed selected values. The replay reported
zero changes, new contacts, or new links.

For an interactive run, open **Run summary** in the GUI after sync. It shows
changes, reused comparisons, saved links, and separate counts for identity and
field reviews. **Contacts with changed values** counts previously resolved
contacts whose selected field values differ from the previous logged run.

## Architecture

[A few lines]

## Assumptions

## Key design decisions and trade-offs

## Synthetic data

[What is in data/ and how you generated it]

## AI usage notes

[Which tools you used and for what, plus one example of where the AI was wrong and how you caught it]

## Known limitations and what you would build next
