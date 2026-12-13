import shutil
import subprocess
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

import video_editor


@unittest.skipUnless(
    shutil.which("ffmpeg") and shutil.which("ffprobe"),
    "FFmpeg and ffprobe are required for montage integration tests",
)
class AIMontagePairwiseIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.upload_dir = self.root / "uploads"
        self.edited_dir = self.root / "edited"
        self.upload_dir.mkdir()
        self.edited_dir.mkdir()
        self.filename = f"{uuid.uuid4().hex}.mp4"
        self.source_path = self.upload_dir / self.filename

        subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i",
                "testsrc2=size=320x180:rate=30:duration=5",
                "-f", "lavfi", "-i",
                "sine=frequency=440:sample_rate=48000:duration=5",
                "-shortest", "-c:v", "libx264", "-preset", "ultrafast",
                "-pix_fmt", "yuv420p", "-c:a", "aac", str(self.source_path),
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=60,
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def _run_montage(self, segment_count):
        starts = [0.0, 0.9, 1.8, 2.7, 3.6][:segment_count]
        segments = [
            {"start": start, "end": start + 0.7, "caption": f"Distinct moment {i + 1}"}
            for i, start in enumerate(starts)
        ]
        with (
            patch.object(video_editor, "UPLOAD_DIR", self.upload_dir),
            patch.object(video_editor, "EDITED_DIR", self.edited_dir),
        ):
            result = video_editor.create_ai_edited_video(self.filename, segments)

        output_path = Path(result["output_path"])
        self.assertTrue(output_path.is_file())
        self.assertGreater(output_path.stat().st_size, 0)
        self.assertEqual(result["segments_used"], segment_count)
        self.assertEqual(result["format"], "MP4")
        self.assertEqual(result["width"], 1080)
        self.assertEqual(result["height"], 1920)
        self.assertTrue(self.source_path.is_file(), "Original source must remain untouched")

        probe = subprocess.run(
            [
                "ffprobe", "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=width,height,r_frame_rate",
                "-of", "default=noprint_wrappers=1", str(output_path),
            ],
            check=True,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertIn("width=1080", probe.stdout)
        self.assertIn("height=1920", probe.stdout)
        self.assertIn("r_frame_rate=30/1", probe.stdout)

        duration, has_audio = video_editor._probe_video(output_path)
        self.assertTrue(has_audio)
        expected_duration = segment_count * 0.7 - (segment_count - 1) * 0.2
        self.assertAlmostEqual(duration, expected_duration, delta=0.7)

        leftovers = [
            path.name for path in self.edited_dir.iterdir()
            if ".segment" in path.name or ".merge" in path.name or ".caption" in path.name
        ]
        self.assertEqual(leftovers, [], "Temporary montage files must be cleaned up")
        return result

    def test_two_segment_ai_montage(self):
        self._run_montage(2)

    def test_five_segment_ai_montage(self):
        self._run_montage(5)


if __name__ == "__main__":
    unittest.main()
