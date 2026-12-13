import unittest

from ai_video import _parse_edit_plan


class ParseAIEditPlanTests(unittest.TestCase):
    def test_keeps_more_segments_for_long_source(self):
        plan = """{"segments": [
            {"start": 1, "end": 4, "caption": "Warm-up pose"},
            {"start": 5, "end": 8, "caption": "Side grip"},
            {"start": 9, "end": 12, "caption": "Extended hold"},
            {"start": 13, "end": 16, "caption": "Floor transition"},
            {"start": 17, "end": 20, "caption": "Final pose"}
        ]}"""
        result = _parse_edit_plan(plan, [2, 6, 10, 14, 18], 32)
        self.assertEqual(len(result), 5)
        self.assertEqual(sum(item["end"] - item["start"] for item in result), 15)

    def test_suppresses_repeated_and_near_duplicate_captions(self):
        plan = """{"segments": [
            {"start": 1, "end": 4, "caption": "Pole practice"},
            {"start": 5, "end": 8, "caption": "Pole practice"},
            {"start": 9, "end": 12, "caption": "Pole practice pose"}
        ]}"""
        result = _parse_edit_plan(plan, [2, 6, 10], 32)
        self.assertEqual(result[0]["caption"], "Pole practice")
        self.assertEqual(result[1]["caption"], "")
        self.assertEqual(result[2]["caption"], "")

    def test_suppresses_reworded_caption_with_same_visual_focus(self):
        plan = """{"segments": [
            {"start": 1, "end": 4, "caption": "Back-facing pole climb"},
            {"start": 5, "end": 8, "caption": "Pole climb from behind"},
            {"start": 9, "end": 12, "caption": "Floor pose"}
        ]}"""
        result = _parse_edit_plan(plan, [2, 6, 10], 32)
        self.assertEqual(result[0]["caption"], "Back-facing pole climb")
        self.assertEqual(result[1]["caption"], "")
        self.assertEqual(result[2]["caption"], "Floor pose")

    def test_uses_shorter_segments_for_short_sources(self):
        plan = """{"segments": [
            {"start": 0.5, "end": 2.5, "caption": "First pose"},
            {"start": 3, "end": 5, "caption": "Second pose"}
        ]}"""
        result = _parse_edit_plan(plan, [1, 4], 8.3)
        self.assertEqual(len(result), 2)

    def test_rejects_unanchored_overlapping_and_too_long_segments(self):
        plan = """{"segments": [
            {"start": 1, "end": 4, "caption": "First"},
            {"start": 3, "end": 6, "caption": "Overlap"},
            {"start": 7, "end": 13, "caption": "Too long"},
            {"start": 17, "end": 20, "caption": "No sampled frame"}
        ]}"""
        result = _parse_edit_plan(plan, [2, 8, 15], 32)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["caption"], "First")

    def test_rejects_long_source_plan_below_target_duration(self):
        plan = """{"segments": [
            {"start": 1, "end": 4, "caption": "First"},
            {"start": 5, "end": 8, "caption": "Second"},
            {"start": 9, "end": 12, "caption": "Third"},
            {"start": 13, "end": 16, "caption": "Fourth"}
        ]}"""
        result = _parse_edit_plan(
            plan, [2, 6, 10, 14], 32, target_min_duration=16.2
        )
        self.assertEqual(result, [])

    def test_accepts_long_source_plan_meeting_target_duration(self):
        plan = """{"segments": [
            {"start": 1, "end": 4, "caption": "First"},
            {"start": 5, "end": 8, "caption": "Second"},
            {"start": 9, "end": 12, "caption": "Third"},
            {"start": 13, "end": 16, "caption": "Fourth"},
            {"start": 17, "end": 20, "caption": "Fifth"},
            {"start": 21, "end": 24, "caption": "Sixth"}
        ]}"""
        result = _parse_edit_plan(
            plan, [2, 6, 10, 14, 18, 22], 32, target_min_duration=16.2
        )
        self.assertEqual(len(result), 6)
        self.assertEqual(sum(x["end"] - x["start"] for x in result), 18.0)

    def test_malformed_json_returns_empty_plan(self):
        self.assertEqual(_parse_edit_plan("not json", [1], 10), [])


if __name__ == "__main__":
    unittest.main()
