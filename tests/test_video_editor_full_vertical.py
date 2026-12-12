import json
import subprocess
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

import video_editor


class FullVerticalVideoTests(unittest.TestCase):
    def test_create_vertical_video_preserves_audio_and_portrait_format(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            uploads = root / "uploads"
            edited = root / "edited"
            uploads.mkdir()
            edited.mkdir()

            filename = uuid.uuid4().hex + ".mp4"
            source = uploads / filename
            subprocess.run(
                [
                    "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                    "-f", "lavfi", "-i", "testsrc2=size=568x320:rate=30",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000",
                    "-t", "2", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", str(source),
                ],
                check=True,
                timeout=30,
            )

            with patch.object(video_editor, "UPLOAD_DIR", uploads), patch.object(
                video_editor, "EDITED_DIR", edited
            ):
                result = video_editor.create_vertical_video(filename)
                output = video_editor.get_edited_video(result["edited_filename"])
                probe = subprocess.run(
                    [
                        "ffprobe", "-v", "error", "-show_entries",
                        "stream=codec_type,width,height", "-of", "json",
                        str(output),
                    ],
                    capture_output=True, text=True, check=True, timeout=30,
                )
                streams = json.loads(probe.stdout)["streams"]
                video = next(s for s in streams if s["codec_type"] == "video")
                self.assertEqual((video["width"], video["height"]), (1080, 1920))
                self.assertTrue(any(s["codec_type"] == "audio" for s in streams))
                self.assertEqual(result["fps"], 30)
                self.assertGreater(output.stat().st_size, 0)
                self.assertTrue(source.is_file(), "Original upload must be preserved")

    def test_bulk_delete_removes_only_generated_mp4_outputs(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            uploads = root / "uploads"
            edited = root / "edited"
            uploads.mkdir()
            edited.mkdir()

            original = uploads / (uuid.uuid4().hex + ".mp4")
            original.write_bytes(b"original")
            generated = edited / (uuid.uuid4().hex + ".mp4")
            generated.write_bytes(b"edited")
            unrelated = edited / "keep.tmp"
            unrelated.write_text("keep", encoding="utf-8")

            with patch.object(video_editor, "UPLOAD_DIR", uploads), patch.object(
                video_editor, "EDITED_DIR", edited
            ):
                result = video_editor.delete_all_edited_videos()

            self.assertEqual(result["deleted_count"], 1)
            self.assertEqual(result["errors"], [])
            self.assertTrue(original.is_file())
            self.assertFalse(generated.exists())
            self.assertTrue(unrelated.is_file())


if __name__ == "__main__":
    unittest.main()
