"""Failure-path tests for assembly cleanup; no provider calls or real encoding."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import ai_scene_assembly


class AssemblyFailureCleanupTests(unittest.TestCase):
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
            (ai_scene_assembly.SCENE_DIR / name).write_bytes(b"synthetic-valid-input-placeholder")
            self.names.append(name)

    def fake_ffmpeg_then_fail_probe(self, *args, **kwargs):
        command = args[0]
        if command[0] == "ffmpeg":
            self.final_output_path = Path(command[-1])
            self.final_output_path.write_bytes(b"partial output")
            return subprocess.CompletedProcess(command, 0, "", "")
        if Path(command[-1]) != self.final_output_path:
            valid_input = '{"format":{"duration":"4.5"},"streams":[{"codec_type":"video","width":320,"height":180}]}'
            return subprocess.CompletedProcess(command, 0, valid_input, "")
        raise subprocess.TimeoutExpired(command, timeout=30)

    def test_ffprobe_timeout_removes_partial_mp4_and_preserves_unrelated_mp4(self):
        ai_scene_assembly.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        unrelated = ai_scene_assembly.OUTPUT_DIR / "existing-user-video.mp4"
        unrelated.write_bytes(b"must not be deleted by this assembly")

        with patch("ai_scene_assembly.subprocess.run", side_effect=self.fake_ffmpeg_then_fail_probe):
            with self.assertRaisesRegex(ValueError, "ffprobe metadata validation failed"):
                ai_scene_assembly.assemble_ai_scenes(self.names)

        self.assertFalse(any(p.name.startswith(".") and p.name.endswith(".tmp.mp4")
                             for p in ai_scene_assembly.OUTPUT_DIR.iterdir()))
        self.assertEqual(unrelated.read_bytes(), b"must not be deleted by this assembly")
        self.assertEqual([p.name for p in ai_scene_assembly.OUTPUT_DIR.glob("*.mp4")],
                         ["existing-user-video.mp4"])

    def test_parallel_assemblies_use_isolated_temp_and_final_paths(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        ai_scene_assembly.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        ffmpeg_barrier = Barrier(2)
        seen_temp_paths = []
        seen_lock = __import__("threading").Lock()

        def fake_run(command, *args, **kwargs):
            self.assertEqual(command[0], "ffmpeg")
            temp_path = Path(command[-1])
            with seen_lock:
                seen_temp_paths.append(temp_path)
            temp_path.write_bytes(b"complete synthetic mp4")
            ffmpeg_barrier.wait(timeout=10)
            return subprocess.CompletedProcess(command, 0, "", "")

        with patch("ai_scene_assembly._validate_scene_inputs"):
            with patch("ai_scene_assembly._probe",
                       return_value=(9.0, 1080, 1920)):
                with patch("ai_scene_assembly.subprocess.run", side_effect=fake_run):
                    with ThreadPoolExecutor(max_workers=2) as pool:
                        results = list(pool.map(
                            lambda _index: ai_scene_assembly.assemble_ai_scenes(self.names),
                            range(2),
                        ))

        final_paths = [result["path"] for result in results]
        self.assertEqual(len(set(final_paths)), 2)
        self.assertEqual(len(set(seen_temp_paths)), 2)
        self.assertTrue(all(path.is_file() for path in final_paths))
        self.assertFalse(any(path.name.startswith(".") and path.name.endswith(".tmp.mp4")
                             for path in ai_scene_assembly.OUTPUT_DIR.iterdir()))


    def test_atomic_publish_failure_removes_temp_and_never_exposes_final_mp4(self):
        ai_scene_assembly.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        unrelated = ai_scene_assembly.OUTPUT_DIR / "existing-user-video.mp4"
        unrelated.write_bytes(b"must survive failed atomic publish")

        def fake_ffmpeg(command, *args, **kwargs):
            temp_path = Path(command[-1])
            temp_path.write_bytes(b"validated synthetic output")
            return subprocess.CompletedProcess(command, 0, "", "")

        with patch("ai_scene_assembly._validate_scene_inputs"):
            with patch("ai_scene_assembly._probe",
                       return_value=(9.0, 1080, 1920)):
                with patch("ai_scene_assembly.subprocess.run", side_effect=fake_ffmpeg):
                    with patch.object(Path, "replace", side_effect=OSError("publish failed")):
                        with self.assertRaisesRegex(OSError, "publish failed"):
                            ai_scene_assembly.assemble_ai_scenes(self.names)

        self.assertFalse(any(p.name.startswith(".") and p.name.endswith(".tmp.mp4")
                             for p in ai_scene_assembly.OUTPUT_DIR.iterdir()))
        self.assertEqual(unrelated.read_bytes(), b"must survive failed atomic publish")
        self.assertEqual([p.name for p in ai_scene_assembly.OUTPUT_DIR.glob("*.mp4")],
                         ["existing-user-video.mp4"])


    def fake_ffmpeg_timeout(self, *args, **kwargs):
        command = args[0]
        if command[0] == "ffprobe":
            valid_input = '{"format":{"duration":"4.5"},"streams":[{"codec_type":"video","width":320,"height":180}]}'
            return subprocess.CompletedProcess(command, 0, valid_input, "")
        self.final_output_path = Path(command[-1])
        self.final_output_path.write_bytes(b"partial output")
        raise subprocess.TimeoutExpired(command, timeout=ai_scene_assembly.FFMPEG_TIMEOUT)

    def test_ffmpeg_timeout_removes_partial_mp4(self):
        with patch("ai_scene_assembly.subprocess.run", side_effect=self.fake_ffmpeg_timeout):
            with self.assertRaisesRegex(ValueError, "FFmpeg assembly or final video validation failed"):
                ai_scene_assembly.assemble_ai_scenes(self.names)
        self.assertEqual(list(ai_scene_assembly.OUTPUT_DIR.glob("*.mp4")), [])

    def fake_ffmpeg_then_invalid_probe_json(self, *args, **kwargs):
        command = args[0]
        if command[0] == "ffmpeg":
            Path(command[-1]).write_bytes(b"partial output")
            return subprocess.CompletedProcess(command, 0, "", "")
        if not (Path(command[-1]).parent == ai_scene_assembly.OUTPUT_DIR and Path(command[-1]).name.startswith('.') and Path(command[-1]).name.endswith('.tmp.mp4')):
            valid_input = '{"format":{"duration":"4.5"},"streams":[{"codec_type":"video","width":320,"height":180}]}'
            return subprocess.CompletedProcess(command, 0, valid_input, "")
        return subprocess.CompletedProcess(command, 0, "{broken json", "")

    def test_invalid_ffprobe_json_removes_output(self):
        with patch("ai_scene_assembly.subprocess.run", side_effect=self.fake_ffmpeg_then_invalid_probe_json):
            with self.assertRaisesRegex(ValueError, "ffprobe metadata validation failed"):
                ai_scene_assembly.assemble_ai_scenes(self.names)
        self.assertEqual(list(ai_scene_assembly.OUTPUT_DIR.glob("*.mp4")), [])


if __name__ == "__main__":
    unittest.main()
