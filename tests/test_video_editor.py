import unittest

import video_editor


class AIMontageMemoryFilterTests(unittest.TestCase):
    def test_ai_montage_uses_half_resolution_working_frames(self):
        video_filter = video_editor._ai_montage_work_filter()
        self.assertIn("scale=540:960", video_filter)
        self.assertIn("pad=540:960", video_filter)
        self.assertNotIn("scale=1080:1920", video_filter)

    def test_ai_montage_work_resolution_is_half_output_size(self):
        self.assertEqual(video_editor.AI_MONTAGE_WORK_WIDTH * 2, video_editor.OUTPUT_WIDTH)
        self.assertEqual(video_editor.AI_MONTAGE_WORK_HEIGHT * 2, video_editor.OUTPUT_HEIGHT)


class ValidateAISegmentsTests(unittest.TestCase):
    def test_keeps_and_sanitizes_caption(self):
        segments, total = video_editor._validate_ai_segments(
            [{"start": 1, "end": 3, "caption": "  Blue dress\nclose-up  "}],
            10,
        )
        self.assertEqual(segments[0]["caption"], "Blue dress close-up")
        self.assertEqual(total, 2)

    def test_rejects_segment_after_source_duration(self):
        with self.assertRaises(ValueError):
            video_editor._validate_ai_segments(
                [{"start": 8, "end": 11}], 10
            )

    def test_rejects_too_many_segments(self):
        segments = [{"start": i, "end": i + 1} for i in range(8)]
        with self.assertRaises(ValueError):
            video_editor._validate_ai_segments(segments, 20)

    def test_rejects_total_duration_over_limit(self):
        with self.assertRaises(ValueError):
            video_editor._validate_ai_segments(
                [{"start": 0, "end": 50}, {"start": 50, "end": 91}],
                100,
            )

    def test_caption_is_limited_to_80_characters(self):
        segments, _ = video_editor._validate_ai_segments(
            [{"start": 1, "end": 2, "caption": "x" * 100}], 10
        )
        self.assertEqual(len(segments[0]["caption"]), 80)


if __name__ == "__main__":
    unittest.main()
