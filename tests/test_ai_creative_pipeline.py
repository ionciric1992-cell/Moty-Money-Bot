"""Non-paid smoke test for the AI scene -> assembly -> downloadable MP4 path."""
import tempfile
import unittest
import re
from pathlib import Path
from unittest.mock import patch

import ai_scene_assembly
import ai_scene_render
import runway_video
import video_editor


class AICreativePipelineSmokeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        output_dir = Path(self.temp.name)
        ai_scene_render.SCENE_DIR = output_dir / "ai_scenes"
        ai_scene_assembly.SCENE_DIR = output_dir / "ai_scenes"
        ai_scene_assembly.OUTPUT_DIR = output_dir / "edited"
        video_editor.EDITED_DIR = output_dir / "edited"
        video_editor.UPLOAD_DIR = output_dir / "uploads"

    def test_two_mocked_runway_scenes_assemble_and_are_downloadable(self):
        def fake_download(url, destination):
            Path(destination).write_bytes(b"mock-runway-video")

        def fake_ffmpeg(command, **kwargs):
            Path(command[-1]).write_bytes(b"mock-rendered-mp4")

        with patch.object(runway_video, "estimate_job_cost", return_value=0.52), \
             patch.object(runway_video, "start_text_to_video", side_effect=["task-a", "task-b"]) as start, \
             patch.object(runway_video, "wait_for_task", side_effect=["https://mock/a.mp4", "https://mock/b.mp4"]), \
             patch.object(runway_video, "download_output", side_effect=fake_download), \
             patch("ai_scene_render.subprocess.run", side_effect=fake_ffmpeg), \
             patch("ai_scene_assembly.subprocess.run", side_effect=fake_ffmpeg), \
             patch("ai_scene_assembly._probe", side_effect=lambda path: (4.8, 320, 180) if Path(path).parent == ai_scene_assembly.SCENE_DIR else (9.6, 1080, 1920)):
            first = ai_scene_render.generate_vertical_scene("Fashion scene one", duration=5)
            second = ai_scene_render.generate_vertical_scene("Fashion scene two", duration=5)
            assembled = ai_scene_assembly.assemble_ai_scenes(
                [first["filename"], second["filename"]]
            )

        self.assertEqual(start.call_count, 2)
        self.assertEqual(assembled["scenes_used"], 2)
        self.assertEqual((assembled["width"], assembled["height"]), (1080, 1920))
        self.assertTrue(Path(assembled["path"]).is_file())
        self.assertEqual({item["filename"] for item in ai_scene_render.list_ai_scenes()}, {first["filename"], second["filename"]})
        self.assertNotIn(assembled["filename"], {item["filename"] for item in ai_scene_render.list_ai_scenes()})
        self.assertEqual(video_editor.get_edited_video(assembled["filename"]), Path(assembled["path"]))
        self.assertIn(assembled["filename"], {item["filename"] for item in video_editor.list_edited_videos()})


    def test_video_studio_lists_and_downloads_assembled_mp4(self):
        import video_upload

        video_upload.UPLOAD_DIR = Path(self.temp.name) / "uploads"
        video_editor.UPLOAD_DIR = video_upload.UPLOAD_DIR
        video_editor.EDITED_DIR = Path(self.temp.name) / "edited"

        # Configure all storage paths before importing app.py, whose module-level
        # initialization creates upload/editor directories immediately.
        import video_upload
        video_upload.UPLOAD_DIR = Path(self.temp.name) / "uploads"
        video_editor.UPLOAD_DIR = video_upload.UPLOAD_DIR
        video_editor.EDITED_DIR = Path(self.temp.name) / "edited"
        with patch.dict("os.environ", {"APP_DATA_DIR": self.temp.name}):
            import app as flask_app
        flask_app.DATA_DIR = Path(self.temp.name)
        flask_app.TOKEN_FILE = flask_app.DATA_DIR / "tiktok_tokens.json"

        filename = "a" * 32 + ".mp4"
        output = Path(self.temp.name) / "edited" / filename
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(b"verified-mp4-content")
        ai_scene_render.SCENE_DIR.mkdir(parents=True, exist_ok=True)
        scene_names = ["b" * 32 + ".mp4", "c" * 32 + ".mp4"]
        for scene_name in scene_names:
            (ai_scene_render.SCENE_DIR / scene_name).write_bytes(b"synthetic-ai-scene")

        flask_app.app.secret_key = "ci-test-secret"
        client = flask_app.app.test_client()
        with patch.dict("os.environ", {"APP_USERNAME": "ci-user", "APP_PASSWORD": "ci-pass"}):
            login_page = client.get("/app-login")
            match = re.search(rb'name="csrf_token"\s+value="([^"]+)"', login_page.data)
            self.assertIsNotNone(match)
            login = client.post("/app-login", data={
                "csrf_token": match.group(1).decode(),
                "username": "ci-user",
                "password": "ci-pass",
            })
            self.assertEqual(login.status_code, 302)

        studio = client.get("/video-studio")
        self.assertEqual(studio.status_code, 200)
        self.assertIn(filename.encode(), studio.data)
        self.assertIn(b"Maximum 3 scenes per assembly.", studio.data)
        self.assertIn(b"Select 2 or 3 AI scene clips.", studio.data)
        self.assertIn(b"assemble-ai-scenes", studio.data)
        for scene_name in scene_names:
            self.assertIn(scene_name.encode(), studio.data)
        assembly_section = studio.data.split(b"Assemble AI scenes into one TikTok video", 1)[1].split(b"Edited Vertical Videos", 1)[0]
        self.assertNotIn(filename.encode(), assembly_section)

        download = client.get(f"/video-studio/download/{filename}")
        self.assertEqual(download.status_code, 200)
        self.assertEqual(download.data, b"verified-mp4-content")
        self.assertIn("attachment", download.headers.get("Content-Disposition", ""))

if __name__ == "__main__":
    unittest.main()
