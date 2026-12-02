import random
from collections import Counter

from django.test import SimpleTestCase

from exams.study.exam import exam_mode


def row(number, area=1, kind="", panel="", status="Verified", created_by=""):
    return {
        "number": number,
        "area_id": area,
        "panel_kind": kind,
        "panel_id": panel,
        "status": status,
        "created_by": created_by,
    }


def plain(count, area=1, start=1):
    return [row(start + index, area) for index in range(count)]


class ComposeExamTests(SimpleTestCase):
    def build(self, rows, count, weights=None, seed=1):
        return exam_mode.build_exam(rows, count, weights, random.Random(seed))

    def areas_of(self, rows, numbers):
        by_number = {item["number"]: item["area_id"] for item in rows}
        return Counter(by_number[number] for number in numbers)

    def test_the_total_is_exact_and_questions_are_unique(self):
        numbers, groups = self.build(plain(40), 25)
        self.assertEqual((len(numbers), len(set(numbers)), groups), (25, 25, {"case_study": 0, "scenario": 0}))

    def test_areas_share_the_questions_equally_by_default(self):
        rows = plain(30, 1) + plain(30, 2, start=100) + plain(30, 3, start=200)
        numbers, _ = self.build(rows, 30)
        self.assertEqual(self.areas_of(rows, numbers), {1: 10, 2: 10, 3: 10})

    def test_a_wished_distribution_is_followed(self):
        rows = plain(30, 1) + plain(30, 2, start=100)
        numbers, _ = self.build(rows, 20, {1: 3, 2: 1})
        self.assertEqual(self.areas_of(rows, numbers), {1: 15, 2: 5})

    def test_an_area_that_runs_out_hands_its_share_on(self):
        rows = plain(30, 1) + plain(2, 2, start=100)
        numbers, _ = self.build(rows, 10)
        self.assertEqual(self.areas_of(rows, numbers), {1: 8, 2: 2})

    def test_unwished_areas_fill_up_when_the_wished_ones_are_too_small(self):
        rows = plain(4, 1) + plain(30, 2, start=100)
        numbers, _ = self.build(rows, 10, {1: 1})
        self.assertEqual((len(numbers), self.areas_of(rows, numbers)), (10, {1: 4, 2: 6}))

    def test_the_case_study_comes_first_and_the_scenario_last(self):
        rows = (
            plain(40)
            + [row(100 + i, kind="case_study", panel="cs1") for i in range(8)]
            + [row(200 + i, kind="scenario", panel="sc1") for i in range(4)]
        )
        numbers, groups = self.build(rows, 20)
        self.assertEqual(groups, {"case_study": 5, "scenario": 4})
        self.assertTrue(all(100 <= number < 108 for number in numbers[:5]))
        self.assertEqual(numbers[-4:], [200, 201, 202, 203])
        self.assertEqual(len(numbers), 20)
        self.assertFalse(any(100 <= number < 300 for number in numbers[5:-4]))

    def test_a_small_case_study_gives_all_its_questions_and_a_scenario_that_does_not_fit_is_dropped(self):
        rows = (
            plain(10)
            + [row(100, kind="case_study", panel="cs1"), row(101, kind="case_study", panel="cs1")]
            + [row(200 + i, kind="scenario", panel="sc1") for i in range(6)]
        )
        numbers, groups = self.build(rows, 6)
        self.assertEqual((groups, numbers[:2], len(numbers)), ({"case_study": 2, "scenario": 0}, [100, 101], 6))

    def test_exams_without_panels_have_no_groups_and_other_panels_fill_up_only_when_needed(self):
        rows = plain(3) + [row(100 + i, kind="scenario", panel=f"sc{i // 2}") for i in range(6)]
        numbers, groups = self.build(rows, 7)
        self.assertEqual(len(numbers), 7)
        self.assertEqual(groups["scenario"], 2)

    def test_unverified_questions_are_never_used(self):
        rows = plain(5) + [row(50 + i, status="Unverified") for i in range(20)]
        numbers, _ = self.build(rows, 30)
        self.assertEqual(sorted(numbers), [1, 2, 3, 4, 5])

    def test_only_the_unverified_questions_of_the_asker_are_used(self):
        rows = plain(5) + [row(50 + i, status="Unverified", created_by="me" if i < 3 else "you") for i in range(20)]
        numbers, _ = exam_mode.build_exam(rows, 25, None, random.Random(1), own="me")
        self.assertEqual(sorted(numbers), [1, 2, 3, 4, 5, 50, 51, 52])

    def test_favoured_questions_are_picked_more_often(self):
        rows = plain(40)
        favour = {number: 8 for number in range(1, 6)}
        picked = Counter()
        for seed in range(200):
            numbers, _ = exam_mode.build_exam(rows, 5, None, random.Random(seed), favour=favour)
            picked.update(number for number in numbers if number <= 5)
        self.assertGreater(picked.total() / 200, 2.0)  # 0.6 without a favour

    def test_the_same_seed_gives_the_same_exam(self):
        rows = plain(50)
        self.assertEqual(self.build(rows, 20, seed=7), self.build(rows, 20, seed=7))
        self.assertNotEqual(self.build(rows, 20, seed=7)[0], self.build(rows, 20, seed=8)[0])


class PassMarkTests(SimpleTestCase):
    def test_seventy_percent_of_the_total_passes(self):
        self.assertTrue(exam_mode.is_passed(7, 10))
        self.assertFalse(exam_mode.is_passed(69, 100))
        self.assertTrue(exam_mode.is_passed(70, 100))
        self.assertFalse(exam_mode.is_passed(0, 0))
