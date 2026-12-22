import unittest
from unittest.mock import patch

import video_editor


class LocalMontagePlanTests(unittest.TestCase):
    def test_long_source_uses_five_real_chronological_intervals(self):
        segments = video_editor.build_local_test_segments(32.4)
        self.assertEqual(len(segments), 5)
        self.assertEqual(segments, sorted(segments, key=lambda item: item["start"]))
        self.assertTrue(all(0 <= item["start"] < item["end"] <= 32.4 for item in segments))
        self.assertTrue(all(item["end"] - item["start"] == 3.0 for item in segments))
        self.assertTrue(all(item["caption"] == "" for item in segments))
        self.assertGreater(segments[-1]["start"], segments[0]["start"] + 20)

    def test_medium_source_uses_two_separate_source_intervals(self):
        segments = video_editor.build_local_test_segments(12.0)
        self.assertEqual(len(segments), 2)
        self.assertLess(segments[0]["end"], segments[1]["start"])

    def test_short_source_uses_source_once_without_padding_or_repetition(self):
        segments = video_editor.build_local_test_segments(4.2)
        self.assertEqual(len(segments), 1)
        self.assertEqual(segments[0]["start"], 0.0)
        self.assertAlmostEqual(segments[0]["end"], 4.2)

    def test_rejects_invalid_source_duration(self):
        for duration in (0, -1, float("nan"), float("inf")):
            with self.subTest(duration=duration):
                with self.assertRaises(ValueError):
                    video_editor.build_local_test_segments(duration)

    def test_render_wrapper_does_not_call_ai_and_uses_local_plan(self):
        with patch.object(video_editor, "validate_video", return_value="source.mp4"), \
             patch.object(video_editor, "_probe_video", return_value=(32.4, True)), \
             patch.object(video_editor, "create_ai_edited_video", return_value={
                 "edited_filename": "render.mp4",
                 "segments_used": 5,
                 "duration_seconds": 14.2,
             }) as renderer, \
             patch.object(video_editor, "initialize_editor"):
            result = video_editor.create_local_test_montage("a" * 32 + ".mp4")

        renderer.assert_called_once()
        passed_segments = renderer.call_args.args[1]
        self.assertEqual(len(passed_segments), 5)
        self.assertTrue(all(not segment["caption"] for segment in passed_segments))
        self.assertEqual(result["ai_api_used"], False)
        self.assertEqual(result["edit_mode"], "local_no_ai_evenly_spaced_source_segments")


if __name__ == "__main__":
    unittest.main()
