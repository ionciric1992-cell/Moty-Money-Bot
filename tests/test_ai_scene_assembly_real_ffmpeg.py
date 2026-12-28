"""Integration tests for actual FFmpeg/ffprobe AI scene assembly.

These tests use synthetic color clips only; they never call Runway or any paid provider.
"""
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import ai_scene_assembly


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),
                     "FFmpeg and ffprobe are required for integration tests")
class RealFFmpegAssemblyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        ai_scene_assembly.SCENE_DIR = root / "ai_scenes"
        ai_scene_assembly.OUTPUT_DIR = root / "edited"
        ai_scene_assembly.SCENE_DIR.mkdir()
        self.names = []
        for index, color in enumerate(("red", "blue")):
            name = f"{index + 1:032x}.mp4"
            path = ai_scene_assembly.SCENE_DIR / name
            subprocess.run(
                ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                 "-f", "lavfi", "-i", f"color=c={color}:s=320x180:r=25",
                 "-t", "4.5", "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                 str(path)],
                capture_output=True, text=True, timeout=60, check=True,
            )
            self.names.append(name)

    def test_real_ffmpeg_assembles_valid_vertical_mp4_and_decodes(self):
        result = ai_scene_assembly.assemble_ai_scenes(self.names)
        output = Path(result["path"])
        self.assertTrue(output.is_file())
        self.assertGreater(output.stat().st_size, 0)
        self.assertEqual((result["width"], result["height"]), (1080, 1920))
        self.assertEqual(result["scenes_used"], 2)
        self.assertGreaterEqual(result["duration_seconds"], 8.0)
        self.assertLessEqual(result["duration_seconds"], 10.0)
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries",
             "format=duration:stream=codec_name,width,height",
             "-of", "json", str(output)],
            capture_output=True, text=True, timeout=30, check=True,
        )
        metadata = json.loads(probe.stdout)
        video = next(s for s in metadata["streams"] if s["codec_name"] == "h264")
        self.assertEqual((video["width"], video["height"]), (1080, 1920))
        decode = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(output), "-f", "null", "-"],
            capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(decode.returncode, 0, decode.stderr)

    def test_corrupt_mp4_input_fails_and_partial_output_is_removed(self):
        (ai_scene_assembly.SCENE_DIR / self.names[0]).write_bytes(b"not a valid mp4")
        with self.assertRaisesRegex(ValueError, "assembly or final video validation failed"):
            ai_scene_assembly.assemble_ai_scenes(self.names)
        self.assertFalse(list(ai_scene_assembly.OUTPUT_DIR.glob("*.mp4")))


if __name__ == "__main__":
    unittest.main()
