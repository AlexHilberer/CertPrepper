from exams.accounts.preferences import DEFAULT_PREFERENCES, SEEDS, default_seed
from exams.tests.support import StorageTestCase


class PreferenceTests(StorageTestCase):
    def setUp(self):
        super().setUp()
        self.login(self.make_user("tester"))
        for slug in ("az-900", "dp-700", "ai_900-a"):
            self.add_exam(slug, areas=["One"])

    def patch(self, body):
        return self.client.patch("/api/auth/preferences/", body, content_type="application/json")

    def test_me_carries_the_users_own_id(self):
        user = self.make_user("someone-else")
        self.login(user)
        self.assertEqual(self.client.get("/api/auth/me/").json()["id"], user.id)

    def own_defaults(self):
        user_id = self.client.get("/api/auth/me/").json()["id"]
        return {**DEFAULT_PREFERENCES, **{key: default_seed(user_id, key) for key in SEEDS}}

    def test_me_includes_default_preferences(self):
        self.assertEqual(self.client.get("/api/auth/me/").json()["preferences"], self.own_defaults())

    def test_shuffling_and_remembering_are_on_for_a_new_person(self):
        preferences = self.client.get("/api/auth/me/").json()["preferences"]
        for key in SEEDS:
            self.assertRegex(preferences[key], r"^\d{1,9}$", key)
        self.assertTrue(preferences["random_cards"])
        self.assertTrue(
            all(preferences[key] for key in ("own_unverified_practice", "own_unverified_exam", "own_unverified_cards"))
        )
        self.assertTrue(all(preferences[key] for key in ("track_practice", "track_exam", "track_cards")))

    def test_the_question_number_is_hidden_until_a_person_asks_for_it(self):
        keys = ("show_number_practice", "show_number_exam", "show_number_cards")
        preferences = self.client.get("/api/auth/me/").json()["preferences"]
        self.assertEqual([preferences[key] for key in keys], [False, False, False])
        self.assertEqual(self.patch({"show_number_exam": True}).status_code, 200)
        preferences = self.client.get("/api/auth/me/").json()["preferences"]
        self.assertEqual([preferences[key] for key in keys], [False, True, False])
        self.assertIn("show_number_cards", self.patch({"show_number_cards": "yes"}).json())

    def test_the_default_seed_is_stable_and_personal(self):
        self.assertEqual(default_seed("a", "mix_exam"), default_seed("a", "mix_exam"))
        self.assertNotEqual(default_seed("a", "mix_exam"), default_seed("b", "mix_exam"))
        self.assertNotEqual(default_seed("a", "mix_exam"), default_seed("a", "mix_cards"))

    def test_preferences_are_saved_partially_and_persist(self):
        response = self.patch({"page_size": 10, "reveal_solutions": True})
        self.assertEqual(response.status_code, 200)
        preferences = self.client.get("/api/auth/me/").json()["preferences"]
        self.assertEqual(
            (preferences["page_size"], preferences["reveal_solutions"], preferences["verified_only"]),
            (10, True, True),
        )

    def test_invalid_preferences_are_rejected(self):
        errors = self.patch(
            {"page_size": 7, "own_unverified_exam": "chaos", "reveal_solutions": "yes", "theme": "pink"}
        ).json()
        self.assertEqual(set(errors), {"page_size", "own_unverified_exam", "reveal_solutions", "theme"})
        self.assertEqual(self.client.get("/api/auth/me/").json()["preferences"], self.own_defaults())

    def test_pinned_exams_are_saved_per_user_and_come_back_in_me(self):
        self.assertEqual(self.patch({"pinned_exams": ["az-900", "dp-700"]}).status_code, 200)
        self.assertEqual(self.client.get("/api/auth/me/").json()["preferences"]["pinned_exams"], ["az-900", "dp-700"])
        self.assertEqual(self.patch({"page_size": 10}).json()["pinned_exams"], ["az-900", "dp-700"])
        self.assertEqual(self.patch({"pinned_exams": []}).json()["pinned_exams"], [])

    def test_exam_weights_are_saved_per_exam_and_empty_exams_are_dropped(self):
        self.assertEqual(self.client.get("/api/auth/me/").json()["preferences"]["exam_weights"], {})
        weights = {"az-900": {"1": 3, "2": 1.5}, "dp-700": {}}
        self.assertEqual(self.patch({"exam_weights": weights}).json()["exam_weights"], {"az-900": {"1": 3, "2": 1.5}})
        self.assertEqual(self.patch({"page_size": 10}).json()["exam_weights"], {"az-900": {"1": 3, "2": 1.5}})
        self.assertEqual(self.patch({"exam_weights": {}}).json()["exam_weights"], {})

    def test_exam_weights_reject_bad_shapes(self):
        too_many_areas = {"az-900": {str(n): 1 for n in range(61)}}
        for bad in (
            [],
            {"Bad Slug": {"1": 1}},
            {"az-900": [1]},
            {"az-900": {"x": 1}},
            {"az-900": {"1": -1}},
            {"az-900": {"1": "3"}},
            {"az-900": {"1": True}},
            {"az-900": {"1": 10**7}},
            too_many_areas,
        ):
            self.assertIn("exam_weights", self.patch({"exam_weights": bad}).json(), bad)

    def test_pinned_exams_must_be_a_short_list_of_different_slugs(self):
        for bad in ("az-900", ["az-900", "az-900"], ["Az 900"], [1], ["../etc"], ["a" * 121]):
            self.assertIn("pinned_exams", self.patch({"pinned_exams": bad}).json(), bad)

    def test_slugs_with_underscores_are_allowed_and_the_cap_is_50(self):
        self.assertEqual(self.patch({"pinned_exams": ["ai_900-a"]}).json()["pinned_exams"], ["ai_900-a"])
        for number in range(51):
            self.add_exam(f"e{number}", areas=["One"])
        self.assertIn("pinned_exams", self.patch({"pinned_exams": [f"e{n}" for n in range(51)]}).json())

    def test_deleted_exams_are_dropped_and_do_not_count_toward_the_cap(self):
        for number in range(50):
            self.add_exam(f"e{number}", areas=["One"])
        self.assertEqual(
            self.patch({"pinned_exams": ["az-900", "gone-1", "dp-700"]}).json()["pinned_exams"], ["az-900", "dp-700"]
        )
        pinned = [f"e{n}" for n in range(50)] + ["gone-2"]
        self.assertEqual(self.patch({"pinned_exams": pinned}).json()["pinned_exams"], pinned[:50])

    def test_anonymous_users_cannot_change_preferences(self):
        self.logout()
        self.assertEqual(self.patch({"page_size": 10}).status_code, 403)
