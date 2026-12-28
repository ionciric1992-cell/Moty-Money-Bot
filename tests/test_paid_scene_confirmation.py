import time
import unittest
from unittest.mock import patch

import app


class PaidSceneConfirmationTests(unittest.TestCase):
    def setUp(self):
        app.app.config.update(TESTING=True, SECRET_KEY="test-secret", SESSION_COOKIE_SECURE=False)
        self.client = app.app.test_client()
        with self.client.session_transaction() as session:
            session["app_authenticated"] = True
            session["csrf_token"] = "csrf-test"

    def post_scene(self, token=None):
        data = {"csrf_token": "csrf-test"}
        if token:
            data["confirmation_token"] = token
        return self.client.post("/video-studio/generate-scene", data=data)

    def add_confirmation(self, token="one-use-token", prompt="fashion scene", duration=5):
        with self.client.session_transaction() as session:
            session["pending_runway_confirmations"] = {
                token: {
                    "prompt": prompt,
                    "duration_seconds": duration,
                    "estimated_cost_usd": 1.0,
                    "created_at": int(time.time()),
                }
            }

    def test_direct_post_without_server_confirmation_is_blocked(self):
        with patch.object(app.ai_scene_render, "generate_vertical_scene") as generate:
            self.post_scene()
        generate.assert_not_called()

    def test_cost_over_cap_is_blocked_before_provider_call(self):
        self.add_confirmation()
        with patch.object(app.ai_scene_render.runway_video, "estimate_job_cost", return_value=3.01), \
             patch.object(app.ai_scene_render, "generate_vertical_scene") as generate:
            self.post_scene("one-use-token")
        generate.assert_not_called()

    def test_confirmation_is_one_time_and_replay_is_blocked(self):
        self.add_confirmation()
        with patch.object(app.ai_scene_render, "generate_vertical_scene", return_value={
            "filename": "scene.mp4", "estimated_cost_usd": 1.0
        }) as generate:
            self.post_scene("one-use-token")
            self.post_scene("one-use-token")
        self.assertEqual(generate.call_count, 1)

    def test_expired_confirmation_is_blocked(self):
        self.add_confirmation()
        with self.client.session_transaction() as session:
            pending = session["pending_runway_confirmations"]
            pending["one-use-token"]["created_at"] = int(time.time()) - 901
            session["pending_runway_confirmations"] = pending
        with patch.object(app.ai_scene_render, "generate_vertical_scene") as generate:
            self.post_scene("one-use-token")
        generate.assert_not_called()


if __name__ == "__main__":
    unittest.main()
