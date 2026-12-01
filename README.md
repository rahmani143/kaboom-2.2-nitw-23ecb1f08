# ContactSync

ContactSync reconciles Salesforce and HubSpot contact exports. It links records
that belong to the same person, flags uncertain matches, and lets a reviewer
choose which details to keep. The desktop app works with CSVs and saves its
results in a local SQLite database.

**Kaboom AI take-home · Problem 2.2 · Cross-CRM contact sync**

Ibrahim Azeem Mohammed · NIT Warangal · 23ECB1F08

[Quick start](#quick-start) · [Demo walkthrough](#demo-walkthrough) · [Evaluation](#evaluation) · [Data and design](#data-and-design)

**[Watch the ContactSync demo on Loom (Demo Video) ](https://www.loom.com/share/5f70499ee6964284bfac0ff639e72b26)**

The video walks through a fresh import, Hannah Brooks’s identity and detail
reviews, a replay with the same database, and the matching baseline results.

![ContactSync Home after the first sync, with 29 CRM rows read and eight items needing a check](docs/screenshots/home.png)

## Quick start

Use **Python 3.11 or later**. The desktop app also needs Tkinter. Run
`python -m tkinter` to check that it opens a small test window.
[requirements.txt](requirements.txt) lists the Python dependencies. There are
no third-party packages to install. ContactSync runs locally and requires no
API keys or environment variables. See [.env.example](.env.example).

After cloning the repo, run these commands from its root:

```powershell
python --version
python -m eval.gui
```

The app starts on **Home**. Open **Add files** and use **Choose file** beside
**CRM file 1** and **CRM file 2** to select `data/salesforce_contacts.csv` and
`data/hubspot_contacts.csv` in either order. The app detects each CRM format.
Use **+** to add another part of an export and **−** to remove a selection.
Select both starting files before clicking **Preview**.

For the demo, click **Create new database** and choose a fresh filename such
as `video-demo.sqlite3`. For later runs, click **Use existing database** and
select the same file to keep saved contact IDs and review decisions.

For a quick CLI check with a separate database:

```powershell
$demoDb = Join-Path ([System.IO.Path]::GetTempPath()) "contact-sync-$([guid]::NewGuid()).sqlite3"
python -m eval.records data
python -m eval.links data --db $demoDb
python -m eval.links data --db $demoDb
```

The sample contains **15 Salesforce** and **14 HubSpot** records. A fresh
sync creates **16 contacts and 24 links**. Replaying it creates **zero new
contacts or links**.

## Demo walkthrough

Start with **Get started** on **Home**. Click a checklist item to open its page,
or use **Continue** to go to the next unfinished item. For a guided walkthrough,
open **How to use** in the sidebar. You can leave it open while you work and
use **Next** or **Back** to move through it. The checklist starts fresh each
time you launch ContactSync.

1. **Preview the update.** See new people, new links, changes to individual
   fields, and items waiting for review. **Apply these changes** saves the
   previewed update. **Cancel** leaves the database untouched.

   ![The read-only Preview page showing pending reviews on a repeat run](docs/screenshots/preview.png)

2. **Review Hannah Brooks’s identity.** Open **Needs your check → Identity
   check** and click **Open** on Hannah’s card. Hannah has two Salesforce
   records and one HubSpot record. Compare all three, assign each to **Person A**
   in the **Belongs to** column, and click **Save grouping** after checking the
   live preview.

   ![Hannah Brooks group review showing two Salesforce records, one HubSpot record, and the live grouping preview](docs/screenshots/group-review.png)

3. **Choose which details to keep.** Open **Detail finalization** to compare
   the CRM values. For Hannah, pick **Hannah** as the first name and click
   **Save all choices**. The defaults fill blanks with a
   usable value, treat equivalent titles as equal, and preserve opt-outs.
   Conflicting values go to review. The newest email or title can appear as
   a suggestion.
4. **Inspect the result.** In **Updated list**, select a person and tick the
   Salesforce, HubSpot, or **Proposed values** boxes to compare those details.
   Right-click a person to review fields or use **Split linked records** to
   move an incorrectly linked record to its own contact. **Recent update**
   shows what changed and why. Open a pending decision there to jump to its review.
5. **Replay the same files.** In **Add files**, choose **Use existing database**
   and select the database from the first run. Keep the same CSVs, click
   **Run sync**, and open **Recent update → Last update summary**. The replay
   creates zero new contacts and zero new links.

### Using the desktop app

- Use **Back** and **Forward** to revisit pages. You can also use
  **Alt+Left** and **Alt+Right**, or the mouse’s side buttons on Windows.
- Hover over clipped text to read it in full. Click **Got it** to dismiss
  a page hint. The app remembers which hints you dismissed.
- Use **Copy JSON** or **Download JSON** in data dialogs to keep a copy.
- The main window and guide remember their size and position. Other
  ContactSync dialogs remember where you closed them.

## Evaluation

In the app, click **Add files** in the sidebar, then **Run evaluation** in
the top button row. In the **Evaluation results** window, open **Matching
baselines** and select a matcher to see the individual record pairs.

To run the evaluation from a terminal:

```powershell
python -m eval.evaluation
python -m unittest eval.test_match eval.test_normalize eval.test_links
```

Evaluation runs against fictional data in temporary databases. It leaves the
working database untouched.

| Check | Result |
| --- | --- |
| Main evaluation | 16 of 16 cases passed |
| Initial holdout | 4 of 5 passed. All 5 passed after fixing the missed review. |
| Separate testbench | 20 of 20 passed |
| Sync checks | 13 of 13 passed |
| Run 2 | 6 new or changed rows, 26 unchanged rows, 3 new links |
| Run 2 replay | 0 new or changed rows, 0 new contacts, 0 new links |

The sync checks also cover a fresh Run 2 import, shuffled row order,
missing and returning records, contact ID stability, and agreement between a
preview and an applied run. The automated tests include rollback after a
simulated checkpoint failure.

### Matching baselines

These counts compare automatic cross-CRM links with the **synthetic Run 2**
ground truth. All three missed automatic links from ContactSync were still
waiting for a reviewer.

| Matcher | Wrong merges | Missed automatic links |
| --- | ---: | ---: |
| ContactSync | 0 | 3 |
| Email only | 2 | 4 |
| Name only | 1 | 4 |

![Matching baselines showing wrong merge and missed link counts for all three matchers, with the exact Email only record pairs listed below](docs/screenshots/matching-baselines.png)

## Data and design

The main fixtures cover **10 fictional customer accounts** and **32 distinct
CRM records** across two full exports. The records include nicknames, typos,
duplicates, missing fields, shared inboxes, and conflicting details. Ten
[fictional opportunities](data/opportunities.csv) give those accounts sales
context. See [data notes](data/DATA_NOTES.md) for the fixture format and how
to add a case.

### Test with newly generated data

From the repository root, run:

```powershell
python -m data.generate_test_dataset --people 50 --seed 42
```

Change `--people` to set how many fictional people to generate. Change
`--seed` to get a different dataset, or reuse the same count and seed to
reproduce the exports. To enter the number interactively, run
`python -m data.generate_test_dataset` without arguments. The generated
`test_report.json` compares the saved links with the expected fictional matches.

1. In **Add files**, choose the two contact CSVs from the printed **Export folder**.
2. To test a **first import**, click **Create new database** and choose a
   filename that does not exist. Click **Preview**, then **Apply these changes**
   to create the database and save the results.
3. To test a **replay**, click **Use existing database** and select either the
   database you just created or the generator’s printed **Link database**.
   The generator already ran its first sync. Keep the same CSVs, click
   **Run sync**, and check **Recent update → Last update summary**.

### How sync works

The Tkinter desktop app and CLI share one Python sync engine. CSV adapters map
the exports into a common contact model while keeping original source values.
The matching engine uses email, phone, name, and employer as evidence, then
field policies decide which details to keep or send for review. SQLite stores
stable contact IDs, review decisions, the audit history, and sync checkpoints.

The app compares row contents across full exports and reuses matching
evidence where it still applies. A row missing from one export retains its
saved link so it can return under the same contact ID. Links, decisions, and
checkpoints commit together. Preview runs against a temporary copy.

Edit [field policies](eval/field_policy.json) to require review, suggest the
newest usable value, or select it automatically for a field. Opt-out always
takes precedence. [Matching vocabulary](eval/matching_rules.json) contains
nicknames, title variants, and shared inbox patterns.

### Assumptions and trade-offs

| Decision | Assumption and trade-off |
| --- | --- |
| Full CSV snapshots | Each CRM supplies a stable record ID. A missing row may be temporary, so its saved link is retained. |
| Rule-based matching | Confidence labels describe the strength of matching rules. Sending weak or conflicting evidence to review reduces the risk of incorrect merges and leaves some true matches for a reviewer. |
| Field-level review | Two sources can each hold valid details. The app fills blanks and handles equivalent spellings automatically, while conflicting values can need a person to decide. |
| Local SQLite and preview | A local database keeps setup simple and supports transactional saves. Preview runs on a temporary copy, which adds work before applying changes. |

### Scope and limitations

ContactSync imports the two supported contact CSV formats and writes locally.
The synthetic results cover the cases in this repo. Production accuracy and
performance on large exports need broader tests.

With more time, I’d test larger datasets and measure review workload before
adding live CRM connectors, scheduled sync, and write-back with conflict
handling. Company and opportunity sync would be a separate extension.

## AI usage

I used OpenAI Codex and Claude throughout the project to help build the matching
engine, develop the desktop GUI, and refine workflows such as previewing changes,
reviewing uncertain matches, and replaying imports. I also used them to brainstorm
edge cases, write regression tests, and make small usability improvements as I
tested the app.

One issue I caught during testing was that the engine allowed only one record
per CRM for each person. That prevented me from grouping all three of Hannah
Brooks’s records. I used AI assistance to update the review workflow so I could
confirm that multiple records from the same CRM belonged to one person. A
regression test verifies that the grouping and contact ID stay the same when
the files are imported again.
