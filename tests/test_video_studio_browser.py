"""Browser smoke test for the AI scene assembly and download UI.

Runs a local Flask test server with synthetic AI-scene filenames. It never calls
Runway/OpenAI and uses a tiny synthetic MP4 only for the download response.
"""
import os
import tempfile
import threading
import unittest
from pathlib import Path

from werkzeug.serving import make_server
from playwright.sync_api import sync_playwright

import app


class VideoStudioBrowserSmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original_app_username = os.environ.get('APP_USERNAME')
        cls.original_app_password = os.environ.get('APP_PASSWORD')
        os.environ['APP_USERNAME'] = 'browser-user'
        os.environ['APP_PASSWORD'] = 'browser-password'
        cls.temp_dir = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp_dir.name)
        cls.scene_dir = cls.root / "ai_scenes"
        cls.edited_dir = cls.root / "edited"
        cls.scene_dir.mkdir()
        cls.edited_dir.mkdir()

        # Fake scene files are listing fixtures only; no provider generation.
        (cls.scene_dir / "scene-one.mp4").write_bytes(b"synthetic-scene-1")
        (cls.scene_dir / "scene-two.mp4").write_bytes(b"synthetic-scene-2")
        final_name = "a" * 32 + ".mp4"
        (cls.edited_dir / final_name).write_bytes(b"synthetic-final-mp4")

        cls.original_scene_dir = app.ai_scene_render.SCENE_DIR
        cls.original_edited_dir = app.video_editor.EDITED_DIR
        app.ai_scene_render.SCENE_DIR = cls.scene_dir
        app.video_editor.EDITED_DIR = cls.edited_dir
        app.ai_scene_render.list_ai_scenes = lambda: [
            {"filename": "scene-one.mp4", "size": 16},
            {"filename": "scene-two.mp4", "size": 16},
        ]
        app.video_editor.list_edited_videos = lambda: [
            {"filename": final_name, "size": 20}
        ]

        app.app.config.update(TESTING=True, SECRET_KEY="browser-test-secret",
                              SESSION_COOKIE_SECURE=False)
        cls.server = make_server("127.0.0.1", 0, app.app)
        cls.port = cls.server.server_port
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join(timeout=5)
        app.ai_scene_render.SCENE_DIR = cls.original_scene_dir
        app.video_editor.EDITED_DIR = cls.original_edited_dir
        cls.temp_dir.cleanup()
        if cls.original_app_username is None:
            os.environ.pop('APP_USERNAME', None)
        else:
            os.environ['APP_USERNAME'] = cls.original_app_username
        if cls.original_app_password is None:
            os.environ.pop('APP_PASSWORD', None)
        else:
            os.environ['APP_PASSWORD'] = cls.original_app_password

    def test_video_studio_scene_selection_assembly_and_download_ui(self):
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page()

            # Authenticate through the app's own login form with isolated test-only creds.
            page.goto(f"http://127.0.0.1:{self.port}/video-studio")
            self.assertIn("/app-login", page.url)
            page.locator('input[name="username"]').fill("browser-user")
            page.locator('input[name="password"]').fill("browser-password")
            page.get_by_role("button", name="Log in").click()
            page.wait_for_url("**/")
            page.goto(f"http://127.0.0.1:{self.port}/video-studio")

            self.assertTrue(page.get_by_text("Assemble AI scenes into one TikTok video").is_visible())
            boxes = page.locator('input[name="scene_filenames"]')
            self.assertEqual(boxes.count(), 2)
            boxes.nth(0).check()
            boxes.nth(1).check()
            self.assertTrue(page.get_by_role("button", name="Assemble selected scenes").is_visible())
            assembly_form = page.locator("#ai-scene-assembly-form")
            self.assertEqual(assembly_form.get_attribute("action"), "/video-studio/assemble-ai-scenes")
            self.assertIn("No AI generation or extra provider cost", assembly_form.get_attribute("onsubmit"))

            download = page.get_by_role("link", name="Download edited video")
            self.assertTrue(download.is_visible())
            with page.expect_download() as download_event:
                download.click()
            item = download_event.value
            self.assertEqual(item.suggested_filename, "browser-smoke-final.mp4")
            browser.close()


if __name__ == "__main__":
    unittest.main()
