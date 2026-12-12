import unittest

from flask import Flask
from auth import register_auth


class AuthSecurityTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.secret_key = "test-secret-key"
        register_auth(self.app)

        @self.app.route("/change", methods=["POST"])
        def change():
            return "changed", 200

        self.client = self.app.test_client()

    def _authenticated_session(self):
        with self.client.session_transaction() as session:
            session["app_authenticated"] = True
            session["csrf_token"] = "test-csrf-token"

    def test_post_without_csrf_token_is_rejected(self):
        self._authenticated_session()
        response = self.client.post("/change")
        self.assertEqual(response.status_code, 400)

    def test_post_with_valid_csrf_token_is_accepted(self):
        self._authenticated_session()
        response = self.client.post(
            "/change", data={"csrf_token": "test-csrf-token"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_data(as_text=True), "changed")

    def test_logout_requires_post(self):
        self._authenticated_session()
        response = self.client.get("/app-logout")
        self.assertEqual(response.status_code, 405)

    def test_logout_post_requires_csrf_token(self):
        self._authenticated_session()
        response = self.client.post("/app-logout")
        self.assertEqual(response.status_code, 400)

    def test_logout_post_with_csrf_token_clears_session(self):
        self._authenticated_session()
        response = self.client.post(
            "/app-logout", data={"csrf_token": "test-csrf-token"}
        )
        self.assertEqual(response.status_code, 302)
        with self.client.session_transaction() as session:
            self.assertNotIn("app_authenticated", session)


if __name__ == "__main__":
    unittest.main()
