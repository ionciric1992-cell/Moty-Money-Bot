"""Symlink input rejection tests; no paid provider calls."""
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

import ai_scene_assembly


class AssemblySymlinkTests(unittest.TestCase):
    def test_symlink_scene_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ai_scene_assembly.SCENE_DIR = root / "scenes"
            ai_scene_assembly.OUTPUT_DIR = root / "output"
            ai_scene_assembly.SCENE_DIR.mkdir()
            outside = root / "outside.mp4"
            outside.write_bytes(b"not a video")
            link_name = "a" * 32 + ".mp4"
            (ai_scene_assembly.SCENE_DIR / link_name).symlink_to(outside)
            valid_name = "b" * 32 + ".mp4"
            (ai_scene_assembly.SCENE_DIR / valid_name).write_bytes(b"input")
            with patch("ai_scene_assembly.subprocess.run") as ffmpeg_run:
                with self.assertRaisesRegex(ValueError, "must not be a symlink"):
                    ai_scene_assembly.assemble_ai_scenes([link_name, valid_name])
                ffmpeg_run.assert_not_called()
            self.assertFalse(ai_scene_assembly.OUTPUT_DIR.exists())


if __name__ == "__main__":
    unittest.main()
