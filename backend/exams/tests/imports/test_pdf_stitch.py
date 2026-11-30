from django.test import SimpleTestCase

from exams.imports.pdf.stitch import stitch
from exams.tests.pdf_samples import item


def option(label):
    return {"label": label, "text": f"option {label}"}


class StitchTests(SimpleTestCase):
    def test_the_overlap_copy_with_more_content_wins_and_order_is_kept(self):
        first = [
            item(number=1, stem="One"),
            item(number=2, stem="Two", completeness="cut_after", options=[option("A")]),
        ]
        second = [
            item(number=2, stem="Two", options=[option("A"), option("B")], answer_site="B"),
            item(number=3, stem="Three"),
        ]
        questions, _, loose = stitch([first, second])
        self.assertEqual([question["number"] for question in questions], [1, 2, 3])
        self.assertEqual((len(questions[1]["options"]), questions[1]["answer_site"], loose), (2, "B", []))

    def test_a_question_in_three_windows_is_kept_once_in_its_best_copy(self):
        cut = item(number=4, stem="Which?", completeness="cut_after", options=[option("A")])
        whole = item(number=4, stem="Which service?", options=[option("A"), option("B")], answer_site="B")
        questions, _, loose = stitch(
            [
                [item(number=3, stem="Three"), cut],
                [whole, item(number=5, stem="Five")],
                [
                    item(number=4, stem="Which service?", options=[option("A")], completeness="starts_before"),
                    item(number=5, stem="Five"),
                ],
            ]
        )
        self.assertEqual([question["number"] for question in questions], [3, 4, 5])
        self.assertEqual((len(questions[1]["options"]), questions[1]["answer_site"], loose), (2, "B", []))

    def test_a_fragment_without_a_number_is_joined_to_the_question_that_was_cut(self):
        first = [item(number=7, stem="Which two?", completeness="cut_after", options=[option("A"), option("B")])]
        second = [
            item(stem="more text", options=[option("C"), option("D")], answer_site="AC", completeness="starts_before"),
            item(number=8, stem="Next"),
        ]
        questions, _, loose = stitch([first, second])
        joined = questions[0]
        self.assertEqual(
            (len(joined["options"]), joined["answer_site"], joined["completeness"], loose), (4, "AC", "complete", [])
        )
        self.assertIn("more text", joined["stem"])

    def test_an_answer_seen_only_in_another_copy_fills_the_best_copy(self):
        whole = item(number=9, stem="Which service stores blobs?", options=[option("A"), option("B")], pages=[7])
        later = item(
            number=9,
            stem="Which",
            completeness="starts_before",
            options=[option("A")],
            answer_site="B",
            explanation="Blobs live in storage.",
            community_share=0.9,
            pages=[8],
        )
        questions, _, _ = stitch([[whole], [later]])
        self.assertEqual(
            (
                len(questions[0]["options"]),
                questions[0]["answer_site"],
                questions[0]["explanation"],
                questions[0]["community_share"],
                questions[0]["pages"],
            ),
            (2, "B", "Blobs live in storage.", 0.9, [7, 8]),
        )

    def test_an_answer_only_fragment_joins_a_complete_question_without_an_answer(self):
        first = [item(number=3, stem="Which service stores blobs?", options=[option("A"), option("B")], pages=[7])]
        second = [item(stem="Correct Answer: B", answer_site="B", answer_community="B", community_share=0.8, pages=[8])]
        questions, _, loose = stitch([first, second])
        self.assertEqual(
            (questions[0]["answer_site"], questions[0]["stem"], questions[0]["pages"], loose),
            ("B", "Which service stores blobs?", [7, 8], []),
        )

    def test_an_answer_only_fragment_does_not_replace_an_answer_already_read_and_stays_visible(self):
        first = [
            item(number=3, stem="Which service stores blobs?", options=[option("A"), option("B")], answer_site="A")
        ]
        second = [item(stem="Correct Answer: B", answer_site="B")]
        questions, _, loose = stitch([first, second])
        self.assertEqual((questions[0]["answer_site"], len(loose)), ("A", 1))

    def test_an_answer_only_fragment_with_no_question_before_it_is_not_attached(self):
        questions, _, loose = stitch([[item(stem="Correct Answer: B", answer_site="B")]])
        self.assertEqual((questions, len(loose)), ([], 1))

    def test_a_question_keeps_every_page_all_its_copies_were_seen_on(self):
        first = [item(number=7, stem="Which two?", completeness="cut_after", options=[option("A")], pages=[4])]
        second = [item(number=7, stem="Which two?", options=[option("A"), option("B")], pages=[4, 5])]
        questions, _, _ = stitch([first, second])
        self.assertEqual(questions[0]["pages"], [4, 5])

    def test_a_joined_fragment_adds_its_pages(self):
        first = [item(number=7, stem="Which two?", completeness="cut_after", options=[option("A")], pages=[4])]
        second = [item(stem="more", completeness="starts_before", options=[option("B")], pages=[5, 6])]
        questions, _, _ = stitch([first, second])
        self.assertEqual(questions[0]["pages"], [4, 5, 6])

    def test_figure_pages_count_and_items_without_pages_get_an_empty_list(self):
        figure = {"page": 9, "box": [0, 0, 1, 1], "role": "exhibit"}
        questions, _, _ = stitch([[item(number=1, stem="One", figures=[figure]), item(number=2, stem="Two")]])
        self.assertEqual([question["pages"] for question in questions], [[9], []])

    def test_a_fragment_with_nothing_to_join_is_returned_as_loose(self):
        _, _, loose = stitch([[item(stem="orphan", completeness="starts_before")]])
        self.assertEqual(len(loose), 1)

    def test_an_empty_fragment_is_dropped(self):
        self.assertEqual(stitch([[item(stem="  ", completeness="starts_before")]])[2], [])

    def test_running_text_after_a_case_study_continues_it(self):
        panel = item("panel", title="Litware, Inc.", stem="Litware has many offices.", question_type="case_study")
        rest = item(stem="The engineers want to debug the issue and find queries.", completeness="starts_before")
        _, panels, loose = stitch([[panel], [rest]])
        self.assertEqual(loose, [])
        self.assertIn("find queries", panels[0]["stem"])

    def test_a_fragment_that_asks_something_is_not_swallowed_by_the_case_study(self):
        panel = item("panel", title="Litware, Inc.", stem="Litware has many offices.", question_type="case_study")
        asking = item(stem="What will occur the next time Pipeline1 runs?", completeness="starts_before")
        _, panels, loose = stitch([[panel, asking]])
        self.assertEqual(len(loose), 1)
        self.assertNotIn("Pipeline1", panels[0]["stem"])

    def test_a_question_cut_off_at_the_end_is_flagged(self):
        questions, _, _ = stitch([[item(number=1, stem="Half", completeness="cut_after")]])
        self.assertTrue(any("cut off" in issue for issue in questions[0]["issues"]))

    def test_the_same_number_in_another_topic_is_another_question(self):
        questions, _, _ = stitch(
            [[item(number=1, stem="A", topic="Topic 1"), item(number=1, stem="B", topic="Topic 2")]]
        )
        self.assertEqual([question["stem"] for question in questions], ["A", "B"])

    def test_a_case_study_is_kept_once_with_a_specific_title_and_linked_by_mention(self):
        panel = item(
            "panel",
            title="Litware, Inc.",
            stem="Litware is a company with many offices and users",
            question_type="case_study",
        )
        again = item(
            "panel",
            title="Litware, Inc.",
            stem="Litware is a company with many offices and users. More detail.",
            question_type="case_study",
        )
        first = [panel, item(number=1, stem="Q1", case_study="Litware, Inc.")]
        second = [again, item(number=2, stem="Q2", case_study="litware"), item(number=3, stem="Q3")]
        questions, panels, _ = stitch([first, second])
        self.assertEqual(len(panels), 1)
        self.assertIn("More detail", panels[0]["stem"])
        self.assertEqual([question["panel"] for question in questions], ["Litware, Inc.", "Litware, Inc.", None])

    def test_older_reads_name_the_case_study_in_the_issues(self):
        panel = item("panel", title="Litware, Inc.", stem="Litware has many offices.", question_type="case_study")
        old = item(number=1, stem="Q1", issues=["panel: Litware, Inc."])
        old.pop("case_study")
        questions, _, _ = stitch([[panel, old]])
        self.assertEqual(questions[0]["panel"], "Litware, Inc.")

    def test_generic_or_empty_titles_become_specific(self):
        text = item(
            "panel",
            title="Case study",
            stem="Fabrikam Inc plans two lakehouses and a warehouse",
            question_type="case_study",
        )
        short = item("panel", title="", stem="Hi", question_type="scenario")
        _, panels, _ = stitch([[text, short]])
        self.assertEqual(panels[0]["title"], "Fabrikam Inc plans two lakehouses and")
        self.assertEqual(panels[1]["title"], "Scenario 2")

    def test_noise_is_dropped(self):
        questions, panels, loose = stitch([[item("noise", stem="ad")]])
        self.assertEqual((questions, panels, loose), ([], [], []))


SCENARIO = (
    "You have a KQL database that contains two tables named Stream and Reference. Stream "
    "contains streaming data in the following format.\n\n"
    "| Column name | Data type |\n|---|---|\n| Timestamp | Datetime |\n| DeviceId | Int |\n\n"
    "Both tables contain millions of rows. You have the following KQL "
    "queryset.\n\n```kql\nStream\n| join kind=inner Reference on DeviceId\n```\n\n"
    "You need to reduce how long it takes to run the KQL queryset."
)


class ScenarioTests(SimpleTestCase):
    def series(self, *solutions):
        return [
            item(
                number=70 + index,
                stem=f"{SCENARIO}\nSolution: {solution}\n\nDoes this meet the goal?",
                options=[{"label": "A", "text": "Yes"}, {"label": "B", "text": "No"}],
                answer_site="B",
            )
            for index, solution in enumerate(solutions)
        ]

    def test_a_scenario_repeated_by_consecutive_questions_becomes_a_panel_and_the_stems_keep_their_own_part(self):
        questions, panels, _ = stitch(
            [
                self.series(
                    "You change the join type to kind=outer.",
                    "You move the filter to line 02.",
                    "You add the make_list() function.",
                )
            ]
        )
        self.assertEqual(len(panels), 1)
        self.assertEqual(
            (panels[0]["question_type"], panels[0]["title"].startswith("Scenario: You have a KQL database")),
            ("scenario", True),
        )
        self.assertIn("```kql", panels[0]["stem"])
        self.assertIn("reduce how long", panels[0]["stem"])
        self.assertEqual([question["panel"] for question in questions], [panels[0]["title"]] * 3)
        self.assertEqual(
            questions[0]["stem"], "Solution: You change the join type to kind=outer.\n\nDoes this meet the goal?"
        )
        self.assertNotIn("Stream", questions[1]["stem"])

    def test_a_lone_question_keeps_its_text(self):
        questions, panels, _ = stitch([self.series("You change the join type to kind=outer.")])
        self.assertEqual(panels, [])
        self.assertIn("You have a KQL database", questions[0]["stem"])
        self.assertIsNone(questions[0]["panel"])

    def test_a_different_scenario_after_the_series_starts_a_new_run(self):
        other = [
            item(
                number=80 + index,
                stem=(
                    "A completely different scenario about pipelines. It has several sentences that are long enough "
                    "to count as shared text here.\n\n"
                    "The pipeline copies files from storage every night and needs a retry policy and an alert for "
                    "failures.\n\n"
                    f"Solution: {text}"
                ),
            )
            for index, text in enumerate(("Add a retry.", "Add an alert."))
        ]
        questions, panels, _ = stitch([self.series("You change the join type.", "You move the filter.") + other])
        self.assertEqual(len(panels), 2)
        self.assertEqual({question["panel"] for question in questions[:2]}, {panels[0]["title"]})
        self.assertEqual({question["panel"] for question in questions[2:]}, {panels[1]["title"]})

    def test_questions_of_a_case_study_are_left_alone(self):
        panel = item("panel", title="Litware, Inc.", stem="Litware has many offices.", question_type="case_study")
        own = [dict(entry, case_study="Litware, Inc.") for entry in self.series("One.", "Two.")]
        _, panels, _ = stitch([[panel] + own])
        self.assertEqual(len(panels), 1)

    def test_a_stem_that_is_the_same_in_full_is_not_split(self):
        same = [item(number=1, stem=SCENARIO), item(number=2, stem=SCENARIO)]
        questions, panels, _ = stitch([same])
        self.assertEqual(panels, [])
        self.assertIn("You have a KQL database", questions[0]["stem"])


class UniqueTitleTests(SimpleTestCase):
    def test_a_taken_title_gets_a_number(self):
        from exams.imports.pdf.scenario import unique_title

        self.assertEqual(unique_title("Scenario: You have", []), "Scenario: You have")
        self.assertEqual(
            unique_title("Scenario: You have", [{"title": "Scenario: You have"}, {"title": "Scenario: You have (2)"}]),
            "Scenario: You have (3)",
        )
