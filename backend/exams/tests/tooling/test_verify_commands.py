import json
from io import StringIO

from django.core.management import CommandError, call_command

from exams.questions import verification
from exams.store import checks, lifecycle
from exams.store.clients import queue
from exams.tests.support import StorageTestCase


def run(*args):
    out = StringIO()
    call_command(*args, stdout=out)
    return out.getvalue()


class VerifyCommandTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.add_exam("dp-700", areas=["Ingest"])
        for number in range(1, 6):
            self.add_question("dp-700", number)

    def messages(self):
        return [json.loads(m.content) for m in queue("verify-requests").receive(max_messages=10)]

    def test_verify_questions_queues_one_message_with_the_pending_numbers(self):
        run("verify_questions", "dp-700", "--limit", "3")
        self.assertEqual(self.messages(), [{"exam": "dp-700", "numbers": [1, 2, 3]}])

    def test_chosen_numbers_are_queued_even_when_they_have_a_check(self):
        verification.save_result(self.question(2), {"verdict": "ok"}, run_id="r", model="m", seconds=1)
        run("verify_questions", "dp-700", "--number", "2", "--number", "4")
        self.assertEqual(self.messages(), [{"exam": "dp-700", "numbers": [2, 4]}])

    def test_a_number_that_is_not_in_the_exam_is_refused(self):
        with self.assertRaises(CommandError):
            run("verify_questions", "dp-700", "--number", "99")

    def test_an_exam_without_pending_questions_queues_nothing(self):
        for question in range(1, 6):
            verification.save_result(
                self.question(question), {"verdict": "ok", "sources": [{"url": "u"}]}, run_id="r", model="m", seconds=1
            )
        self.assertIn("nothing to check", run("verify_questions", "dp-700"))
        self.assertEqual(self.messages(), [])

    def question(self, number):
        from exams.store import questions

        return questions.get_question("dp-700", number)

    def test_the_report_counts_verdicts_and_lists_the_answer_differences(self):
        sources = [{"url": "https://learn.microsoft.com/x", "title": "t", "quote": "q"}]
        verification.save_result(self.question(1), {"verdict": "ok"}, run_id="r", model="m", seconds=2)
        verification.save_result(
            self.question(2),
            {"verdict": "answer_differs", "sources": sources, "proposed_answer": "b"},
            run_id="r",
            model="m",
            seconds=4,
        )
        report = run("verify_report", "dp-700")
        self.assertIn("checked 2", report)
        self.assertIn("ok 1", report)
        self.assertIn("answer_differs 1", report)
        self.assertIn("#2", report)
        self.assertIn("3.0 s", report)

    def test_deleting_an_exam_removes_its_checks(self):
        verification.save_result(self.question(1), {"verdict": "ok"}, run_id="r", model="m", seconds=1)
        lifecycle.delete_exam("dp-700")
        self.assertEqual(checks.list_checks("dp-700"), [])
