import tempfile
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase, override_settings

from exams.ai import llm
from exams.imports.evaluation import gold, pages, runs, score
from exams.tests.pdf_samples import item, make_pdf


def labelled(number, stem, answer="B", share=None, **fields):
    base = {
        "number": number,
        "stem": stem,
        "options": [{"label": "A", "text": "one"}, {"label": "B", "text": "two"}],
        "answer_site": answer,
        "answer_community": "",
        "community_share": share,
        "explanation": "",
        "question_type": "multiple_choice",
    }
    return {**base, **fields}


class GoldTest(SimpleTestCase):
    def test_a_field_counts_only_where_the_labellers_agree(self):
        first = {"questions": [labelled(1, "What is X?"), labelled(2, "Pick one", answer="A")]}
        second = {"questions": [labelled(1, "What is X?"), labelled(2, "Pick one", answer="C"), labelled(3, "Extra")]}
        both, single = gold.merge(first, second)
        self.assertEqual(both[1]["disputed"], [])
        self.assertEqual(both[2]["disputed"], ["answer_site"])
        self.assertEqual(single, [3])
        self.assertEqual(gold.agreement(both)["answer_site"], 0.5)

    def test_answers_are_compared_as_letters_or_text(self):
        self.assertEqual(gold.letters("Correct Answer: AC"), "AC")
        self.assertEqual(gold.letters("Box 1: Create"), "box 1: create")

    def test_the_vote_share_has_a_tolerance(self):
        a, b = labelled(1, "x", share=0.62), labelled(1, "x", share=0.65)
        self.assertTrue(gold.FIELDS["community_share"](a, b))
        self.assertFalse(gold.FIELDS["community_share"](a, labelled(1, "x", share=0.9)))


class ScoreTest(SimpleTestCase):
    def test_found_missing_and_spurious_questions(self):
        both, single = gold.merge(
            {"questions": [labelled(1, "What is X?"), labelled(2, "Second?"), labelled(9, "Cut", edge=True)]},
            {"questions": [labelled(1, "What is X?"), labelled(2, "Second?"), labelled(9, "Cut", edge=True)]},
        )
        predicted = [item(number=1, stem="What is X?", options=labelled(1, "")["options"], answer_site="B"), item(number=7, stem="Ghost")]
        result = score.score_read(both, single, predicted)
        self.assertEqual((result["gold"], result["found"], result["predicted"]), (2, 1, 2))
        self.assertEqual(result["answer_site"], 1.0)

    def test_a_question_only_one_labeller_found_is_not_a_false_positive(self):
        both, single = gold.merge({"questions": [labelled(1, "A?"), labelled(2, "B?")]}, {"questions": [labelled(1, "A?")]})
        result = score.score_read(both, single, [item(number=1, stem="A?"), item(number=2, stem="B?")])
        self.assertEqual(result["predicted"], result["found"])


class RunsTest(SimpleTestCase):
    def test_the_model_is_switched_per_run_and_failures_are_counted(self):
        seen = []

        def handler(system, parts, schema):
            seen.append(llm.connection.deployment_for("pdf"))
            if any(part.get("text") == "--- page 7 ---" for part in parts):
                raise llm.LlmError("The answer was cut off; use fewer pages per window.")
            return {"items": [item(number=1, stem="Q")]}

        data = make_pdf(["Question text of this page of the dump " * 3] * 9)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "x.pdf"
            path.write_bytes(data)
            rendered = pages.render(str(path), directory, 2, 8)
        self.assertEqual(rendered.count, 7)
        with (
            override_settings(MODEL_PDF_ENDPOINT="fake"),
            mock.patch.object(llm, "FAKE_HANDLER", handler),
            mock.patch.object(llm.connection, "for_use", return_value=llm.connection.Connection("fake", "", "openai", "key")),
        ):
            read = runs.read_windows(rendered, "model-x", 4, 1)
        self.assertEqual(set(seen), {"model-x"})
        total = runs.totals(read)
        self.assertEqual(total["windows"], 2)
        self.assertEqual(total["cut_off"], 1)


class ReportTest(SimpleTestCase):
    def test_a_difference_inside_the_band_is_no_difference(self):
        from exams.imports.evaluation import report, tracking

        self.assertEqual([report.verdict(0.05), report.verdict(-0.06), report.verdict(0.2), report.verdict(None)], [0, -1, 1, 0])
        self.assertEqual(tracking.flat({"a": 1, "b": {"c": 0.5, "d": "x"}, "e": True}), {"a": 1.0, "b.c": 0.5})

    def test_flips_count_questions_that_change_between_repeats(self):
        from exams.imports.evaluation import report

        first = [item(number=1, stem="Same", answer_site="A"), item(number=2, stem="Other", answer_site="B")]
        second = [item(number=1, stem="Same", answer_site="A"), item(number=2, stem="Other", answer_site="C")]
        self.assertEqual(report.flips([first, second]), 0.5)
        self.assertIsNone(report.flips([first]))
