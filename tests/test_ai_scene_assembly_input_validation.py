"""Assembly input validation tests; no Runway calls or paid generation."""
import tempfile
import unittest
from pathlib import Path

import ai_scene_assembly


class AssemblyInputValidationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        ai_scene_assembly.SCENE_DIR = Path(self.temp.name) / "scenes"
        ai_scene_assembly.OUTPUT_DIR = Path(self.temp.name) / "output"
        ai_scene_assembly.SCENE_DIR.mkdir()
        self.names = []
        for i in range(3):
            name = f"{i + 1:032x}.mp4"
            (ai_scene_assembly.SCENE_DIR / name).write_bytes(b"small test input")
            self.names.append(name)

    def test_duplicate_scene_is_rejected_before_ffmpeg(self):
        with self.assertRaisesRegex(ValueError, "same scene cannot be included twice"):
            ai_scene_assembly.assemble_ai_scenes([self.names[0], self.names[0]])
        self.assertFalse(ai_scene_assembly.OUTPUT_DIR.exists())

    def test_scene_count_below_minimum_rejected(self):
        with self.assertRaisesRegex(ValueError, "requires 2"):
            ai_scene_assembly.assemble_ai_scenes([self.names[0]])

    def test_scene_count_above_maximum_rejected(self):
        with self.assertRaisesRegex(ValueError, "requires 2"):
            ai_scene_assembly.assemble_ai_scenes(self.names + [self.names[0]])

    def test_invalid_filename_rejected(self):
        with self.assertRaisesRegex(ValueError, "Invalid AI scene filename"):
            ai_scene_assembly.assemble_ai_scenes(["../outside.mp4", self.names[1]])

    def test_oversized_input_rejected_before_ffmpeg(self):
        path = ai_scene_assembly.SCENE_DIR / self.names[0]
        with path.open("wb") as f:
            f.truncate(ai_scene_assembly.MAX_INPUT_BYTES + 1)
        with self.assertRaisesRegex(ValueError, "150 MB assembly input limit"):
            ai_scene_assembly.assemble_ai_scenes(self.names[:2])
        self.assertFalse(ai_scene_assembly.OUTPUT_DIR.exists())


if __name__ == "__main__":
    unittest.main()
