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

    def test_caption_timeline_matches_crossfade_boundaries(self):
        durations = [4.0] * 5
        paths = [f"caption-{index}.txt" for index in range(5)]
        timeline = video_editor._montage_caption_timeline(durations, paths, 0.30)
        expected = [
            ("caption-0.txt", 0.00, 3.85),
            ("caption-1.txt", 3.85, 7.55),
            ("caption-2.txt", 7.55, 11.25),
            ("caption-3.txt", 11.25, 14.95),
            ("caption-4.txt", 15.10, 18.80),
        ]
        self.assertEqual(len(timeline), len(expected))
        for actual, wanted in zip(timeline, expected):
            self.assertEqual(actual[0], wanted[0])
            self.assertAlmostEqual(actual[1], wanted[1], places=6)
            self.assertAlmostEqual(actual[2], wanted[2], places=6)

    def test_caption_windows_never_overlap(self):
        timeline = video_editor._montage_caption_timeline(
            [3.2, 4.0, 2.5, 5.0],
            ["one.txt", "two.txt", "three.txt", "four.txt"],
            0.30,
        )
        for previous, current in zip(timeline, timeline[1:]):
            self.assertLessEqual(previous[2], current[1])

    def test_single_segment_caption_has_no_transition_padding(self):
        timeline = video_editor._montage_caption_timeline(
            [4.0], ["only.txt"], 0.30
        )
        self.assertEqual(len(timeline), 1)
        self.assertEqual(timeline[0][0], "only.txt")
        self.assertAlmostEqual(timeline[0][1], 0.0)
        self.assertAlmostEqual(timeline[0][2], 4.0)


if __name__ == "__main__":
    unittest.main()
