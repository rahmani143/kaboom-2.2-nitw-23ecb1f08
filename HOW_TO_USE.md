# How to use ContactSync

Open the app with `python -m eval.gui`. Use **How to use** in the sidebar
to follow the walkthrough at your own pace. Press **Next** to advance, use
**Back** to revisit a step, or open the page from that step.
You can leave the guide open while you try the steps in the main window.
It remembers its size and position when you reopen it.
Other ContactSync dialogs remember where you last closed them.
Use **Back** and **Forward** at the top left to revisit pages. The keyboard
shortcuts are **Alt+Left** and **Alt+Right**.
On Windows, you can also use your mouse's Back and Forward buttons.

**Get started** tracks all five steps below. Click a step on Home to go
there, or use **Continue** from another page to follow the next unfinished
step. The open walkthrough shows your progress as you work. Click **Got it**
to hide a page hint. ContactSync remembers which hints you dismiss.
The **Get started** checklist stays visible after you finish and starts
unticked the next time you launch the app.

1. **Add files.** Select the demo CSVs in **CRM file 1** and **CRM file 2** in either order.
   Use **+** to add more CSVs, such as parts of the same export. **Preview**
   requires both starting rows and at least one file from each supported CRM.
2. **Preview.** Look at what will change. Select **Apply these changes** to
   save to the local database or **Cancel** to leave it untouched.
3. **Review.** In **Needs your check**, use **Identity check** to resolve
   uncertain matches and **Detail finalization** to choose conflicting values. Click **Open**
   on a card. You can also focus the button and press Enter.
4. **Open Updated list.** Select a person and tick the Salesforce, HubSpot, or
   Proposed values pane to compare records. Right-click for field review
   or to split an incorrect link.
5. **See the outcome.** Choose **Recent update** for the reasons behind
   decisions. Use **Last update summary** to show the counts on that page.

Hover over clipped text to read the full value. In data dialogs, use
**Copy JSON** or **Download JSON** to keep a copy of what you see.

## Generate a new test database

From the repository root, run `python -m data.generate_test_dataset` and
enter how many fictional people to generate. You can also run
`python -m data.generate_test_dataset --people 50 --seed 42`.

Each run prints a new export folder and database path. In **Add files**,
choose the two CSVs from that folder and use **Create new database** or **Use existing database**
to select the printed database path, then click
**Run sync** to see the contacts and pending checks. The generator already
ran the first sync, so this run is a replay. To watch a first import in the
GUI, keep the generated export folder and choose another database filename.

`test_report.json` compares the saved links with the fictional ground
truth. Reuse the same person count and seed to reproduce a case.
