import unittest

import video_editor


class TestVideoEditorValidation(unittest.TestCase):
    def test_accepts_valid_ai_segments_and_preserves_caption(self):
        segments, total = video_editor._validate_ai_segments(
            [{"start": 1, "end": 3, "caption": "Blue outfit"}],
            10,
        )
        self.assertEqual(total, 2)
        self.assertEqual(segments[0]["caption"], "Blue outfit")

    def test_rejects_segment_after_source_duration(self):
        with self.assertRaises(ValueError):
            video_editor._validate_ai_segments(
                [{"start": 8, "end": 12}],
                10,
            )

    def test_rejects_overlapping_segments(self):
        # The editor validates individual bounds and the montage planner
        # must not silently accept overlapping source selections.
        with self.assertRaises(ValueError):
            video_editor._validate_ai_segments(
                [
                    {"start": 1, "end": 4},
                    {"start": 3, "end": 5},
                ],
                10,
            )

    def test_rejects_empty_plan(self):
        with self.assertRaises(ValueError):
            video_editor._validate_ai_segments([], 10)

    def test_rejects_too_many_segments(self):
        segments = [{"start": i * 2, "end": i * 2 + 1} for i in range(9)]
        with self.assertRaises(ValueError):
            video_editor._validate_ai_segments(segments, 30)

    def test_caption_is_sanitized_and_limited(self):
        long_caption = "A" * 100
        segments, _ = video_editor._validate_ai_segments(
            [{"start": 1, "end": 2, "caption": long_caption + "\\nSecond line"}],
            5,
        )
        self.assertEqual(len(segments[0]["caption"]), 80)
        self.assertNotIn("\\n", segments[0]["caption"])


if __name__ == "__main__":
    unittest.main()
