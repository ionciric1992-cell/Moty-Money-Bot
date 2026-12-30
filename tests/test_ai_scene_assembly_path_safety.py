"""Regression checks for assembly source/output/temp-file preservation."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import ai_scene_assembly


class AssemblyPathSafetyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        ai_scene_assembly.SCENE_DIR = root / "scenes"
        ai_scene_assembly.OUTPUT_DIR = root / "edited"
        ai_scene_assembly.SCENE_DIR.mkdir()
        ai_scene_assembly.OUTPUT_DIR.mkdir()
        self.names = []
        self.original_bytes = []
        for i in range(2):
            name = f"{i + 1:032x}.mp4"
            payload = f"source-scene-{i}".encode()
            (ai_scene_assembly.SCENE_DIR / name).write_bytes(payload)
            self.names.append(name)
            self.original_bytes.append(payload)

    def _probe_success(self, command, **kwargs):
        if command[0] == "ffprobe":
            path = Path(command[-1])
            if self._input_probe_count < 2:
                self._input_probe_count += 1
                payload = {"format": {"duration": "4.5"}, "streams": [
                    {"codec_type": "video", "width": 320, "height": 180}]}
            else:
                payload = {"format": {"duration": "9.0"}, "streams": [
                    {"codec_type": "video", "width": 1080, "height": 1920}]}
            return subprocess.CompletedProcess(command, 0, json.dumps(payload), "")
        raise AssertionError("Unexpected command")

    def test_failed_ffmpeg_preserves_sources_existing_mp4_and_cleans_temp_dir(self):
        self._input_probe_count = 0
        existing = ai_scene_assembly.OUTPUT_DIR / "already-there.mp4"
        existing.write_bytes(b"keep-this-existing-video")
        before_temp_dirs = set(Path(tempfile.gettempdir()).glob("moty-ai-assembly-*"))

        def run(command, **kwargs):
            if command[0] == "ffprobe":
                return self._probe_success(command, **kwargs)
            Path(command[-1]).write_bytes(b"partial-new-output")
            raise subprocess.CalledProcessError(1, command, stderr="synthetic encode failure")

        with patch("ai_scene_assembly.subprocess.run", side_effect=run):
            with self.assertRaisesRegex(ValueError, "FFmpeg assembly or final video validation failed"):
                ai_scene_assembly.assemble_ai_scenes(self.names)

        self.assertEqual(existing.read_bytes(), b"keep-this-existing-video")
        self.assertEqual([ (ai_scene_assembly.SCENE_DIR / n).read_bytes()
                           for n in self.names ], self.original_bytes)
        self.assertEqual(list(ai_scene_assembly.OUTPUT_DIR.glob("*.mp4")), [existing])
        after_temp_dirs = set(Path(tempfile.gettempdir()).glob("moty-ai-assembly-*"))
        self.assertEqual(after_temp_dirs, before_temp_dirs)

    def test_preflight_failure_preserves_sources_and_existing_output(self):
        self._input_probe_count = 0
        existing = ai_scene_assembly.OUTPUT_DIR / "previous.mp4"
        existing.write_bytes(b"previous-good-video")
        def run(command, **kwargs):
            payload = {"format": {"duration": "NaN"}, "streams": [
                {"codec_type": "video", "width": 320, "height": 180}]}
            return subprocess.CompletedProcess(command, 0, json.dumps(payload), "")

        with patch("ai_scene_assembly.subprocess.run", side_effect=run):
            with self.assertRaisesRegex(ValueError, "invalid dimensions or duration"):
                ai_scene_assembly.assemble_ai_scenes(self.names)

        self.assertEqual(existing.read_bytes(), b"previous-good-video")
        self.assertEqual([ (ai_scene_assembly.SCENE_DIR / n).read_bytes()
                           for n in self.names ], self.original_bytes)
        self.assertEqual(list(ai_scene_assembly.OUTPUT_DIR.glob("*.mp4")), [existing])


if __name__ == "__main__":
    unittest.main()
