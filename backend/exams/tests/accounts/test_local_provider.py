from exams.tests.support import StorageTestCase


class LocalProviderTests(StorageTestCase):
    def test_the_config_names_the_provider_and_has_no_external_sign_in(self):
        self.assertEqual(self.client.get("/api/auth/config/").json(), {"auth_mode": "local"})
        self.assertEqual(self.client.get("/api/auth/entra/login/").status_code, 404)
