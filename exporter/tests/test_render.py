from app.render import NO_AREA, build_sections, group_questions

from .conftest import EXAM, SCENARIO, sample_questions

INLINE_ALL = {"case_study": "inline", "scenario": "inline"}


def test_area_order_follows_exam_areas_and_question_numbers():
    questions = sample_questions() + [{**sample_questions()[0], "id": 9, "number": 9, "area_id": None, "panel": None}]
    groups = group_questions(questions, EXAM["areas"], "area", 1)
    assert [(title, [q["number"] for q in items]) for title, items in groups] == [
        ("Plan", [1, 3, 4, 5]),
        ("Build", [2]),
        (NO_AREA, [9]),
    ]


def test_random_order_is_reproducible_with_a_seed():
    first = [q["number"] for q in group_questions(sample_questions(), EXAM["areas"], "random", 42)[0][1]]
    again = [q["number"] for q in group_questions(sample_questions(), EXAM["areas"], "random", 42)[0][1]]
    other = [q["number"] for q in group_questions(sample_questions(), EXAM["areas"], "random", 7)[0][1]]
    assert first == again and sorted(first) == [1, 2, 3, 4, 5] and first != other


def test_an_inline_case_study_is_repeated_before_every_question_that_belongs_to_it():
    questions = sample_questions()
    models = {q["id"]: {"id": q["id"]} for q in questions}
    sections, appendix = build_sections(
        group_questions(questions, EXAM["areas"], "area", 1),
        models,
        {7: {"id": 7, "kind_key": "case_study"}},
        INLINE_ALL,
    )
    belonging = [q["id"] for q in questions if q["panel"]]
    entries = [entry for section in sections for entry in section["entries"]]
    assert len(belonging) > 1 and appendix == []
    for position, entry in enumerate(entries):
        if entry["kind"] == "question":
            has_panel = entry["question"]["id"] in belonging
            assert (position > 0 and entries[position - 1]["kind"] == "panel") == has_panel
    assert sum(entry["kind"] == "panel" for entry in entries) == len(belonging)
    assert [entry["question"]["sequence"] for entry in entries if entry["kind"] == "question"] == [1, 2, 3, 4, 5]


def test_a_repeated_panel_follows_each_question_in_random_order_too():
    questions = sample_questions()
    models = {q["id"]: {"id": q["id"]} for q in questions}
    sections, _ = build_sections(
        group_questions(questions, EXAM["areas"], "random", 3),
        models,
        {7: {"id": 7, "kind_key": "case_study"}},
        INLINE_ALL,
    )
    entries = sections[0]["entries"]
    with_panel = {q["id"] for q in questions if q["panel"]}
    assert all(
        (entries[i - 1]["kind"] == "panel") == (entry["question"]["id"] in with_panel)
        for i, entry in enumerate(entries)
        if entry["kind"] == "question"
    )


def test_each_kind_can_be_placed_separately():
    questions = sample_questions()
    questions[1]["panel"] = SCENARIO
    models = {q["id"]: {"id": q["id"]} for q in questions}
    panels = {7: {"id": 7, "kind_key": "case_study"}, 8: {"id": 8, "kind_key": "scenario"}}
    sections, appendix = build_sections(
        group_questions(questions, EXAM["areas"], "area", 1),
        models,
        panels,
        {"case_study": "appendix", "scenario": "inline"},
    )
    inline_panels = [
        entry["panel"]["id"] for section in sections for entry in section["entries"] if entry["kind"] == "panel"
    ]
    assert inline_panels == [8] and [(panel["id"], panel["reference"]) for panel in appendix] == [(7, "A.1")]


def test_appendix_collects_case_studies_in_order_of_first_reference():
    questions = sample_questions()
    questions[1]["panel"] = SCENARIO
    models = {q["id"]: {"id": q["id"]} for q in questions}
    panels = {7: {"id": 7, "kind_key": "case_study"}, 8: {"id": 8, "kind_key": "scenario"}}
    sections, appendix = build_sections(
        group_questions(questions, EXAM["areas"], "area", 1),
        models,
        panels,
        {"case_study": "appendix", "scenario": "appendix"},
    )
    assert all(entry["kind"] == "question" for section in sections for entry in section["entries"])
    assert [(panel["id"], panel["reference"]) for panel in appendix] == [(7, "A.1"), (8, "A.2")]


def test_css_strings_cannot_be_ended_by_control_characters():
    from app.render import css_string

    assert css_string('a\r;}"b\f<c\n') == 'a ;}\\"b \\3C c '
