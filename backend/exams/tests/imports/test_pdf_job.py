import json
from unittest import mock

from django.test import override_settings

from exams.ai import llm
from exams.imports.jobs import processing
from exams.imports.pdf.schemas import ANSWER_SCHEMA, WINDOW_SCHEMA
from exams.questions.model_shapes import CONVERT_SCHEMA
from exams.questions.schema.strict import to_strict
from exams.store import files, imports
from exams.store.images import crop_source_of
from exams.tests.pdf_samples import item, make_pdf
from exams.tests.support import StorageTestCase

AREAS = ["Implement and manage an analytics solution", "Ingest and transform data"]
PAGE_TEXT = "Question text of this page of the practice exam dump with enough words to count as a text layer " * 3


def options(*texts):
    return [{"label": "ABCDEF"[index], "text": text} for index, text in enumerate(texts)]


WINDOW_ITEMS = [
    item(
        "panel",
        title="Contoso data platform",
        stem="Contoso plans two lakehouses and uses Azure Repos.",
        question_type="case_study",
    ),
    item(
        number=1,
        stem="Which item should you use to copy data from an on-premises SQL Server?",
        options=options("a dataflow", "a data pipeline", "a notebook"),
        answer_site="B",
        case_study="Contoso data platform",
    ),
    item(
        number=2,
        stem="HOTSPOT: complete the settings.",
        question_type="dropdown",
        answer_site="Box 1: Create",
        figures=[{"page": 2, "box": [0.1, 0.1, 0.9, 0.5], "role": "exhibit"}],
    ),
    item(
        number=3,
        stem="Which feature rotates the encryption keys automatically?",
        options=options("Key rotation policy", "Soft delete"),
        answer_site="A",
        answer_community="B",
        community_share=0.85,
    ),
]


def strict_result(question, notes=(), keep=()):
    return {"question": to_strict(question), "keep_images": list(keep), "notes": list(notes)}


DROPDOWN = strict_result(
    {
        "type": "dropdown",
        "text": "Complete the settings.",
        "blanks": [{"id": "blank1", "label": "Vocabulary mode", "options": ["Create", "Update"], "correct": "Create"}],
    },
    notes=["options read from the picture"],
)


class Model:
    """A fake model: windows answer with `items`, the converter with `convert` results in turn."""

    def __init__(self, items=WINDOW_ITEMS, converts=(DROPDOWN,), fail_for=()):
        self.items, self.converts, self.fail_for, self.window_calls, self.convert_calls = (
            items,
            list(converts),
            fail_for,
            0,
            0,
        )
        self.systems = []
        self.area_calls = 0
        self.answer_calls = []
        self.answer = {
            "found": False,
            "needs_more_pages": False,
            "needs_earlier_pages": False,
            "answer_site": "",
            "answer_community": "",
            "community_share": None,
            "explanation": "",
            "pages": [],
        }
        self.answer_queue = []
        self.answer_error = None

    def __call__(self, system, parts, schema):
        if schema is WINDOW_SCHEMA:
            self.window_calls += 1
            if any(f"page {page} ---" in part.get("text", "") for part in parts for page in self.fail_for):
                raise llm.LlmError("the model is down")
            return {"items": self.items}
        if schema is ANSWER_SCHEMA:
            self.answer_calls.append([part["text"] for part in parts if part.get("text", "").startswith("--- page")])
            if self.answer_error:
                raise llm.LlmError(self.answer_error)
            return self.answer_queue.pop(0) if self.answer_queue else self.answer
        if "checks" in schema["properties"]:
            return {"checks": []}
        if "areas" in schema["properties"]:
            self.area_calls += 1
            names = schema["properties"]["areas"]["items"]["properties"]["area"]["enum"]
            count = sum(part.get("text", "").count("\n[") for part in parts)
            return {"areas": [{"index": index, "area": names[-1]} for index in range(count)]}
        assert schema is CONVERT_SCHEMA
        self.systems.append(system)
        self.convert_calls += 1
        return self.converts[min(self.convert_calls - 1, len(self.converts) - 1)]


@override_settings(FOUNDRY_ENDPOINT="fake")
class PdfJobTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.add_exam("dp-700", areas=AREAS)

    def run_job(self, model, pages=3, exam="dp-700", new_exam=None):
        imports.delete_job("pdf1")
        imports.create_job(
            imports.ImportJob(
                id="pdf1",
                user="ann",
                kind="pdf",
                exam=exam,
                new_exam=new_exam or {},
                status="processing",
                stage=processing.WAITING,
            )
        )
        files.put("imports", processing.source_name("pdf1"), make_pdf([PAGE_TEXT] * pages), "application/pdf")
        with mock.patch.object(llm, "FAKE_HANDLER", model):
            processing.process_document("pdf1")
        return imports.get_job("pdf1")

    def items(self):
        return {row["index"]: imports.get_item("pdf1", row["index"]) for row in imports.scan_items("pdf1")}

    def test_a_pdf_becomes_reviewable_candidates(self):
        model = Model()
        job = self.run_job(model)
        self.assertEqual((job.status, job.error, job.warnings), ("review", "", []))
        self.assertEqual(job.counts["total"], 3)
        self.assertGreater(job.tokens_in, 0)
        self.assertEqual((model.window_calls, model.convert_calls), (1, 1))

    def unanswered(self, number=1):
        return [
            dict(entry, answer_site="", answer_community="", community_share=None, pages=[1])
            if entry["number"] == number
            else entry
            for entry in WINDOW_ITEMS
        ]

    def test_a_question_without_an_answer_is_looked_up_on_the_pages_after_it(self):
        model = Model(self.unanswered())
        model.answer = {
            **model.answer,
            "found": True,
            "answer_site": "B",
            "explanation": "Pipelines copy data.",
            "pages": [3],
        }
        job = self.run_job(model, pages=5)
        self.assertEqual(len(model.answer_calls), 1)
        self.assertEqual(model.answer_calls[0], [f"--- page {page} ---" for page in (1, 2, 3)])
        first = self.items()[0]
        self.assertEqual(first.data["payload"]["answers"], ["B"])
        self.assertEqual(job.status, "review")
        self.assertTrue(any("read from page 3" in note for note in first.issues))

    def test_the_model_can_ask_for_more_pages_up_to_the_limit(self):
        model = Model(self.unanswered())
        more = {**model.answer, "needs_more_pages": True}
        model.answer_queue = [more, more, {**model.answer, "found": True, "answer_site": "C", "pages": [6]}]
        self.run_job(model, pages=9)
        self.assertEqual([len(call) for call in model.answer_calls], [3, 5, 7])
        self.assertEqual(self.items()[0].data["payload"]["answers"], ["C"])

    def test_the_model_can_ask_for_an_earlier_page(self):
        items = [
            dict(entry, answer_site="", answer_community="", community_share=None, pages=[4])
            if entry["number"] == 1
            else entry
            for entry in WINDOW_ITEMS
        ]
        model = Model(items)
        model.answer_queue = [
            {**model.answer, "needs_earlier_pages": True},
            {**model.answer, "found": True, "answer_site": "B", "pages": [3]},
        ]
        self.run_job(model, pages=8)
        self.assertEqual([call[0] for call in model.answer_calls], ["--- page 4 ---", "--- page 2 ---"])
        self.assertEqual(self.items()[0].data["payload"]["answers"], ["B"])

    def test_asking_for_more_pages_stops_at_the_limit_and_flags_the_question(self):
        model = Model(self.unanswered())
        model.answer = {**model.answer, "needs_more_pages": True}
        self.run_job(model, pages=12)
        self.assertEqual(len(model.answer_calls), 3)
        self.assertTrue(any("No answer was found in the PDF." in note for note in self.items()[0].issues))

    def test_no_lookup_when_the_answer_was_read(self):
        model = Model()
        self.run_job(model)
        self.assertEqual(model.answer_calls, [])

    def test_an_answer_that_is_not_found_is_flagged_and_the_import_goes_on(self):
        model = Model(self.unanswered())
        job = self.run_job(model, pages=4)
        self.assertEqual(job.status, "review")
        self.assertTrue(any("No answer was found in the PDF." in note for note in self.items()[0].issues))

    def test_a_failing_lookup_is_a_warning_not_a_failed_import(self):
        model = Model(self.unanswered())
        model.answer_error = "the model is down"
        job = self.run_job(model, pages=4)
        self.assertEqual(job.status, "review")
        self.assertTrue(any("answer of question 1 could not be looked up" in warning for warning in job.warnings))

    def test_a_repeated_run_reuses_the_stored_lookup(self):
        model = Model(self.unanswered())
        model.answer = {**model.answer, "found": True, "answer_site": "B", "pages": [2]}
        self.run_job(model, pages=4)
        calls = len(model.answer_calls)
        with mock.patch.object(llm, "FAKE_HANDLER", model):
            imports.update_job(
                "pdf1",
                lambda stored: (setattr(stored, "status", "processing"), setattr(stored, "stage", processing.WAITING)),
            )
            processing.process_document("pdf1")
        self.assertEqual(len(model.answer_calls), calls)

    def test_the_pdf_and_what_was_read_from_it_are_archived_and_survive_deleting_the_import(self):
        from exams.imports.pdf import archive as pdf_archive

        self.run_job(Model())
        names = set(files.names("imports", "archive/pdf1/"))
        self.assertIn("archive/pdf1/source.pdf", names)
        self.assertIn("archive/pdf1/upload.json", names)
        self.assertIn("archive/pdf1/outcome.json", names)
        self.assertTrue(any(name.startswith("archive/pdf1/windows/") for name in names))
        self.assertEqual(
            files.get("imports", "archive/pdf1/source.pdf"), files.get("imports", processing.source_name("pdf1"))
        )
        outcome = json.loads(files.get("imports", pdf_archive.key("pdf1", "outcome.json")))
        self.assertEqual(outcome["status"], "review")
        processing.purge("pdf1")
        self.assertIsNone(files.get("imports", processing.source_name("pdf1")))
        self.assertEqual(set(files.names("imports", "archive/pdf1/")), names)

    def test_a_failing_archive_never_fails_the_import(self):
        with mock.patch.object(files, "put_file", side_effect=RuntimeError("storage is full")):
            job = self.run_job(Model())
        self.assertEqual(job.status, "review")

    def test_a_failed_import_keeps_its_pdf_too(self):
        model = Model(fail_for=(1, 2, 3))
        self.run_job(model)
        self.assertIsNotNone(files.get("imports", "archive/pdf1/source.pdf"))
        self.assertEqual(json.loads(files.get("imports", "archive/pdf1/outcome.json"))["status"], "failed")

    def test_the_backfill_archives_pdfs_of_existing_imports_once(self):
        from exams.imports.pdf import archive as pdf_archive

        self.run_job(Model())
        files.delete_prefix("imports", "archive/")
        self.assertEqual(pdf_archive.backfill(), 1)
        self.assertIsNotNone(files.get("imports", "archive/pdf1/source.pdf"))
        self.assertEqual(pdf_archive.backfill(), 0)

    def test_the_model_sorts_pdf_questions_into_the_exams_own_areas(self):
        model = Model()
        self.run_job(model)
        self.assertEqual(model.area_calls, 1)
        self.assertEqual({item.data["area_id"] for item in self.items().values()}, {2})

    def test_a_plain_choice_needs_no_conversion_and_belongs_to_its_case_study(self):
        job = self.run_job(Model())
        first = self.items()[0]
        self.assertEqual(first.errors, {})
        self.assertEqual(first.data["payload"]["answers"], ["B"])
        self.assertEqual(first.data["new_panel"]["title"], "Contoso data platform")
        self.assertEqual(first.data["new_panel"]["kind"], "case_study")
        self.assertEqual(job.status, "review")

    def test_a_hotspot_is_converted_and_the_model_notes_reach_the_reviewer(self):
        self.run_job(Model())
        converted = self.items()[1]
        self.assertEqual((converted.data["type"], converted.errors), ("dropdown", {}))
        self.assertIn("options read from the picture", converted.issues)

    def test_the_community_answer_wins_when_most_voters_disagree_and_both_are_shown(self):
        self.run_job(Model())
        third = self.items()[2]
        self.assertEqual(third.data["payload"]["answers"], ["B"])
        self.assertTrue(any("Source answer A" in note for note in third.issues))

    def test_every_question_gets_an_area_of_the_exam(self):
        self.run_job(Model())
        self.assertTrue(all(candidate.data["area_id"] in (1, 2) for candidate in self.items().values()))

    def test_a_new_exam_gets_its_areas_from_the_topics_found_in_the_document(self):
        items = [
            dict(entry, topic="Topic 1")
            if entry["number"] == 1
            else dict(entry, topic="Topic 2")
            if entry["number"] == 3
            else entry
            for entry in WINDOW_ITEMS
        ]
        job = self.run_job(Model(items), exam="", new_exam={"provider": "microsoft", "code": "DP-701", "title": "New"})
        self.assertEqual((job.status, job.new_exam["areas"]), ("review", ["Topic 1", "Topic 2"]))
        self.assertTrue(all(candidate.errors == {} for candidate in self.items().values()))

    def test_a_new_exam_without_topics_gets_one_general_area(self):
        job = self.run_job(Model(), exam="", new_exam={"provider": "microsoft", "code": "DP-701", "title": "New"})
        self.assertEqual(job.new_exam["areas"], ["General"])
        self.assertEqual({candidate.data["area_id"] for candidate in self.items().values()}, {1})

    def test_questions_without_stem_text_still_get_an_area_and_no_empty_input_is_sent(self):
        from exams.ai import embeddings

        items = [
            dict(entry, stem="![Exhibit](/api/imports/x/images/a.jpg)") if entry["number"] == 3 else entry
            for entry in WINDOW_ITEMS
        ]
        real = embeddings.unit_vectors

        def checked(texts):
            self.assertTrue(all(text.strip() for text in texts))
            return real(texts)

        with mock.patch("exams.ai.embeddings.unit_vectors", checked):
            self.run_job(Model(items))
        self.assertEqual(self.items()[2].data["area_id"] in (1, 2), True)

    def test_the_exam_practice_preamble_is_not_stored_with_the_question_or_the_case_study(self):
        preamble = (
            "Note: This question is part of a series of questions that present the same scenario. "
            "Each question in the series contains a unique solution that might meet the stated "
            "goals. Some question sets might have more than one correct solution, while others might "
            "not have a correct solution.\n\nAfter you answer a question in this section, you will "
            "NOT be able to return to it. As a result, these questions will not appear in the review "
            "screen.\n\n"
        )
        intro = (
            "This is a case study. Case studies are not timed separately. You can use as much exam "
            "time as you would like to complete each case.\n\n"
        )
        items = [
            dict(entry, stem=intro + entry["stem"])
            if entry["kind"] == "panel"
            else dict(entry, stem=preamble + entry["stem"])
            for entry in WINDOW_ITEMS
        ]
        self.run_job(Model(items))
        first = self.items()[0]
        self.assertNotIn("series of questions", first.data["stem"])
        self.assertTrue(first.data["stem"].startswith("Which item should you use"))
        self.assertEqual(first.data["new_panel"]["markdown"], "Contoso plans two lakehouses and uses Azure Repos.")

    def test_the_exhibit_crop_is_staged_for_the_reviewer(self):
        items = [
            dict(entry, figures=[{"page": 1, "box": [0.1, 0.1, 0.6, 0.4], "role": "exhibit"}])
            if entry["number"] == 1
            else entry
            for entry in WINDOW_ITEMS
        ]
        self.run_job(Model(items))
        stem = self.items()[0].data["stem"]
        self.assertIn("/api/imports/pdf1/images/", stem)
        name = stem.split("/images/")[1].split(")")[0]
        self.assertTrue(files.get("imports", f"pdf1/images/{name}").startswith(b"\xff\xd8\xff"))
        record = json.loads(files.get("imports", f"pdf1/wide/{name}.json"))
        self.assertTrue(files.get("imports", f"pdf1/images/{record['image']}").startswith(b"\xff\xd8\xff"))
        self.assertEqual(len(record["box"]), 4)

    def test_a_window_that_cannot_be_read_is_a_warning_and_the_rest_goes_on(self):
        job = self.run_job(Model(fail_for=(11,)), pages=12)
        self.assertEqual(job.status, "review")
        self.assertTrue(any("Pages 6 to 12 could not be read" in warning for warning in job.warnings))
        self.assertEqual(job.counts["total"], 3)

    def test_finished_windows_are_not_read_again(self):
        model = Model()
        self.run_job(model)
        calls = model.window_calls
        imports.update_job(
            "pdf1", lambda job: (setattr(job, "status", "processing"), setattr(job, "stage", processing.WAITING))
        )
        with mock.patch.object(llm, "FAKE_HANDLER", model):
            processing.process_document("pdf1")
        self.assertEqual(model.window_calls, calls)

    def test_a_converter_answer_that_fails_the_checks_is_sent_back(self):
        broken = json.loads(json.dumps(DROPDOWN))
        broken["question"]["blanks"][0]["correct"] = "Delete"
        model = Model(converts=(broken, DROPDOWN))
        self.run_job(model)
        self.assertEqual(model.convert_calls, 2)
        self.assertEqual(self.items()[1].errors, {})

    def test_a_reveal_only_result_gets_a_second_pass_with_worked_examples(self):
        reveal = strict_result(
            {"type": "reveal", "text": "Complete the settings.", "answer": ""}, notes=["only a picture"]
        )
        model = Model(converts=(reveal, DROPDOWN))
        self.run_job(model)
        self.assertEqual(model.convert_calls, 2)
        self.assertNotIn("worked examples", model.systems[0])
        self.assertIn("worked examples", model.systems[1])
        self.assertEqual(self.items()[1].data["type"], "dropdown")

    def test_a_valid_dropdown_needs_no_second_pass(self):
        model = Model()
        self.run_job(model)
        self.assertEqual(model.convert_calls, 1)

    def test_a_text_answer_is_kept_when_the_second_pass_does_not_improve_it(self):
        transcribed = strict_result({"type": "reveal", "text": "Complete the settings.", "answer": "Box 1: Create"})
        model = Model(
            converts=(transcribed, strict_result({"type": "reveal", "text": "Complete the settings.", "answer": ""}))
        )
        self.run_job(model)
        self.assertGreaterEqual(model.convert_calls, 2)
        self.assertEqual(
            (self.items()[1].data["type"], self.items()[1].data["answer_text"]), ("answer_reveal", "Box 1: Create")
        )

    def test_a_picture_the_converter_asks_to_keep_stays_with_the_question_and_the_others_do_not(self):
        keeping = {**DROPDOWN, "keep_images": [1]}
        self.run_job(Model(converts=(keeping,)))
        self.assertIn("/api/imports/pdf1/images/", self.items()[1].data["stem"])
        self.run_job(Model(converts=({**DROPDOWN, "keep_images": []},)))
        self.assertNotIn("/api/imports/pdf1/images/", self.items()[1].data["stem"])

    def test_pictures_that_do_not_exist_or_are_not_exhibits_cannot_be_kept(self):
        self.run_job(Model(converts=({**DROPDOWN, "keep_images": [7, 0, -1]},)))
        self.assertNotIn("/api/imports/pdf1/images/", self.items()[1].data["stem"])

    def diagram_items(self):
        figures = [
            {"page": 2, "box": [0.1, 0.1, 0.9, 0.5], "role": "exhibit"},
            {"page": 2, "box": [0.1, 0.5, 0.9, 0.9], "role": "answer"},
        ]
        return [dict(entry, figures=figures) if entry["number"] == 2 else entry for entry in WINDOW_ITEMS]

    def reveal(self, answer, keep=()):
        return strict_result(
            {"type": "reveal", "text": "Place the services in the diagram.", "answer": answer}, keep=keep
        )

    def test_a_reveal_only_question_keeps_its_diagram_in_the_question_and_its_answer_picture_with_the_answer(self):
        self.run_job(
            Model(
                items=self.diagram_items(),
                converts=(self.reveal("The gateway sits between the two subnets.", keep=[1, 2]),),
            )
        )
        data = self.items()[1].data
        self.assertEqual(data["stem"].count("/api/imports/pdf1/images/"), 1)
        self.assertEqual(data["answer_text"].count("/api/imports/pdf1/images/"), 1)
        self.assertIn("The gateway sits between the two subnets.", data["answer_text"])
        self.assertEqual(data["type"], "answer_reveal")

    def test_an_answer_picture_is_never_shown_in_the_question(self):
        self.run_job(
            Model(
                items=self.diagram_items(),
                converts=(self.reveal("The gateway sits between the two subnets.", keep=[1]),),
            )
        )
        data = self.items()[1].data
        self.assertEqual(data["stem"].count("/api/imports/pdf1/images/"), 1)
        self.assertNotIn("/api/imports/pdf1/images/", data["answer_text"])
        self.run_job(Model(items=self.diagram_items(), converts=({**DROPDOWN, "keep_images": [2]},)))
        self.assertNotIn("/api/imports/pdf1/images/", str(self.items()[1].data))

    def test_an_answer_that_is_only_a_picture_still_carries_the_picture(self):
        self.run_job(Model(items=self.diagram_items(), converts=(self.reveal(""),)))
        self.assertIn("/api/imports/pdf1/images/", self.items()[1].data["answer_text"])

    def test_pictures_cut_from_a_pdf_are_published_with_the_accepted_question(self):
        from exams.imports.jobs import commit

        self.run_job(
            Model(
                items=self.diagram_items(),
                converts=(self.reveal("The gateway sits between the two subnets.", keep=[1, 2]),),
            )
        )
        mapping = commit.publish_images("pdf1", [self.items()[1]])
        self.assertEqual(len(mapping), 2)
        for upload_link in mapping.values():
            self.assertTrue(files.get("uploads", upload_link.split("/api/uploads/")[1]).startswith(b"\xff\xd8"))
        published = commit.replace_links(self.items()[1].data, mapping)
        self.assertNotIn("/api/imports/", str(published))
        for upload_link in mapping.values():
            source = crop_source_of(upload_link.split("/api/uploads/")[1])
            self.assertTrue(source["original"].startswith("/api/uploads/questions/"))
            self.assertEqual(len(source["box"]), 4)
            self.assertIsNotNone(files.get("uploads", source["original"].split("/api/uploads/")[1]))

    def test_the_first_pass_already_has_examples_of_the_questions_type(self):
        seen = []
        original = llm.chat

        def spy(system, parts, schema, **kwargs):
            seen.append(len(kwargs.get("shots", ())))
            return original(system, parts, schema, **kwargs)

        with mock.patch.object(llm, "chat", spy):
            self.run_job(Model())
        converter_calls = [count for count in seen if count]
        self.assertTrue(converter_calls and all(count >= 2 for count in converter_calls))

    def test_a_candidate_remembers_the_pdf_pages_it_was_read_from_and_ignores_pages_that_do_not_exist(self):
        read = [dict(entry, pages=[2, 3, 99]) if entry["number"] == 1 else entry for entry in WINDOW_ITEMS]
        self.run_job(Model(items=read))
        found = {entry.source_number: entry.pages for entry in self.items().values()}
        self.assertEqual((found[1], found[2], found[3]), ([2, 3], [2], []))

    def test_a_pdf_without_questions_fails_with_a_reason(self):
        job = self.run_job(Model(items=[]))
        self.assertEqual(job.status, "failed")
        self.assertIn("No questions", job.error)

    def test_a_broken_pdf_fails_with_a_reason(self):
        imports.create_job(
            imports.ImportJob(
                id="pdf2", user="ann", kind="pdf", exam="dp-700", status="processing", stage=processing.WAITING
            )
        )
        files.put("imports", processing.source_name("pdf2"), b"%PDF-1.4 nonsense", "application/pdf")
        with mock.patch.object(llm, "FAKE_HANDLER", Model()):
            processing.process_document("pdf2")
        self.assertEqual(imports.get_job("pdf2").status, "failed")
