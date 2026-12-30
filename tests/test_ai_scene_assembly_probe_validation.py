"""Additional ffprobe validation failure tests; no paid APIs or real encoding."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import ai_scene_assembly


class AssemblyProbeValidationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        ai_scene_assembly.SCENE_DIR = root / "scenes"
        ai_scene_assembly.OUTPUT_DIR = root / "output"
        ai_scene_assembly.SCENE_DIR.mkdir()
        self.names = []
        for i in range(2):
            name = f"{i + 1:032x}.mp4"
            (ai_scene_assembly.SCENE_DIR / name).write_bytes(b"placeholder")
            self.names.append(name)

    def fake_ffmpeg_then_probe(self, probe_stdout):
        final_output_path = None
        def run(command, *args, **kwargs):
            nonlocal final_output_path
            if command[0] == "ffmpeg":
                final_output_path = Path(command[-1])
                final_output_path.write_bytes(b"partial mp4")
                return subprocess.CompletedProcess(command, 0, "", "")
            # Identify the final probe by the exact output path FFmpeg created,
            # not by temporary filename conventions.
            path = Path(command[-1])
            if path != final_output_path:
                valid_input = '{"format":{"duration":"4.5"},"streams":[{"codec_type":"video","width":320,"height":180}]}'
                return subprocess.CompletedProcess(command, 0, valid_input, "")
            return subprocess.CompletedProcess(command, 0, probe_stdout, "")
        return run

    def test_ffprobe_missing_video_stream_removes_output(self):
        payload = '{"format":{"duration":"9.0"},"streams":[]}'
        with patch("ai_scene_assembly.subprocess.run",
                   side_effect=self.fake_ffmpeg_then_probe(payload)):
            with self.assertRaisesRegex(ValueError, "no video stream"):
                ai_scene_assembly.assemble_ai_scenes(self.names)
        self.assertEqual(list(ai_scene_assembly.OUTPUT_DIR.glob("*.mp4")), [])

    def test_ffprobe_wrong_dimensions_removes_output(self):
        payload = '{"format":{"duration":"9.0"},"streams":[{"codec_type":"video","width":720,"height":1280}]}'
        with patch("ai_scene_assembly.subprocess.run",
                   side_effect=self.fake_ffmpeg_then_probe(payload)):
            with self.assertRaisesRegex(ValueError, "not 1080x1920"):
                ai_scene_assembly.assemble_ai_scenes(self.names)
        self.assertEqual(list(ai_scene_assembly.OUTPUT_DIR.glob("*.mp4")), [])

    def test_ffprobe_nonzero_exit_removes_output_and_normalizes_error(self):
        final_output_path = None

        def run(command, *args, **kwargs):
            nonlocal final_output_path
            if command[0] == "ffmpeg":
                final_output_path = Path(command[-1])
                final_output_path.write_bytes(b"partial mp4")
                return subprocess.CompletedProcess(command, 0, "", "")
            # Input probes happen before FFmpeg creates the final output.
            # Match the final probe against the exact path FFmpeg produced.
            if Path(command[-1]) != final_output_path:
                valid_input = '{"format":{"duration":"4.5"},"streams":[{"codec_type":"video","width":320,"height":180}]}'
                return subprocess.CompletedProcess(command, 0, valid_input, "")
            raise subprocess.CalledProcessError(1, command, stderr="probe failed")
        with patch("ai_scene_assembly.subprocess.run", side_effect=run):
            with self.assertRaisesRegex(ValueError, "ffprobe metadata validation failed"):
                ai_scene_assembly.assemble_ai_scenes(self.names)
        self.assertEqual(list(ai_scene_assembly.OUTPUT_DIR.glob("*.mp4")), [])

    def test_ffprobe_nan_duration_rejected_before_ffmpeg(self):
        payload = '{"format":{"duration":"NaN"},"streams":[{"codec_type":"video","width":320,"height":180}]}'
        with patch("ai_scene_assembly.subprocess.run", return_value=subprocess.CompletedProcess([], 0, payload, "")) as run:
            with self.assertRaisesRegex(ValueError, "invalid dimensions or duration"):
                ai_scene_assembly.assemble_ai_scenes(self.names)
        self.assertEqual(run.call_count, 1)
        self.assertTrue(all(call.args[0][0] == "ffprobe" for call in run.call_args_list))
        self.assertEqual(list(ai_scene_assembly.OUTPUT_DIR.glob("*.mp4")), [])

    def test_ffprobe_infinite_duration_rejected_before_ffmpeg(self):
        payload = '{"format":{"duration":"Infinity"},"streams":[{"codec_type":"video","width":320,"height":180}]}'
        with patch("ai_scene_assembly.subprocess.run", return_value=subprocess.CompletedProcess([], 0, payload, "")) as run:
            with self.assertRaisesRegex(ValueError, "invalid dimensions or duration"):
                ai_scene_assembly.assemble_ai_scenes(self.names)
        # Fail fast on the first invalid input; don't probe the next scene or run FFmpeg.
        self.assertEqual(run.call_count, 1)
        self.assertTrue(all(call.args[0][0] == "ffprobe" for call in run.call_args_list))
        self.assertEqual(list(ai_scene_assembly.OUTPUT_DIR.glob("*.mp4")), [])


    def test_ffprobe_malformed_stream_object_rejected_before_ffmpeg(self):
        payload = '{"format":{"duration":"4.5"},"streams":[null]}'
        with patch("ai_scene_assembly.subprocess.run",
                   return_value=subprocess.CompletedProcess([], 0, payload, "")) as run:
            with self.assertRaisesRegex(ValueError, "ffprobe metadata validation failed"):
                ai_scene_assembly.assemble_ai_scenes(self.names)
        self.assertEqual(run.call_count, 1)
        self.assertEqual(list(ai_scene_assembly.OUTPUT_DIR.glob("*.mp4")), [])

    def test_ffprobe_infinite_width_rejected_before_ffmpeg(self):
        payload = '{"format":{"duration":"4.5"},"streams":[{"codec_type":"video","width":Infinity,"height":1920}]}'
        with patch("ai_scene_assembly.subprocess.run",
                   return_value=subprocess.CompletedProcess([], 0, payload, "")) as run:
            with self.assertRaisesRegex(ValueError, "ffprobe metadata validation failed"):
                ai_scene_assembly.assemble_ai_scenes(self.names)
        self.assertEqual(run.call_count, 1)
        self.assertEqual(list(ai_scene_assembly.OUTPUT_DIR.glob("*.mp4")), [])


if __name__ == "__main__":
    unittest.main()
