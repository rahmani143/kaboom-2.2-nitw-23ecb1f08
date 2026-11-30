import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from .links import IdentityReview, IdentitySplit, sync_links
from .preview import preview_sync
from .records import load_run


class TestContactLinks(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.database = Path(directory) / "links.sqlite3"
        data = Path(__file__).resolve().parents[1] / "data"
        salesforce, hubspot = load_run(data)
        self.sf = salesforce[0]
        self.hs = hubspot[0]

    def test_pair_keeps_contact_after_identity_fields_change(self):
        initial = sync_links(self.database, [self.sf], [self.hs])
        self.assertEqual(initial.links[self.sf.uid], initial.links[self.hs.uid])
        self.assertEqual((initial.created_contacts, initial.created_links), (1, 2))

        changed = replace(self.hs, email="new-address@new-employer.example",
                          phone="", company="New Employer")
        replay = sync_links(self.database, [self.sf], [changed])
        self.assertEqual(replay.links, initial.links)
        self.assertEqual((replay.created_contacts, replay.created_links), (0, 0))

    def test_new_partner_inherits_existing_contact_id(self):
        initial = sync_links(self.database, [self.sf], [])
        updated = sync_links(self.database, [self.sf], [self.hs])
        self.assertEqual(updated.links[self.hs.uid], initial.links[self.sf.uid])
        self.assertEqual((updated.created_contacts, updated.created_links), (0, 1))

    def test_match_between_saved_contacts_requires_review(self):
        sf_only = sync_links(self.database, [self.sf], [])
        hs_only = sync_links(self.database, [], [self.hs])
        updated = sync_links(self.database, [self.sf], [self.hs])
        self.assertEqual(updated.links, sf_only.links | hs_only.links)
        self.assertEqual([item.rule for item in updated.reviews], ["saved_link_conflict"])

    def test_review_pair_gets_no_new_links(self):
        uncertain = replace(self.hs, email="", phone="")
        result = sync_links(self.database, [self.sf], [uncertain])
        self.assertEqual(result.links, {})
        self.assertEqual([item.rule for item in result.reviews], ["name_company_only"])

    def test_saved_partner_blocks_replacement_when_absent_from_export(self):
        initial = sync_links(self.database, [self.sf], [self.hs])
        rival = replace(self.hs, uid="hs:new")
        result = sync_links(self.database, [self.sf], [rival])
        self.assertEqual(result.links, {self.sf.uid: initial.links[self.sf.uid]})
        self.assertEqual([item.rule for item in result.reviews], ["saved_link_conflict"])

    def test_same_person_review_joins_existing_singletons(self):
        sync_links(self.database, [self.sf], [])
        sync_links(self.database, [], [self.hs])
        decision = IdentityReview(self.sf.uid, self.hs.uid, True)
        result = sync_links(self.database, [self.sf], [self.hs], decision)
        replay = sync_links(self.database, [self.sf], [self.hs])
        self.assertEqual(result.links[self.sf.uid], result.links[self.hs.uid])
        self.assertEqual(replay.links, result.links)
        self.assertEqual(replay.reviews, [])

    def test_different_people_review_survives_stronger_match_evidence(self):
        uncertain = replace(self.hs, email="", phone="")
        decision = IdentityReview(self.sf.uid, self.hs.uid, False)
        result = sync_links(self.database, [self.sf], [uncertain], decision)
        replay = sync_links(self.database, [self.sf], [self.hs])
        self.assertNotEqual(result.links[self.sf.uid], result.links[self.hs.uid])
        self.assertEqual(replay.links, result.links)
        self.assertEqual(replay.reviews, [])

    def test_review_can_add_a_second_salesforce_record_to_hannah(self):
        data = Path(__file__).resolve().parents[1] / "data"
        salesforce, hubspot = load_run(data)
        salesforce = [record for record in salesforce if record.last == "Brooks"]
        hubspot = [record for record in hubspot if record.last == "Brooks"]
        first, duplicate = salesforce
        partner = hubspot[0]
        before = sync_links(self.database, salesforce, hubspot,
                            IdentityReview(first.uid, partner.uid, True))
        self.assertNotIn(duplicate.uid, before.links)
        result = sync_links(self.database, salesforce, hubspot,
                            IdentityReview(duplicate.uid, partner.uid, True))
        self.assertEqual(set(result.links.values()), {before.links[partner.uid]})
        self.assertEqual(len(result.links), 3)
        self.assertEqual(sync_links(self.database, salesforce, hubspot).reviews, [])

    def test_checkpoint_reuses_evidence_but_detects_same_timestamp_edit(self):
        sync_links(self.database, [self.sf], [self.hs])
        replay = sync_links(self.database, [self.sf], [self.hs])
        self.assertEqual((replay.changed_rows, replay.unchanged_rows, replay.reused_pairs), (0, 2, 1))
        changed = replace(self.hs, title="Chief Information Officer")
        update = sync_links(self.database, [self.sf], [changed])
        self.assertEqual((update.changed_rows, update.reused_pairs, update.created_links), (1, 0, 0))
        self.assertEqual(update.links, replay.links)

    def test_checkpoint_failure_rolls_back_links(self):
        with patch("eval.links.save_checkpoint", side_effect=RuntimeError("checkpoint failed")):
            with self.assertRaisesRegex(RuntimeError, "checkpoint failed"):
                sync_links(self.database, [self.sf], [self.hs])
        retry = sync_links(self.database, [self.sf], [self.hs])
        self.assertEqual((retry.changed_rows, retry.created_contacts, retry.created_links), (2, 1, 2))

    def test_preview_leaves_saved_database_untouched(self):
        sync_links(self.database, [self.sf], [])
        original = self.database.read_bytes()
        summary, rows = preview_sync(self.database, [self.sf], [self.hs])
        self.assertEqual(summary["New links"], 1)
        self.assertTrue(any(action == "Add link" and uid == self.hs.uid for action, _, uid, _ in rows))
        self.assertEqual(self.database.read_bytes(), original)
        actual = sync_links(self.database, [self.sf], [self.hs])
        self.assertEqual(actual.summary(), summary)

    def test_split_reverses_manual_link_and_prevents_replay_from_rejoining(self):
        joined = sync_links(self.database, [self.sf], [self.hs],
                            IdentityReview(self.sf.uid, self.hs.uid, True))
        old_id = joined.links[self.sf.uid]
        split = sync_links(self.database, [self.sf], [self.hs],
                           split=IdentitySplit(old_id, self.hs.uid))
        self.assertEqual(split.links[self.sf.uid], old_id)
        self.assertNotEqual(split.links[self.hs.uid], old_id)
        self.assertEqual(split.log_entries[0]["status"], "split")
        self.assertEqual(sync_links(self.database, [self.sf], [self.hs]).links, split.links)
