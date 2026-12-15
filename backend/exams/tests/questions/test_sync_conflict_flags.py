from exams.questions import flags
from exams.store import flags as flag_store
from exams.store import questions
from exams.tests.support import StorageTestCase, json_post

PROPOSAL = {"stem": "Which service stores blobs?", "answer_text": "B"}


class SyncConflictFlagTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.import_fixtures()
        self.keeper = self.make_user("keeper", "maintainer", maintained=["demo-100"])
        self.reader = self.make_user("reader")
        self.question = questions.get_question("demo-100", 2)

    def conflict(self, proposal=None):
        return flags.create_sync_conflict(self.question, proposal or PROPOSAL, "azure, 2026-12-01T10:00:00+00:00")

    def resolve(self, flag, **body):
        self.as_user(self.keeper)
        return json_post(self.client, f"/api/flags/demo-100/{flag_store.public_id(flag)}/resolve/", body)

    def test_the_system_creates_one_open_flag_per_proposal(self):
        first, again = self.conflict(), self.conflict()
        self.assertEqual((first.kind, first.status, first.user, first.messages), ("sync_conflict", "open", "sync", []))
        self.assertEqual(first.proposal["fields"], PROPOSAL)
        self.assertEqual(len(flag_store.list_open("demo-100", 2)), 1)
        self.assertEqual(first.id, again.id)

    def test_an_answered_conflict_is_not_opened_again(self):
        flag = self.conflict()
        self.resolve(flag, decision="deny", note="The current text is right.")
        self.conflict()
        self.assertEqual(flag_store.list_open("demo-100", 2), [])

    def test_users_cannot_raise_the_kind(self):
        self.as_user(self.reader)
        body = {"kind": "sync_conflict", "reason": "Some reason that is long enough."}
        self.assertEqual(json_post(self.client, "/api/questions/demo-100.2/flags/", body).status_code, 400)

    def test_accepting_applies_the_proposal_to_the_question(self):
        flag = self.conflict()
        response = self.resolve(flag, decision="accept")
        stored = questions.get_question("demo-100", 2)
        self.assertEqual(
            (response.status_code, stored.stem, stored.answer_text, stored.updated_by),
            (200, PROPOSAL["stem"], "B", "keeper"),
        )
        self.assertEqual(flag_store.get_flag("demo-100", flag_store.public_id(flag)).status, "accepted")

    def test_denying_keeps_the_question_and_needs_a_note(self):
        flag = self.conflict()
        self.assertEqual(self.resolve(flag, decision="deny").status_code, 400)
        self.assertEqual(self.resolve(flag, decision="deny", note="The current text is right.").status_code, 200)
        self.assertNotEqual(questions.get_question("demo-100", 2).stem, PROPOSAL["stem"])

    def test_the_review_list_shows_the_proposal(self):
        flag = self.conflict()
        self.as_user(self.keeper)
        shown = self.client.get("/api/review/flags/?exam=demo-100").json()
        self.assertIn("sync_conflict", str(shown))
        self.assertIn(PROPOSAL["stem"], str(shown))
        self.assertEqual(flag.kind, "sync_conflict")
