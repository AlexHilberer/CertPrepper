from exams.store import lifecycle, notes
from exams.tests.support import StorageTestCase

URL = "/api/exams/demo-100/study/notes/"


class NoteTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.import_fixtures()
        self.user = self.make_user("tester")
        self.login(self.user)

    def save(self, number, text):
        return self.client.put(f"{URL}{number}/", {"text": text}, content_type="application/json")

    def test_a_note_is_saved_read_listed_and_removed_by_an_empty_text(self):
        self.assertEqual(self.save(2, "**remember** this").json(), {"text": "**remember** this"})
        self.save(1, "first")
        self.assertEqual(self.client.get(f"{URL}2/").json(), {"text": "**remember** this"})
        self.assertEqual(self.client.get(URL).json(), {"numbers": [1, 2]})
        self.assertEqual(self.save(2, "  ").json(), {"text": ""})
        self.assertEqual(self.client.get(URL).json(), {"numbers": [1]})
        self.assertEqual(self.client.get(f"{URL}2/").json(), {"text": ""})

    def test_it_is_private_to_the_person(self):
        self.save(1, "mine")
        self.login(self.make_user("other"))
        self.assertEqual(self.client.get(f"{URL}1/").json(), {"text": ""})
        self.assertEqual(self.client.get(URL).json(), {"numbers": []})

    def test_bad_requests_are_refused(self):
        self.assertEqual(self.save(9999, "x").status_code, 404)
        self.assertEqual(self.save(1, "x" * 5001).status_code, 400)
        self.assertEqual(
            self.client.put(f"{URL}1/", {"text": 5}, content_type="application/json").status_code, 400
        )

    def test_purging_a_question_and_deleting_the_exam_remove_the_notes(self):
        self.save(1, "a")
        self.save(2, "b")
        notes.forget_question("demo-100", 1)
        self.assertEqual(notes.numbers_of_exam(self.user.id, "demo-100"), [2])
        lifecycle.delete_exam("demo-100")
        self.assertEqual(notes.numbers_of_exam(self.user.id, "demo-100"), [])
