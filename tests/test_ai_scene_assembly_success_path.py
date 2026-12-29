import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import ai_scene_assembly


class AssemblySuccessfulPathTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        ai_scene_assembly.SCENE_DIR = root / "scenes"
        ai_scene_assembly.OUTPUT_DIR = root / "edited"
        ai_scene_assembly.SCENE_DIR.mkdir()
        ai_scene_assembly.OUTPUT_DIR.mkdir()
        self.names = []
        for token in ("c" * 32, "d" * 32):
            name = token + ".mp4"
            (ai_scene_assembly.SCENE_DIR / name).write_bytes(b"source")
            self.names.append(name)

    @patch("ai_scene_assembly._probe", side_effect=[
        (4.5, 320, 180), (4.6, 320, 180), (9.1, 1080, 1920)])
    @patch("ai_scene_assembly.subprocess.run")
    def test_success_returns_valid_mp4_and_cleans_temp_directory(
            self, run, probe):
        prior = ai_scene_assembly.OUTPUT_DIR / "keep.mp4"
        prior.write_bytes(b"existing-good-mp4")
        temp_paths = []

        def fake_ffmpeg(command, **kwargs):
            concat = Path(command[command.index("-i") + 1])
            temp_paths.append(concat.parent)
            Path(command[-1]).write_bytes(b"assembled-valid-mp4")

        run.side_effect = fake_ffmpeg
        result = ai_scene_assembly.assemble_ai_scenes(self.names)

        final_path = Path(result["path"])
        self.assertTrue(final_path.is_file())
        self.assertEqual(final_path.read_bytes(), b"assembled-valid-mp4")
        self.assertEqual(result["duration_seconds"], 9.1)
        self.assertEqual((result["width"], result["height"]), (1080, 1920))
        self.assertEqual(result["scenes_used"], 2)
        self.assertFalse(temp_paths[0].exists())
        self.assertEqual(prior.read_bytes(), b"existing-good-mp4")
        self.assertEqual(set(ai_scene_assembly.OUTPUT_DIR.glob("*.mp4")),
                         {prior, final_path})


if __name__ == "__main__":
    unittest.main()
