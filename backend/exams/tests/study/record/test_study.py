from django.test import SimpleTestCase
from rest_framework.exceptions import ValidationError

from exams.store.records import Study
from exams.study.record import memory


def fresh():
    return Study(user="u", exam="demo")


class OutcomeAndBoxTests(SimpleTestCase):
    def test_outcome_is_good_partial_or_wrong(self):
        self.assertEqual([memory.outcome_of(1, 1), memory.outcome_of(2, 3), memory.outcome_of(0, 2)], [0, 1, 2])

    def test_right_moves_up_wrong_goes_to_one_and_a_new_question_starts_in_box_one(self):
        self.assertEqual([memory.box_after(box, memory.GOOD) for box in range(6)], [2, 2, 3, 4, 5, 5])
        self.assertEqual([memory.box_after(box, memory.WRONG) for box in range(6)], [1] * 6)
        self.assertEqual([memory.box_after(box, memory.PARTIAL) for box in range(6)], [1, 1, 2, 3, 4, 5])

    def test_results_are_counted_per_mode_and_move_the_shared_box(self):
        saved = fresh()
        memory.record(saved, "practice", 1, memory.GOOD)
        memory.record(saved, "cards", 1, memory.GOOD)
        memory.record(saved, "exam", 1, memory.WRONG)
        entry = saved.questions["1"]
        self.assertEqual(
            (entry["practice"], entry["cards"], entry["exam"], entry["box"]), ([1, 0, 0], [1, 0, 0], [0, 0, 1], 1)
        )

    def test_a_correction_replaces_the_last_result(self):
        saved = fresh()
        memory.record(saved, "cards", 1, memory.GOOD)
        memory.record(saved, "cards", 1, memory.GOOD)
        memory.record(saved, "cards", 1, memory.WRONG, replace_last=True)
        entry = saved.questions["1"]
        self.assertEqual((entry["cards"], entry["box"]), ([1, 0, 1], 1))


class DeleteResultsTests(SimpleTestCase):
    def setUp(self):
        self.saved = fresh()
        memory.record(self.saved, "practice", 1, memory.GOOD)
        memory.record(self.saved, "cards", 1, memory.WRONG)
        memory.record(self.saved, "cards", 2, memory.GOOD)

    def test_one_question_with_every_mode_loses_its_box_too(self):
        memory.delete_results(self.saved, 1)
        self.assertEqual(list(self.saved.questions), ["2"])

    def test_one_mode_keeps_the_others(self):
        memory.delete_results(self.saved, mode="cards")
        self.assertEqual(list(self.saved.questions), ["1"])
        self.assertNotIn("cards", self.saved.questions["1"])
        self.assertEqual(self.saved.questions["1"]["practice"], [1, 0, 0])

    def test_all_questions_all_modes(self):
        memory.delete_results(self.saved)
        self.assertEqual(self.saved.questions, {})


class TagTests(SimpleTestCase):
    def test_tags_are_stored_as_typed_without_the_spaces_around_them(self):
        saved = fresh()
        memory.set_tags(saved, 1, ["Networking", " vnet  basics "])
        memory.set_tags(saved, 2, ["Networking", "vnet  basics", "vnet-basics"], marked=True)
        self.assertEqual(saved.tags, {"Networking": [1, 2], "vnet  basics": [1, 2], "vnet-basics": [2]})
        self.assertEqual(saved.marked, [2])
        memory.set_tags(saved, 1, [], marked=False)
        self.assertEqual(saved.tags, {"Networking": [2], "vnet  basics": [2], "vnet-basics": [2]})

    def test_the_mark_is_left_alone_when_not_sent(self):
        saved = fresh()
        memory.set_tags(saved, 1, [], marked=True)
        memory.set_tags(saved, 1, ["a"])
        self.assertEqual(saved.marked, [1])

    def test_limits_and_bad_names_are_refused(self):
        saved = fresh()
        with self.assertRaises(ValidationError):
            memory.set_tags(saved, 1, ["   "])
        with self.assertRaises(ValidationError):
            memory.set_tags(saved, 1, ["x" * (memory.MAX_TAG_LENGTH + 1)])
        with self.assertRaises(ValidationError):
            memory.set_tags(saved, 1, [f"t{index}" for index in range(memory.MAX_TAGS_PER_QUESTION + 1)])
        for index in range(memory.MAX_TAGS_PER_EXAM):
            memory.set_tags(saved, index + 1, [f"tag{index}"])
        with self.assertRaises(ValidationError):
            memory.set_tags(saved, 999, ["one too many"])

    def test_rename_merges_and_delete_removes(self):
        saved = fresh()
        memory.set_tags(saved, 1, ["a"])
        memory.set_tags(saved, 2, ["b"])
        memory.rename_tag(saved, "a", "b")
        self.assertEqual(saved.tags, {"b": [1, 2]})
        memory.rename_tag(saved, "b", " My Tag_1 ")
        self.assertEqual(saved.tags, {"My Tag_1": [1, 2]})
        with self.assertRaises(ValidationError):
            memory.delete_tag(saved, "my tag_1")
        memory.delete_tag(saved, "My Tag_1")
        self.assertEqual(saved.tags, {})
        with self.assertRaises(ValidationError):
            memory.delete_tag(saved, "My Tag_1")

    def test_tags_are_kept_as_typed_and_differ_by_case(self):
        saved = fresh()
        memory.set_tags(saved, 1, ["VNet", " vnet ", "my_tag"])
        self.assertEqual(saved.tags, {"VNet": [1], "vnet": [1], "my_tag": [1]})
        with self.assertRaises(ValidationError):
            memory.set_tags(saved, 1, ["   "])

    def test_the_payload_lists_boxes_marks_tags_stats_and_totals(self):
        saved = fresh()
        memory.record(saved, "cards", 1, memory.GOOD)
        memory.record(saved, "practice", 2, memory.WRONG)
        memory.set_tags(saved, 1, ["a"], marked=True)
        data = memory.payload(saved)
        self.assertEqual(data["boxes"], {"1": 2, "2": 1})
        self.assertEqual((data["marked"], data["tags"]), ([1], {"a": [1]}))
        self.assertEqual(data["stats"], {"1": {"cards": [1, 0, 0]}, "2": {"practice": [0, 0, 1]}})
        self.assertEqual(data["totals"], {"practice": [0, 0, 1], "exam": [0, 0, 0], "cards": [1, 0, 0]})
