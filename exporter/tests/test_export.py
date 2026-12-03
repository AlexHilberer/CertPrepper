import re
import subprocess

import pytest
from app.builder import NoQuestions, build_pdf
from app.fetch import BackendError

from .conftest import SCENARIO, FakeBackend, mock_client, question


def build(backend, provider="microsoft", **options):
    return build_pdf(mock_client(backend), provider, "demo-100", options)


def pdf_pages(pdf, tmp_path):
    path = tmp_path / "out.pdf"
    path.write_bytes(pdf)
    return subprocess.run(
        ["pdftotext", "-layout", str(path), "-"], capture_output=True, text=True, check=True
    ).stdout.split("\f")


def pdf_text(pdf, tmp_path):
    return "\n".join(pdf_pages(pdf, tmp_path))


def test_exports_every_question_type_with_solutions(backend, tmp_path):
    pdf = build(backend, solutions=True, unverified=True)
    assert pdf.startswith(b"%PDF")
    text = pdf_text(pdf, tmp_path)
    for expected in [
        "DEMO-100",
        "Demo & Friends",
        "Contoso",
        "Berlin",
        "Solution",
        "Explanation for 4",
        "Standard_D4s",
        "unverified",
        "Policy A",
        "image not available",
    ]:
        assert expected in text, expected


def test_without_solutions_no_answers_are_printed(backend, tmp_path):
    text = pdf_text(build(backend, solutions=False, unverified=True), tmp_path)
    assert not re.search(r"^\s*Solution\s*$", text, re.M)
    assert "Explanation for" not in text and "Policy A" not in text and "not included" in text


def test_filters_are_forwarded_to_the_backend(backend):
    build(backend, area=["1"], context=["case_study"], type=["dropdown", "statements"])
    params = backend.requests[1].url.params
    assert (
        params.get_list("area"),
        params.get_list("context"),
        params.get_list("type"),
        params.get("verified_only"),
    ) == (["1"], ["case_study"], ["dropdown", "statements"], "1")


def test_unverified_questions_are_requested_only_when_asked(backend):
    build(backend, unverified=True, type=["multiple_choice"])
    assert "verified_only" not in backend.requests[1].url.params


def test_the_own_unverified_variant_asks_for_verified_questions_plus_those_of_the_owner(backend, tmp_path):
    text = pdf_text(build(backend, owner="tester"), tmp_path)
    params = backend.requests[1].url.params
    assert (params.get("verified_only"), params.get("owner")) == ("1", "tester")
    assert "verified and my unverified" in text


def test_errors_are_reported_cleanly():
    with pytest.raises(BackendError) as denied:
        build(FakeBackend(is_logged_in=False))
    assert denied.value.status == 401
    with pytest.raises(BackendError) as unknown:
        build(FakeBackend(), provider="google")
    assert unknown.value.status == 404
    with pytest.raises(NoQuestions, match="No questions match these filters."):
        build(FakeBackend(questions=[]))


def test_the_same_options_always_give_the_same_random_order(backend):
    from app.builder import seed_of

    options = {"order": "random", "solutions": True}
    assert seed_of(options) == seed_of(dict(reversed(list(options.items()))))
    assert seed_of(options) != seed_of({"order": "random", "solutions": False})


def test_questions_never_split_across_pages(tmp_path):
    questions = []
    for number in range(1, 31):
        filler = " ".join(["Context sentence that adds some length to the stem."] * (number % 9 * 4))
        choices = [{"label": label, "text": f"Option {label} for {number}."} for label in "ABCD"]
        questions.append(
            question(
                number,
                "multiple_choice",
                {"choices": choices, "answers": ["C"]},
                stem=f"Question body {number}. {filler}",
                explanation=f"Reason closing-{number}.",
            )
        )
    pages = pdf_pages(build(FakeBackend(questions=questions), solutions=True), tmp_path)
    page_of = lambda pattern: next(index for index, page in enumerate(pages) if re.search(pattern, page))
    for number in range(1, 31):
        assert page_of(rf"Question {number}\b") == page_of(rf"closing-{number}\.")


def test_a_question_taller_than_a_page_still_compiles_and_spans_pages(tmp_path):
    long_stem = "\n\n".join(
        f"Paragraph {index} " + "with plenty of words to fill the line nicely " * 8 for index in range(60)
    )
    tall = question(
        1,
        "multiple_choice",
        {"choices": [{"label": "A", "text": "Yes"}, {"label": "B", "text": "No"}], "answers": ["A"]},
        stem=long_stem,
        explanation="Reason closing-tall.",
    )
    pages = pdf_pages(build(FakeBackend(questions=[tall]), solutions=True), tmp_path)
    assert next(i for i, page in enumerate(pages) if "Question 1" in page) < next(
        i for i, page in enumerate(pages) if "closing-tall" in page
    )


def with_scenario():
    questions = FakeBackend().questions
    questions[1]["panel"] = SCENARIO
    return FakeBackend(questions=questions)


def test_by_default_case_studies_go_to_the_appendix_and_scenarios_stay_with_questions(tmp_path):
    text = pdf_text(build(with_scenario(), unverified=True), tmp_path)
    assert "Appendix: case studies" in text and "Appendix: case studies & scenarios" not in text
    assert re.search(r"Case study\s+A\.1\s+Contoso\s+\(page \d+\)", text)
    assert (
        re.search(r"Scenario\s+Fabrikam", text)
        and not re.search(r"Fabrikam\s+\(page", text)
        and not re.search(r"Scenario\s+A\.\d", text)
    )


def with_shared_scenario():
    questions = FakeBackend().questions
    questions[1]["panel"] = questions[2]["panel"] = SCENARIO
    return FakeBackend(questions=questions)


def flat_text(pdf, tmp_path):
    return re.sub(r"\s+", " ", pdf_text(pdf, tmp_path))


def test_with_each_question_the_scenario_is_printed_again_before_every_question_that_uses_it(tmp_path):
    text = flat_text(build(with_shared_scenario(), unverified=True, scenarios="inline"), tmp_path)
    assert text.count("Fabrikam sells bikes.") == 2
    assert not re.search(r"Fabrikam\s+\(page", text) and "Appendix: scenarios" not in text


def test_in_the_appendix_the_scenario_stays_once_with_its_text_and_questions_point_to_it(tmp_path):
    text = flat_text(
        build(with_shared_scenario(), unverified=True, case_studies="inline", scenarios="appendix"), tmp_path
    )
    assert text.count("Fabrikam sells bikes.") == 1 and "Appendix: scenarios" in text
    assert len(re.findall(r"Scenario A\.\d Fabrikam \(page \d+\)", text)) == 2


def test_a_scenario_taller_than_a_page_is_still_repeated_in_full_before_each_question(tmp_path):
    long_body = "".join(
        f"<p>Paragraph {index} " + "with plenty of words to fill the line nicely " * 8 + "</p>" for index in range(45)
    )
    backend = with_shared_scenario()
    for item in backend.questions:
        if item["panel"] and item["panel"]["kind"] == "scenario":
            item["panel"]["html"] = long_body
    text = flat_text(build(backend, unverified=True, case_studies="appendix", scenarios="inline"), tmp_path)
    assert text.count("Paragraph 44 ") == 2 and text.count("Paragraph 0 ") == 2
    assert text.index("Question 2") > text.index("Paragraph 44 ")


def test_with_each_question_the_case_study_is_repeated_too(tmp_path):
    backend = FakeBackend()
    uses = sum(1 for item in backend.questions if item["panel"] and item["panel"]["kind"] == "case_study")
    body = re.sub(
        r"<[^>]+>",
        " ",
        next(
            item["panel"]["html"]
            for item in backend.questions
            if item["panel"] and item["panel"]["kind"] == "case_study"
        ),
    ).split()[:3]
    text = flat_text(build(backend, unverified=True, case_studies="inline"), tmp_path)
    assert uses > 1 and text.count(" ".join(body)) == uses


@pytest.mark.parametrize(
    "case_studies,scenarios,heading",
    [
        ("inline", "inline", None),
        ("inline", "appendix", "Appendix: scenarios"),
        ("appendix", "appendix", "Appendix: case studies & scenarios"),
    ],
)
def test_every_placement_combination_compiles(tmp_path, case_studies, scenarios, heading):
    pdf = build(with_scenario(), unverified=True, case_studies=case_studies, scenarios=scenarios)
    text = pdf_text(pdf, tmp_path)
    assert (heading in text) if heading else ("Appendix" not in text)


def test_drag_and_drop_uses_lettered_items_and_a_target_table(tmp_path):
    drag = [q for q in FakeBackend().questions if q["type"] == "drag_drop"]
    rows = question(
        9,
        "drag_drop",
        {
            "items": ["Standard", "Intra-class", "Inter-class"],
            "reuse": False,
            "slots": [{"id": "all", "label": "All products", "answer": "Inter-class", "group": "", "index": 0}],
        },
    )
    text = pdf_text(build(FakeBackend(questions=drag + [rows]), solutions=True), tmp_path)
    assert text.count("Items") >= 2 and text.count("Target") >= 4 and text.count("Correct item") == 2
    assert re.search(r"All products\s+C\s+Inter-class", text)
    assert re.search(r"B\s+Short", text)


def test_line_breaks_inside_items_and_answers_still_compile(tmp_path):
    multiline = question(
        1,
        "drag_drop",
        {
            "items": ["First line\n\nsecond line", "Other"],
            "reuse": False,
            "slots": [{"id": "a", "label": "Target", "answer": "First line\n\nsecond line", "group": "", "index": 0}],
        },
    )
    assert "First line second line" in pdf_text(build(FakeBackend(questions=[multiline]), solutions=True), tmp_path)


def test_every_dropdown_field_shows_its_correct_choice(tmp_path):
    dropdown = question(
        1,
        "dropdown",
        {
            "template": "",
            "blanks": [
                {"id": "a", "label": "Set up price one.", "options": ["Alpha one", "Beta one"], "answer": "Beta one"},
                {"id": "b", "label": "Set up price two.", "options": ["Alpha two", "Beta two"], "answer": "Alpha two"},
                {
                    "id": "c",
                    "label": "Set up price three.",
                    "options": ["Alpha three", "Beta three"],
                    "answer": "Beta three",
                },
            ],
        },
    )
    text = pdf_text(build(FakeBackend(questions=[dropdown]), solutions=True), tmp_path)
    solution = text.split("Solution", 1)[1]
    assert all(answer in solution for answer in ("Beta one", "Alpha two", "Beta three"))


def test_dropdown_options_are_always_boxes_even_when_long(tmp_path):
    mixed = question(
        1,
        "dropdown",
        {
            "template": "",
            "blanks": [
                {"id": "a", "label": "Action:", "options": ["Block it.", "Allow it."], "answer": "Block it."},
                {
                    "id": "b",
                    "label": "Mitigation:",
                    "options": ["Enable Spotlighting.", "Use optical character recognition to extract the text first."],
                    "answer": "Enable Spotlighting.",
                },
            ],
        },
    )
    text = pdf_text(build(FakeBackend(questions=[mixed])), tmp_path)
    assert "•" not in text and "Enable Spotlighting." in text
