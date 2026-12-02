from exams.store import catalog
from exams.store.records import Provider
from exams.tests.support import StorageTestCase


class ApiTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.import_fixtures()
        self.login(self.make_user("tester"))

    def test_health(self):
        self.assertEqual(self.client.get("/api/health/").json(), {"status": "ok", "build": "dev"})

    def test_providers_include_exam_count(self):
        self.assertEqual(
            self.client.get("/api/providers/").json(),
            [
                {
                    "slug": "microsoft",
                    "name": "Microsoft",
                    "website_url": "",
                    "logo_url": None,
                    "exam_count": 1,
                    "question_count": 3,
                    "levels": [],
                }
            ],
        )

    def test_provider_exams(self):
        exams = self.client.get("/api/providers/microsoft/exams/").json()
        self.assertEqual(
            exams,
            [
                {
                    "slug": "demo-100",
                    "code": "DEMO-100",
                    "title": "Demo Exam",
                    "question_count": 3,
                    "is_retired": False,
                    "level": "",
                    "has_panels": True,
                }
            ],
        )

    def test_unknown_provider_returns_404(self):
        self.assertEqual(self.client.get("/api/providers/nope/exams/").status_code, 404)

    def test_exam_detail_lists_areas_and_contexts_with_counts(self):
        exam = self.client.get("/api/exams/demo-100/").json()
        self.assertEqual(
            exam["areas"],
            [
                {"id": self.area_id("Compute"), "name": "Compute", "count": 1},
                {"id": self.area_id("Storage"), "name": "Storage", "count": 1},
                {"id": "none", "name": "", "count": 1},
            ],
        )
        self.assertEqual((exam["question_count"], exam["description"], exam["official_url"]), (3, "", ""))
        self.assertEqual(
            exam["contexts"],
            [{"kind": "scenario", "count": 0}, {"kind": "case_study", "count": 2}, {"kind": "none", "count": 1}],
        )
        self.assertEqual(exam["provider"]["slug"], "microsoft")

    def test_questions_are_paginated_with_embedded_panel(self):
        page = self.client.get("/api/exams/demo-100/questions/?page_size=2").json()
        self.assertEqual(page["count"], 3)
        self.assertEqual([question["number"] for question in page["results"]], [1, 2])
        self.assertEqual(page["results"][0]["panel"]["kind"], "case_study")
        self.assertEqual(page["results"][0]["payload"]["answers"], ["A"])
        self.assertTrue(page["next"])
        second = self.client.get("/api/exams/demo-100/questions/?page_size=2&page=2").json()
        self.assertEqual([question["number"] for question in second["results"]], [3])
        self.assertEqual((second["next"], bool(second["previous"])), (None, True))
        self.assertEqual(self.client.get("/api/exams/demo-100/questions/?page=9").status_code, 404)

    def test_providers_are_sorted_by_name(self):
        catalog.save_provider(Provider(slug="zeta", name="Zeta"))
        catalog.save_provider(Provider(slug="amazon", name="Amazon"))
        names = [provider["name"] for provider in self.client.get("/api/providers/").json()]
        self.assertEqual(names, ["Amazon", "Microsoft", "Zeta"])

    def numbers(self, query):
        response = self.client.get(f"/api/exams/demo-100/questions/?{query}")
        return [question["number"] for question in response.json()["results"]]

    def test_questions_can_be_filtered_by_several_areas(self):
        storage, compute = self.area_id("Storage"), self.area_id("Compute")
        self.assertEqual(self.numbers(f"area={storage}"), [3])
        self.assertEqual(self.numbers(f"area={storage}&area={compute}"), [1, 3])
        self.assertEqual(self.numbers("area=none"), [2])

    def test_questions_include_area_name(self):
        results = self.client.get("/api/exams/demo-100/questions/").json()["results"]
        self.assertEqual([question["area"] for question in results], ["Compute", None, "Storage"])

    def test_unknown_area_is_rejected(self):
        self.assertEqual(self.client.get("/api/exams/demo-100/questions/?area=abc").status_code, 400)

    def test_questions_can_be_filtered_by_context(self):
        self.assertEqual(self.numbers("context=case_study"), [1, 2])
        self.assertEqual(self.numbers("context=none"), [3])
        self.assertEqual(self.numbers("context=scenario"), [])
        self.assertEqual(self.numbers("context=scenario&context=none"), [3])

    def test_topic_and_context_filters_combine(self):
        self.assertEqual(
            self.numbers(f"context=case_study&area={self.area_id('Compute')}&area={self.area_id('Storage')}"), [1]
        )

    def test_unknown_context_is_rejected(self):
        response = self.client.get("/api/exams/demo-100/questions/?context=video")
        self.assertEqual(response.status_code, 400)

    def test_all_exams_include_provider(self):
        exams = self.client.get("/api/exams/").json()
        self.assertEqual(
            [(exam["slug"], exam["provider"], exam["provider_name"]) for exam in exams],
            [("demo-100", "microsoft", "Microsoft")],
        )

    def test_source_urls_are_not_exposed(self):
        exam = self.client.get("/api/exams/demo-100/").json()
        question = self.client.get("/api/exams/demo-100/questions/").json()["results"][0]
        self.assertNotIn("source_url", exam)
        self.assertNotIn("source_url", question)

    def test_exam_detail_lists_type_and_status_counts_and_panels(self):
        self.change_question("demo-100", 3, status="Unverified")
        exam = self.client.get("/api/exams/demo-100/").json()
        self.assertEqual(exam["type_counts"], {"multiple_choice": 1, "statements": 1, "answer_reveal": 1})
        self.assertEqual(exam["status_counts"], {"Verified": 2, "Unverified": 1})
        self.assertEqual([(panel["kind"], panel["title"]) for panel in exam["panels"]], [("case_study", "Case study")])

    def test_verified_only_hides_unverified_questions_and_counts(self):
        self.change_question("demo-100", 3, status="Unverified")
        self.assertEqual(self.numbers("verified_only=1"), [1, 2])
        self.assertEqual(self.numbers(""), [1, 2, 3])
        exam = self.client.get("/api/exams/demo-100/?verified_only=1").json()
        self.assertEqual(exam["question_count"], 2)
        self.assertEqual([area["name"] for area in exam["areas"] if area["count"]], ["Compute", ""])
        self.assertEqual(exam["contexts"][-1], {"kind": "none", "count": 0})

    def test_own_unverified_questions_are_kept_with_the_verified_ones(self):
        self.change_question("demo-100", 2, status="Unverified", created_by="someone-else")
        self.change_question("demo-100", 3, status="Unverified", created_by="tester")
        self.assertEqual(self.numbers("verified_only=1"), [1])
        self.assertEqual(self.numbers("verified_only=1&own_unverified=1"), [1, 3])
        exam = self.client.get("/api/exams/demo-100/?verified_only=1&own_unverified=1").json()
        self.assertEqual((exam["question_count"], exam["own_unverified_count"]), (2, 1))

    def test_questions_can_be_filtered_by_type(self):
        self.assertEqual(self.numbers("type=statements"), [2])
        self.assertEqual(self.numbers("type=statements&type=answer_reveal"), [2, 3])
        self.assertEqual(self.client.get("/api/exams/demo-100/questions/?type=essay").status_code, 400)

    def test_questions_can_be_searched_by_text_and_number(self):
        self.assertEqual(self.numbers("q=SKY+blue"), [2])
        self.assertEqual(self.numbers("q=sky%2C+BLUE%21"), [2])
        self.assertEqual(self.numbers("q=yes"), [1])
        self.assertEqual(self.numbers("q=%233"), [3])
        self.assertEqual(self.numbers("q=3"), [3])
        self.assertEqual(self.numbers("q=sky+yes"), [])
        self.assertEqual(self.numbers("q=%23%21"), [1, 2, 3])

    def test_the_text_search_ignores_the_explanation_and_follows_the_other_filters(self):
        self.assertEqual(self.numbers("q=because"), [])
        self.assertEqual(self.numbers("q=sky&type=statements"), [2])
        self.assertEqual(self.numbers("q=sky&type=answer_reveal"), [])
        question = self.client.get("/api/exams/demo-100/questions/?q=sky").json()
        self.assertEqual(question["count"], 1)

    def test_signed_out_visitors_get_nothing(self):
        self.logout()
        for url in [
            "/api/providers/",
            "/api/exams/",
            "/api/exams/demo-100/",
            "/api/exams/demo-100/questions/",
            "/api/auth/me/",
        ]:
            self.assertEqual(self.client.get(url).status_code, 403, url)
