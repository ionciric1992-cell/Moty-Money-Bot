import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import ai_scene_assembly


class SceneAssemblyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        ai_scene_assembly.SCENE_DIR = Path(self.temp.name) / "ai_scenes"
        ai_scene_assembly.OUTPUT_DIR = Path(self.temp.name) / "edited"
        ai_scene_assembly.SCENE_DIR.mkdir(parents=True, exist_ok=True)
        self.names = []
        for _ in range(2):
            name = "a" * 32 + ".mp4" if not self.names else "b" * 32 + ".mp4"
            (ai_scene_assembly.SCENE_DIR / name).write_bytes(b"scene")
            self.names.append(name)

    def test_requires_two_to_three_scenes(self):
        with self.assertRaises(ValueError):
            ai_scene_assembly.assemble_ai_scenes([self.names[0]])
        with self.assertRaises(ValueError):
            ai_scene_assembly.assemble_ai_scenes(self.names * 2)

    def test_rejects_duplicate_scene(self):
        with self.assertRaisesRegex(ValueError, "twice"):
            ai_scene_assembly.assemble_ai_scenes([self.names[0], self.names[0]])

    def test_rejects_invalid_or_missing_file(self):
        with self.assertRaises(ValueError):
            ai_scene_assembly.assemble_ai_scenes(["../bad.mp4", self.names[1]])
        (ai_scene_assembly.SCENE_DIR / self.names[0]).unlink()
        with self.assertRaisesRegex(ValueError, "missing"):
            ai_scene_assembly.assemble_ai_scenes(self.names)

    @patch("ai_scene_assembly._probe", side_effect=[
        (4.5, 320, 180), (4.5, 320, 180), (9.8, 1080, 1920)])
    @patch("ai_scene_assembly.subprocess.run")
    def test_assembles_and_validates_vertical_output(self, run, probe):
        def fake_ffmpeg(command, **kwargs):
            Path(command[-1]).write_bytes(b"final-video")
        run.side_effect = fake_ffmpeg
        result = ai_scene_assembly.assemble_ai_scenes(self.names)
        self.assertEqual(result["scenes_used"], 2)
        self.assertEqual((result["width"], result["height"]), (1080, 1920))
        self.assertTrue(Path(result["path"]).is_file())

    @patch("ai_scene_assembly._probe", side_effect=[
        (4.5, 320, 180), (4.5, 320, 180), (9.8, 720, 1280)])
    @patch("ai_scene_assembly.subprocess.run")
    def test_bad_resolution_deletes_output(self, run, probe):
        run.side_effect = lambda command, **kwargs: Path(command[-1]).write_bytes(b"video")
        with self.assertRaisesRegex(ValueError, "1080x1920"):
            ai_scene_assembly.assemble_ai_scenes(self.names)

    @patch("ai_scene_assembly._probe", return_value=(2.0, 320, 180))
    @patch("ai_scene_assembly.subprocess.run")
    def test_invalid_input_duration_rejected_before_ffmpeg(self, run, probe):
        with self.assertRaisesRegex(ValueError, "between 4 and 5 seconds"):
            ai_scene_assembly.assemble_ai_scenes(self.names)
        run.assert_not_called()

    def test_parallel_assemblies_preserve_existing_and_each_others_outputs(self):
        ai_scene_assembly.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        protected = ai_scene_assembly.OUTPUT_DIR / "user-existing.mp4"
        protected.write_bytes(b"must-not-change")
        barrier = threading.Barrier(2)
        results, errors = [], []

        def probe(path):
            return (9.0, 1080, 1920) if ".tmp.mp4" in path.name else (4.5, 320, 180)

        def fake_ffmpeg(command, **kwargs):
            barrier.wait(timeout=5)
            Path(command[-1]).write_bytes(b"result-from-this-request")

        def worker():
            try:
                results.append(ai_scene_assembly.assemble_ai_scenes(self.names))
            except Exception as exc:
                errors.append(exc)

        # Patch subprocess once in the parent thread. Installing/restoring the
        # same module-global patch independently inside both workers races:
        # one worker can restore the real subprocess.run while the other is
        # still assembling, causing unrelated FFmpeg/ffprobe calls to leak.
        workers = [threading.Thread(target=worker) for _ in range(2)]
        with patch("ai_scene_assembly._probe", side_effect=probe), patch(
            "ai_scene_assembly.subprocess.run", side_effect=fake_ffmpeg
        ):
            for worker_thread in workers:
                worker_thread.start()
            for worker_thread in workers:
                worker_thread.join(timeout=12)

        self.assertFalse(errors, errors)
        self.assertEqual(len(results), 2)
        self.assertNotEqual(results[0]["filename"], results[1]["filename"])
        self.assertEqual(protected.read_bytes(), b"must-not-change")
        for result in results:
            self.assertEqual(Path(result["path"]).read_bytes(), b"result-from-this-request")
        self.assertFalse(list(ai_scene_assembly.OUTPUT_DIR.glob(".*.tmp.mp4")))

    def test_assembly_uses_private_snapshot_paths_not_original_scene_paths(self):
        captured_concat = []

        def probe(path):
            return (9.0, 1080, 1920) if ".tmp.mp4" in path.name else (4.5, 320, 180)

        def fake_ffmpeg(command, **kwargs):
            concat_path = Path(command[command.index("-i") + 1])
            captured_concat.append(concat_path.read_text())
            Path(command[-1]).write_bytes(b"assembled")

        with patch("ai_scene_assembly._probe", side_effect=probe), patch(
            "ai_scene_assembly.subprocess.run", side_effect=fake_ffmpeg
        ):
            result = ai_scene_assembly.assemble_ai_scenes(self.names)

        for original_name in self.names:
            self.assertNotIn(str(ai_scene_assembly.SCENE_DIR / original_name), captured_concat[0])
        self.assertIn("moty-ai-assembly-", captured_concat[0])
        self.assertTrue(Path(result["path"]).is_file())

if __name__ == "__main__":
    unittest.main()
