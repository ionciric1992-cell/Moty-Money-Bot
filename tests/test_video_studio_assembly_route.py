"""Flask route integration tests for AI scene assembly and MP4 download.

Uses locally generated FFmpeg clips only. No Runway/OpenAI calls or paid generation.
"""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import app
import ai_scene_assembly
import video_editor


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),
                     "FFmpeg and ffprobe are required for route integration tests")
class VideoStudioAssemblyRouteTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.scene_dir = root / "ai_scenes"
        self.output_dir = root / "edited"
        self.scene_dir.mkdir()
        self.output_dir.mkdir()
        self.old_scene_dir = ai_scene_assembly.SCENE_DIR
        self.old_output_dir = ai_scene_assembly.OUTPUT_DIR
        self.old_editor_dir = video_editor.EDITED_DIR
        ai_scene_assembly.SCENE_DIR = self.scene_dir
        ai_scene_assembly.OUTPUT_DIR = self.output_dir
        video_editor.EDITED_DIR = self.output_dir
        self.names = []
        for index, color in enumerate(("red", "blue")):
            name = f"{index + 1:032x}.mp4"
            subprocess.run(
                ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                 "-f", "lavfi", "-i", f"color=c={color}:s=320x180:r=25",
                 "-t", "4.5", "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                 str(self.scene_dir / name)],
                capture_output=True, text=True, timeout=60, check=True,
            )
            self.names.append(name)
        app.app.config.update(TESTING=True, SECRET_KEY="route-test-secret",
                              SESSION_COOKIE_SECURE=False)
        self.client = app.app.test_client()
        with self.client.session_transaction() as session:
            session["app_authenticated"] = True
            session["csrf_token"] = "route-test-csrf"

    def tearDown(self):
        ai_scene_assembly.SCENE_DIR = self.old_scene_dir
        ai_scene_assembly.OUTPUT_DIR = self.old_output_dir
        video_editor.EDITED_DIR = self.old_editor_dir
        self.temp.cleanup()

    def test_post_assembles_real_mp4_then_downloads_it(self):
        response = self.client.post(
            "/video-studio/assemble-ai-scenes",
            data={"csrf_token": "route-test-csrf",
                  "scene_filenames": self.names},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/video-studio")
        files = list(self.output_dir.glob("*.mp4"))
        self.assertEqual(len(files), 1)
        with self.client.get("/video-studio", follow_redirects=True) as page:
            self.assertEqual(page.status_code, 200)
            self.assertIn(b"AI scenes assembled into final vertical MP4", page.data)
            self.assertIn(b"Download edited video", page.data)
        download = self.client.get(f"/video-studio/download/{files[0].name}")
        self.assertEqual(download.status_code, 200)
        self.assertEqual(download.mimetype, "video/mp4")
        self.assertIn("attachment", download.headers.get("Content-Disposition", ""))
        self.assertGreater(len(download.data), 0)

    def test_invalid_scene_request_shows_error_and_creates_no_output(self):
        (self.scene_dir / self.names[0]).write_bytes(b"broken input")
        response = self.client.post(
            "/video-studio/assemble-ai-scenes",
            data={"csrf_token": "route-test-csrf",
                  "scene_filenames": self.names},
        )
        self.assertEqual(response.status_code, 302)
        self.assertFalse(list(self.output_dir.glob("*.mp4")))
        page = self.client.get("/video-studio", follow_redirects=True)
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"ffprobe metadata validation failed", page.data)
        self.assertNotIn(b"AI scenes assembled into final vertical MP4", page.data)


    def test_unauthenticated_user_cannot_assemble_or_download(self):
        client = app.app.test_client()
        post = client.post(
            "/video-studio/assemble-ai-scenes",
            data={"csrf_token": "any", "scene_filenames": self.names},
        )
        self.assertEqual(post.status_code, 302)
        self.assertIn("/app-login", post.headers["Location"])
        download = client.get("/video-studio/download/" + self.names[0])
        self.assertEqual(download.status_code, 302)
        self.assertIn("/app-login", download.headers["Location"])
        self.assertFalse(list(self.output_dir.glob("*.mp4")))

    def test_invalid_csrf_token_blocks_assembly_route(self):
        response = self.client.post(
            "/video-studio/assemble-ai-scenes",
            data={"csrf_token": "wrong-token",
                  "scene_filenames": self.names},
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(list(self.output_dir.glob("*.mp4")))

    def test_download_route_rejects_symlink_outside_edited_dir(self):
        outside = Path(self.temp.name) / "outside.mp4"
        outside.write_bytes(b"not a real video, but must not be served")
        symlink_name = "f" * 32 + ".mp4"
        (self.output_dir / symlink_name).symlink_to(outside)
        response = self.client.get("/video-studio/download/" + symlink_name)
        self.assertEqual(response.status_code, 404)
        self.assertNotIn(b"not a real video", response.data)

    def test_missing_csrf_token_blocks_assembly_route(self):
        response = self.client.post(
            "/video-studio/assemble-ai-scenes",
            data={"scene_filenames": self.names},
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(list(self.output_dir.glob("*.mp4")))


if __name__ == "__main__":
    unittest.main()
