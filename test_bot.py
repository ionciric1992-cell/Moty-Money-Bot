
import unittest
import tempfile
from pathlib import Path

import ideas
import scripts
import analytics
import accounts


class TestMotyBot(unittest.TestCase):

    def test_generate_ideas(self):
        result = ideas.generate_ideas(5)
        self.assertEqual(len(result), 5)

    def test_generate_one_idea(self):
        result = ideas.generate_ideas(1)
        self.assertEqual(len(result), 1)

    def test_generate_script(self):
        result = scripts.generate_script("Motivation")

        self.assertEqual(result["topic"], "Motivation")
        self.assertIn("hook", result)
        self.assertIn("body", result)
        self.assertIn("cta", result)
        self.assertIn("hashtags", result)

    def test_script_has_duration(self):
        result = scripts.generate_script("Money")

        self.assertIn(
            result["duration_seconds"],
            [30, 45, 60]
        )

    def test_script_has_five_hashtags(self):
        result = scripts.generate_script("Success")

        self.assertEqual(
    sum(tag.startswith("#") for tag in result["hashtags"].split()),
    5
        )

    def test_fashion_script_matches_number_in_topic(self):
        result = scripts.generate_script(
            "3 Stylish Outfit Ideas for Everyday Wear",
            duration=30,
        )

        self.assertIn("Here are 3 simple outfit ideas", result["hook"])
        self.assertIn("Here are 3 outfit ideas", result["body"])
        item_scenes = [
            scene for scene in result["storyboard"]
            if scene["title"] in {
                "WHITE SHIRT AND JEANS",
                "MONOCHROME LOOK",
                "SMART LAYERING",
                "ACCESSORY UPDATE",
                "WEEKEND OUTFIT",
            }
        ]
        self.assertEqual(len(item_scenes), 3)
        self.assertEqual(
            [scene["title"] for scene in item_scenes],
            ["WHITE SHIRT AND JEANS", "MONOCHROME LOOK", "SMART LAYERING"],
        )

    def test_fashion_storyboard_stays_within_requested_duration(self):
        result = scripts.generate_script(
            "3 outfit ideas for everyday wear",
            duration=30,
        )

        self.assertEqual(result["duration_seconds"], 30)
        self.assertEqual(result["storyboard"][0]["start_time"], 0)
        self.assertEqual(result["storyboard"][-1]["end_time"], 30)
        for scene in result["storyboard"]:
            self.assertLess(scene["start_time"], scene["end_time"])
            self.assertGreaterEqual(scene["start_time"], 0)
            self.assertLessEqual(scene["end_time"], 30)

    def test_analytics_record_video(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            original_file = analytics.DATA_FILE
            analytics.DATA_FILE = (
                Path(temp_dir) / "performance.csv"
            )

            try:
                analytics.record_video(
                    "test_user",
                    "Motivation",
                    1000,
                    100,
                    20,
                    10,
                )

                rows = analytics.load_performance()

                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["username"], "test_user")
                self.assertEqual(rows[0]["views"], "1000")
                self.assertEqual(rows[0]["engagement"], "13.0")

            finally:
                analytics.DATA_FILE = original_file

    def test_accounts_save_and_load(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            original_file = accounts.ACCOUNTS_FILE
            accounts.ACCOUNTS_FILE = (
                Path(temp_dir) / "accounts.json"
            )

            try:
                accounts.save_accounts([
                    {
                        "username": "test_user",
                        "niche": "Motivation",
                        "goal": "Growth",
                        "active": True,
                    }
                ])

                result = accounts.load_accounts()

                self.assertEqual(len(result), 1)
                self.assertEqual(result[0]["username"], "test_user")

            finally:
                accounts.ACCOUNTS_FILE = original_file


class TestAiMontageValidation(unittest.TestCase):

    def test_accepts_ordered_segments_and_sanitizes_captions(self):
        from video_editor import _validate_ai_segments
        segments, total = _validate_ai_segments(
            [
                {"start": 1, "end": 3, "caption": "  Look\n here  "},
                {"start": 4, "end": 6, "caption": "Second moment"},
            ],
            10,
        )
        self.assertEqual(total, 4)
        self.assertEqual(segments[0]["caption"], "Look  here")
        self.assertEqual(segments[1]["caption"], "Second moment")

    def test_rejects_non_finite_timestamps(self):
        import math
        from video_editor import _validate_ai_segments
        for value in (math.nan, math.inf, -math.inf):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    _validate_ai_segments([{"start": value, "end": 2}], 10)

    def test_rejects_overlapping_segments(self):
        from video_editor import _validate_ai_segments
        with self.assertRaisesRegex(ValueError, "overlaps"):
            _validate_ai_segments(
                [{"start": 1, "end": 3}, {"start": 2.5, "end": 4}],
                10,
            )

    def test_rejects_segments_outside_source(self):
        from video_editor import _validate_ai_segments
        with self.assertRaisesRegex(ValueError, "after the source"):
            _validate_ai_segments([{"start": 8, "end": 11}], 10)

    def test_rejects_too_short_segments(self):
        from video_editor import _validate_ai_segments
        with self.assertRaisesRegex(ValueError, "too short"):
            _validate_ai_segments([{"start": 1, "end": 1.2}], 10)

    def test_rejects_empty_and_excessive_plans(self):
        from video_editor import _validate_ai_segments
        with self.assertRaisesRegex(ValueError, "at least one"):
            _validate_ai_segments([], 10)
        with self.assertRaisesRegex(ValueError, "more than"):
            _validate_ai_segments(
                [{"start": i * 2, "end": i * 2 + 1} for i in range(9)],
                30,
            )

    def test_rejects_montage_over_90_seconds(self):
        from video_editor import _validate_ai_segments
        with self.assertRaisesRegex(ValueError, "too long"):
            _validate_ai_segments(
                [{"start": 0, "end": 45}, {"start": 45, "end": 91}],
                100,
            )


if __name__ == "__main__":
    unittest.main()
