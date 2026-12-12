import math
import unittest

from video_editor import _validate_ai_segments


class ValidateAISegmentsTests(unittest.TestCase):
    def test_valid_segments_keep_caption(self):
        segments, total = _validate_ai_segments(
            [{"start": 1, "end": 3, "caption": "Visible outfit"}],
            10,
        )
        self.assertEqual(segments[0]["caption"], "Visible outfit")
        self.assertEqual(total, 2)

    def test_rejects_nan_and_infinity(self):
        for value in (math.nan, math.inf, -math.inf):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    _validate_ai_segments(
                        [{"start": value, "end": 3}],
                        10,
                    )

    def test_rejects_overlapping_segments(self):
        with self.assertRaisesRegex(ValueError, "overlaps"):
            _validate_ai_segments(
                [
                    {"start": 1, "end": 3},
                    {"start": 2.5, "end": 4},
                ],
                10,
            )

    def test_rejects_segment_after_source_duration(self):
        with self.assertRaises(ValueError):
            _validate_ai_segments(
                [{"start": 8, "end": 11}],
                10,
            )

    def test_rejects_too_many_or_too_long_segments(self):
        with self.assertRaises(ValueError):
            _validate_ai_segments(
                [{"start": i * 2, "end": i * 2 + 1} for i in range(9)],
                30,
            )
        with self.assertRaises(ValueError):
            _validate_ai_segments(
                [{"start": 0, "end": 50}],
                60,
            )

    def test_caption_is_single_line_and_limited(self):
        segments, _ = _validate_ai_segments(
            [{"start": 0, "end": 2, "caption": "A" * 100 + "\\nsecond line"}],
            10,
        )
        self.assertEqual(len(segments[0]["caption"]), 80)
        self.assertNotIn("\\n", segments[0]["caption"])


if __name__ == "__main__":
    unittest.main()
