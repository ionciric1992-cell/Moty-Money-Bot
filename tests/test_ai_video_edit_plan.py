import unittest
import tempfile
from pathlib import Path

from ai_video import SHOT_DIVERSITY_GUIDANCE, _normalize_caption_diagnostic, _clean_montage_caption, _captions_are_too_similar, _combine_long_source_moment_completion, _combine_short_source_anchor, _complete_long_source_moment_anchors, _expand_short_source_segments, _parse_edit_plan, _validate_edit_plan, _visual_signatures_are_similar, _build_frame_grounded_input, _generate_distinct_montage_captions, FRAME_GROUNDING_GUIDANCE


class ParseAIEditPlanTests(unittest.TestCase):

    def test_generates_one_distinct_caption_from_frames_inside_each_moment(self):
        from types import SimpleNamespace

        class FakeResponses:
            def __init__(self):
                self.outputs = [
                    "Standing pose",
                    "Side-facing view",
                    "Floor position",
                    "Close-up detail",
                    "Seated posture",
                ]
                self.inputs = []

            def create(self, **kwargs):
                self.inputs.append(kwargs["input"])
                return SimpleNamespace(output_text=self.outputs.pop(0))

        class FakeClient:
            def __init__(self):
                self.responses = FakeResponses()

        with tempfile.TemporaryDirectory() as directory:
            paths = []
            frames = []
            for index in range(5):
                path = Path(directory) / f"frame_{index}.jpg"
                path.write_bytes(b"verified source frame")
                paths.append(path)
                frames.append((path, float(index * 5 + 2)))

            segments = [
                {"start": float(index * 5), "end": float(index * 5 + 4), "caption": "Draft"}
                for index in range(5)
            ]
            client = FakeClient()
            result = _generate_distinct_montage_captions(segments, frames, client)

        captions = [item["caption"] for item in result]
        self.assertEqual(captions, [
            "Standing pose", "Side-facing view", "Floor position",
            "Close-up detail", "Seated posture",
        ])
        self.assertEqual(len(captions), len(set(captions)))
        self.assertEqual(len(client.responses.inputs), 5)
        for index, request in enumerate(client.responses.inputs):
            text_parts = [
                part.get("text", "")
                for part in request[0]["content"]
                if part.get("type") == "input_text"
            ]
            self.assertTrue(any(
                f"Actual source frame at {index * 5 + 2:.2f} seconds" in part
                for part in text_parts
            ))

    def test_duplicate_caption_is_retried_then_left_empty_instead_of_generic_fallback(self):
        from types import SimpleNamespace

        class FakeResponses:
            def __init__(self):
                self.outputs = [
                    "A visible pose",
                    "A visible pose",
                    "A visible pose",
                ]
                self.calls = 0

            def create(self, **kwargs):
                self.calls += 1
                return SimpleNamespace(output_text=self.outputs.pop(0))

        class FakeClient:
            def __init__(self):
                self.responses = FakeResponses()

        with tempfile.TemporaryDirectory() as directory:
            first = Path(directory) / "first.jpg"
            second = Path(directory) / "second.jpg"
            first.write_bytes(b"first verified frame")
            second.write_bytes(b"second verified frame")
            client = FakeClient()
            result = _generate_distinct_montage_captions(
                [
                    {"start": 0, "end": 3, "caption": "Draft one"},
                    {"start": 4, "end": 7, "caption": "Draft two"},
                ],
                [(first, 1.0), (second, 5.0)],
                client,
            )

        captions = [item["caption"] for item in result]
        self.assertEqual(captions[0], "A visible pose")
        self.assertEqual(captions[1], "")
        self.assertEqual(client.responses.calls, 4)

    def test_caption_prompt_prioritizes_pose_and_rejects_generic_fallbacks(self):
        from types import SimpleNamespace

        class FakeResponses:
            def __init__(self):
                self.prompts = []

            def create(self, **kwargs):
                self.prompts.append(kwargs["input"])
                return SimpleNamespace(output_text="")

        class FakeClient:
            def __init__(self):
                self.responses = FakeResponses()

        with tempfile.TemporaryDirectory() as directory:
            frame = Path(directory) / "frame.jpg"
            frame.write_bytes(b"verified source frame")
            client = FakeClient()
            result = _generate_distinct_montage_captions(
                [{"start": 0, "end": 3, "caption": "Draft"}],
                [(frame, 1.0)],
                client,
            )

        self.assertEqual(result[0]["caption"], "")
        self.assertEqual(client.responses.calls if hasattr(client.responses, "calls") else len(client.responses.prompts), 3)
        prompt_text = " ".join(
            part.get("text", "")
            for request in client.responses.prompts
            for part in request[0]["content"]
            if part.get("type") == "input_text"
        )
        self.assertIn("PRIORITY", prompt_text)
        self.assertIn("body position", prompt_text)
        self.assertIn("A clear view", prompt_text)

    def test_caption_cleanup_removes_unfinished_trailing_connectors(self):
        self.assertEqual(
            _clean_montage_caption("Elegant knee lift while"),
            "Elegant knee lift",
        )
        self.assertEqual(
            _clean_montage_caption("Focused grip and posture from"),
            "Focused grip and posture",
        )
        self.assertEqual(_clean_montage_caption("While the dancer turns"), "")
        self.assertEqual(
            _clean_montage_caption("Woman sitting on floor near"),
            "Woman sitting on floor",
        )
        self.assertEqual(
            _clean_montage_caption(
                "Seated with one leg extended vertically against",
                limit=48,
            ),
            "Seated with one leg extended vertically",
        )
        self.assertEqual(
            _clean_montage_caption("One leg extended beside"),
            "One leg extended",
        )

    def test_plan_validation_cleans_incomplete_captions_without_changing_source_ranges(self):
        plan = """{"segments": [
            {"start": 1, "end": 4, "caption": "Elegant knee lift while",
             "visual_signature": "standing full body knee lifted"},
            {"start": 7, "end": 10, "caption": "Floor pose",
             "visual_signature": "seated floor pose legs extended"}
        ]}"""
        result = _validate_edit_plan(
            plan, [2, 8], 12,
            minimum_segments=2, minimum_timeline_span=0.35,
        )
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["segments"][0]["caption"], "Elegant knee lift")
        self.assertEqual(
            [(item["start"], item["end"]) for item in result["segments"]],
            [(1.0, 4.0), (7.0, 10.0)],
        )

    def test_complete_pose_captions_with_more_than_six_words_are_accepted(self):
        from ai_video import _is_complete_montage_caption

        self.assertTrue(
            _is_complete_montage_caption("Standing front pose with one arm extended")
        )
        self.assertTrue(
            _is_complete_montage_caption("Seated pose gripping pole with leg raised")
        )
        self.assertFalse(
            _is_complete_montage_caption("Standing with one leg extended forward and arms")
        )

    def test_overlength_caption_is_rejected_without_truncation(self):
        self.assertEqual(
            _clean_montage_caption("Graceful balance with lifted leg", limit=25),
            "",
        )
        self.assertEqual(
            _clean_montage_caption("Graceful balance", limit=25),
            "Graceful balance",
        )

    def test_zero_accepted_moments_reports_each_rejection_reason(self):
        plan = """{"segments": [
            {"start": 1, "end": 4, "caption": "No signature"},
            {"start": 7, "end": 10, "caption": "No sampled frame",
             "visual_signature": "seated on floor legs extended"},
            {"start": 12, "end": 20, "caption": "Too long",
             "visual_signature": "standing full body arms raised"},
            {"start": 25, "end": 28, "caption": "Outside source",
             "visual_signature": "side-facing pose"}
        ]}"""
        result = _validate_edit_plan(
            plan, [2, 11, 14, 20], 24,
            target_min_duration=15.0, minimum_segments=5,
            minimum_timeline_span=0.55, require_visual_signatures=True,
        )
        self.assertEqual(result["status"], "invalid_ai_response")
        self.assertEqual(result["diagnostics"]["proposed_moments"], 4)
        self.assertEqual(result["diagnostics"]["accepted_moments"], 0)
        self.assertEqual(result["diagnostics"]["rejected_candidate_counts"], {
            "missing_visual_signature": 1,
            "no_sampled_frame_inside_segment": 1,
            "outside_source_or_invalid_duration": 1,
            "out_of_bounds": 1,
        })
        self.assertEqual(result["diagnostics"]["rejected_candidate_details"], {
            "segment_too_long": 1,
            "source_bounds_violation": 1,
        })
        self.assertIn("All 4 proposed moments were rejected", result["diagnostics"]["failure_reason"])

    def test_invalid_json_has_specific_failure_reason(self):
        result = _validate_edit_plan("not json", [2, 8], 12, minimum_segments=2)
        self.assertEqual(result["status"], "invalid_ai_response")
        self.assertEqual(result["diagnostics"]["failure_reason"], "AI response was not valid JSON.")

    def test_long_source_filters_repetitive_and_unverified_visual_moments(self):
        plan = """{"segments": [
            {"start": 1, "end": 4, "caption": "Opening", "visual_signature": "standing at pole with arms raised"},
            {"start": 7, "end": 10, "caption": "Another stance", "visual_signature": "standing at pole arms raised"},
            {"start": 13, "end": 16, "caption": "Leg lift", "visual_signature": "one leg lifted high beside pole"},
            {"start": 19, "end": 22, "caption": "Side turn", "visual_signature": "torso turned sideways gripping pole"},
            {"start": 25, "end": 28, "caption": "Floor pose"}
        ]}"""
        result = _validate_edit_plan(
            plan, [2, 8, 14, 20, 26], 32,
            target_min_duration=15.0, minimum_segments=5,
            minimum_timeline_span=0.55, require_visual_signatures=True,
        )
        self.assertEqual(result["status"], "too_few_moments")
        self.assertEqual(result["diagnostics"]["accepted_moments"], 3)
        self.assertEqual(len(result["validated_segments"]), 3)

    def test_long_source_normalizes_out_of_order_valid_moments_before_overlap_checks(self):
        plan = """{"segments": [
            {"start": 25, "end": 28, "caption": "Close detail", "visual_signature": "close up smiling face"},
            {"start": 13, "end": 16, "caption": "Side turn", "visual_signature": "torso turned sideways gripping pole"},
            {"start": 1, "end": 4, "caption": "Opening", "visual_signature": "standing full body arms extended"},
            {"start": 19, "end": 22, "caption": "Floor pose", "visual_signature": "seated on floor legs extended"},
            {"start": 7, "end": 10, "caption": "Leg lift", "visual_signature": "one leg lifted beside pole"}
        ]}"""
        result = _validate_edit_plan(
            plan, [2, 8, 14, 20, 26], 32,
            target_min_duration=15.0, minimum_segments=5,
            minimum_timeline_span=0.55, require_visual_signatures=True,
        )
        self.assertEqual(result["status"], "ready")
        self.assertEqual(len(result["segments"]), 5)
        self.assertEqual(
            [(item["start"], item["end"]) for item in result["segments"]],
            [(1.0, 4.0), (7.0, 10.0), (13.0, 16.0), (19.0, 22.0), (25.0, 28.0)],
        )

    def test_long_source_accepts_five_distinct_verified_visual_moments(self):
        plan = """{"segments": [
            {"start": 1, "end": 4, "caption": "Opening", "visual_signature": "standing full body arms extended"},
            {"start": 7, "end": 10, "caption": "Leg lift", "visual_signature": "one leg lifted beside pole"},
            {"start": 13, "end": 16, "caption": "Side turn", "visual_signature": "torso turned sideways gripping pole"},
            {"start": 19, "end": 22, "caption": "Floor pose", "visual_signature": "seated on floor legs extended"},
            {"start": 25, "end": 28, "caption": "Close detail", "visual_signature": "close up smiling face"}
        ]}"""
        result = _validate_edit_plan(
            plan, [2, 8, 14, 20, 26], 32,
            target_min_duration=15.0, minimum_segments=5,
            minimum_timeline_span=0.55, require_visual_signatures=True,
        )
        self.assertEqual(result["status"], "ready")
        self.assertEqual(len(result["segments"]), 5)

    def test_prompt_requires_shot_scale_pose_and_caption_diversity(self):
        self.assertIn("camera framing/shot scale", SHOT_DIVERSITY_GUIDANCE)
        self.assertIn("genuine mix of shot scales", SHOT_DIVERSITY_GUIDANCE)
        self.assertIn("one fixed camera scale", SHOT_DIVERSITY_GUIDANCE)
        self.assertIn("Do not reuse a caption", SHOT_DIVERSITY_GUIDANCE)
        self.assertIn("neutral, complete phrase", SHOT_DIVERSITY_GUIDANCE)
        self.assertIn("different visible detail or action", SHOT_DIVERSITY_GUIDANCE)
        self.assertIn("complete standalone phrase", SHOT_DIVERSITY_GUIDANCE)
        self.assertIn("unfinished conjunction, preposition, or clause", SHOT_DIVERSITY_GUIDANCE)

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
        result = _parse_edit_plan(plan, [2, 6, 10], 32, minimum_segments=2)
        self.assertEqual(result[0]["caption"], "Pole practice")
        self.assertEqual(result[1]["caption"], "")
        self.assertEqual(result[2]["caption"], "")

    def test_suppresses_reworded_caption_with_same_visual_focus(self):
        plan = """{"segments": [
            {"start": 1, "end": 4, "caption": "Back-facing pole climb"},
            {"start": 5, "end": 8, "caption": "Pole climb from behind"},
            {"start": 9, "end": 12, "caption": "Floor pose"}
        ]}"""
        result = _parse_edit_plan(plan, [2, 6, 10], 32, minimum_segments=2)
        self.assertEqual(result[0]["caption"], "Back-facing pole climb")
        self.assertEqual(result[1]["caption"], "")
        self.assertEqual(result[2]["caption"], "Floor pose")

    def test_uses_shorter_segments_for_short_sources(self):
        plan = """{"segments": [
            {"start": 0.5, "end": 2.5, "caption": "First pose", "visual_signature": "standing full-body pose"},
            {"start": 3, "end": 5, "caption": "Second pose", "visual_signature": "close-up face and sunglasses"}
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
        result = _parse_edit_plan(plan, [2, 8, 15], 32, minimum_segments=1)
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

    def test_accepts_five_minimum_length_segments_at_exact_target_duration(self):
        plan = """{"segments": [
            {"start": 1, "end": 4, "caption": "First"},
            {"start": 7, "end": 10, "caption": "Second"},
            {"start": 13, "end": 16, "caption": "Third"},
            {"start": 19, "end": 22, "caption": "Fourth"},
            {"start": 25, "end": 28, "caption": "Fifth"}
        ]}"""
        result = _parse_edit_plan(
            plan, [2, 8, 14, 20, 26], 32, target_min_duration=15.0
        )
        self.assertEqual(len(result), 5)
        self.assertEqual(sum(x["end"] - x["start"] for x in result), 15.0)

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

    def test_rejects_long_source_segments_clustered_in_one_part_of_timeline(self):
        plan = """{"segments": [
            {"start": 1, "end": 4, "caption": "First moment"},
            {"start": 5, "end": 8, "caption": "Second moment"},
            {"start": 9, "end": 12, "caption": "Third moment"},
            {"start": 13, "end": 16, "caption": "Fourth moment"},
            {"start": 17, "end": 20, "caption": "Fifth moment"},
            {"start": 21, "end": 24, "caption": "Sixth moment"}
        ]}"""
        result = _parse_edit_plan(
            plan, [2, 6, 10, 14, 18, 22], 60, target_min_duration=16.2
        )
        self.assertEqual(result, [])

    def test_requires_five_segments_for_long_source(self):
        plan = """{"segments": [
            {"start": 1, "end": 4, "caption": "First"},
            {"start": 12, "end": 15, "caption": "Second"},
            {"start": 23, "end": 26, "caption": "Third"},
            {"start": 35, "end": 38, "caption": "Fourth"}
        ]}"""
        result = _parse_edit_plan(
            plan, [2, 13, 24, 36], 50, target_min_duration=12.0
        )
        self.assertEqual(result, [])

    def test_suppresses_caption_with_same_core_action_after_rewording(self):
        plan = """{"segments": [
            {"start": 1, "end": 4, "caption": "Strong pole climb hold"},
            {"start": 5, "end": 8, "caption": "Climbing pole with grip"},
            {"start": 9, "end": 12, "caption": "Floor pose"}
        ]}"""
        result = _parse_edit_plan(plan, [2, 6, 10], 32, minimum_segments=2)
        self.assertEqual(result[0]["caption"], "Strong pole climb hold")
        self.assertEqual(result[1]["caption"], "")
        self.assertEqual(result[2]["caption"], "Floor pose")


    def test_requires_sixty_percent_coverage_for_short_source(self):
        plan = """{"segments": [
            {"start": 0.5, "end": 3.5, "caption": "Opening outfit", "visual_signature": "standing full-body outfit"},
            {"start": 4.5, "end": 7.5, "caption": "Seated pose", "visual_signature": "seated with elbows on knees"},
            {"start": 9.0, "end": 11.0, "caption": "Sunglasses detail", "visual_signature": "close-up holding sunglasses"}
        ]}"""
        result = _parse_edit_plan(
            plan, [1, 5, 10], 12.3,
            target_min_duration=12.3 * 0.60,
            minimum_segments=2,
            minimum_timeline_span=0.35,
        )
        self.assertEqual(len(result), 3)
        self.assertGreaterEqual(sum(x["end"] - x["start"] for x in result), 12.3 * 0.60)

    def test_rejects_short_source_plan_below_sixty_percent(self):
        plan = """{"segments": [
            {"start": 0.5, "end": 2.5, "caption": "Opening look", "visual_signature": "standing full-body outfit"},
            {"start": 4.5, "end": 6.5, "caption": "Seated pose", "visual_signature": "seated with elbows on knees"}
        ]}"""
        result = _parse_edit_plan(
            plan, [1, 5], 12.3,
            target_min_duration=12.3 * 0.60,
            minimum_segments=2,
            minimum_timeline_span=0.35,
        )
        self.assertEqual(result, [])

    def test_accepts_two_distinct_short_source_segments_when_coverage_is_met(self):
        plan = """{"segments": [
            {"start": 0.5, "end": 4.5, "caption": "Opening outfit", "visual_signature": "standing full-body outfit"},
            {"start": 7.5, "end": 11.5, "caption": "Final close-up", "visual_signature": "close-up holding sunglasses"}
        ]}"""
        result = _parse_edit_plan(
            plan, [1, 8], 12.3,
            target_min_duration=12.3 * 0.60,
            minimum_segments=2,
            minimum_timeline_span=0.35,
        )
        self.assertEqual(len(result), 2)




    def test_empty_segment_list_returns_diagnostics_without_unbound_required(self):
        result = _validate_edit_plan(
            '{"segments": []}', [1, 5], 12.3,
            target_min_duration=12.3 * 0.60,
            maximum_duration=12.3 * 0.70,
            minimum_segments=2,
            minimum_timeline_span=0.35,
        )
        self.assertEqual(result["status"], "invalid_ai_response")
        self.assertEqual(result["diagnostics"]["required_moments"], 2)
        self.assertEqual(result["diagnostics"]["accepted_moments"], 0)

    def test_reports_numeric_diagnostics_for_12_3_second_source(self):
        plan = """{"segments": [
            {"start": 0.5, "end": 2.5, "caption": "Opening", "visual_signature": "standing full body pose"},
            {"start": 4.5, "end": 6.5, "caption": "Middle", "visual_signature": "seated side pose"}
        ]}"""
        result = _validate_edit_plan(
            plan, [1, 5], 12.3, target_min_duration=12.3 * 0.60,
            maximum_duration=12.3 * 0.70, minimum_segments=2,
            minimum_timeline_span=0.35,
        )
        self.assertEqual(result["status"], "insufficient_duration")
        self.assertEqual(result["diagnostics"]["source_duration_seconds"], 12.3)
        self.assertEqual(result["diagnostics"]["selected_duration_seconds"], 4.0)
        self.assertEqual(result["diagnostics"]["coverage_percent"], 32.5)
        self.assertEqual(result["diagnostics"]["required_duration_seconds"], 7.38)
        self.assertEqual(result["diagnostics"]["accepted_moments"], 2)


    def test_rejects_short_source_plan_above_seventy_percent(self):
        plan = """{"segments": [
            {"start": 0.5, "end": 5.0, "caption": "Opening pose", "visual_signature": "standing full body with arms raised"},
            {"start": 7.0, "end": 11.5, "caption": "Final detail", "visual_signature": "close-up face with sunglasses"}
        ]}"""
        result = _validate_edit_plan(
            plan, [1, 8], 12.3,
            target_min_duration=12.3 * 0.60,
            maximum_duration=12.3 * 0.70,
            minimum_segments=2,
            minimum_timeline_span=0.35,
        )
        self.assertEqual(result["status"], "duration_out_of_range")
        self.assertEqual(result["diagnostics"]["selected_duration_seconds"], 9.0)
        self.assertEqual(result["diagnostics"]["maximum_duration_seconds"], 8.61)
        self.assertEqual(result["diagnostics"]["coverage_percent"], 73.2)

    def test_accepts_short_source_plan_at_seventy_percent_upper_boundary(self):
        plan = """{"segments": [
            {"start": 0.5, "end": 4.805, "caption": "Opening pose", "visual_signature": "standing full body with arms raised"},
            {"start": 7.0, "end": 11.305, "caption": "Final detail", "visual_signature": "close-up face with sunglasses"}
        ]}"""
        result = _validate_edit_plan(
            plan, [1, 8], 12.3,
            target_min_duration=12.3 * 0.60,
            maximum_duration=12.3 * 0.70,
            minimum_segments=2,
            minimum_timeline_span=0.35,
        )
        self.assertEqual(result["status"], "ready")
        self.assertAlmostEqual(result["diagnostics"]["selected_duration_seconds"], 8.61, places=2)

    def test_reports_repeated_visual_moments_separately(self):
        plan = """{"segments": [
            {"start": 0.5, "end": 4.5, "caption": "Opening look", "visual_signature": "person seated wearing black outfit"},
            {"start": 7.5, "end": 11.5, "caption": "Final look", "visual_signature": "person seated wearing black outfit"}
        ]}"""
        result = _validate_edit_plan(
            plan, [1, 8], 12.3, target_min_duration=12.3 * 0.60,
            maximum_duration=12.3 * 0.70, minimum_segments=2,
            minimum_timeline_span=0.35,
        )
        self.assertEqual(result["status"], "repetitive_visual_moments")

    def test_reports_insufficient_timeline_span(self):
        plan = """{"segments": [
            {"start": 0.5, "end": 4.5, "caption": "First", "visual_signature": "standing full body"},
            {"start": 4.6, "end": 8.6, "caption": "Second", "visual_signature": "close-up face and glasses"}
        ]}"""
        result = _validate_edit_plan(
            plan, [1, 5, 8], 12.3, target_min_duration=12.3 * 0.60,
            maximum_duration=12.3 * 0.70, minimum_segments=2,
            minimum_timeline_span=0.35,
        )
        self.assertEqual(result["status"], "insufficient_timeline_span")

    def test_reports_invalid_ai_json(self):
        result = _validate_edit_plan("not json", [1], 12.3, target_min_duration=7.38)
        self.assertEqual(result["status"], "invalid_ai_response")

    def test_malformed_json_returns_empty_plan(self):
        self.assertEqual(_parse_edit_plan("not json", [1], 10), [])


    def test_short_source_two_moments_must_reach_sixty_percent_coverage(self):
        short_plan = """{"segments": [
            {"start": 0.5, "end": 3.9, "caption": "Opening look", "visual_signature": "standing full-body outfit"},
            {"start": 8.45, "end": 11.85, "caption": "Final detail", "visual_signature": "close-up holding sunglasses"}
        ]}"""
        rejected = _validate_edit_plan(
            short_plan, [1, 10], 12.35,
            target_min_duration=12.35 * 0.60,
            maximum_duration=12.35 * 0.70,
            minimum_segments=2,
            minimum_timeline_span=0.35,
        )
        self.assertEqual(rejected["status"], "insufficient_duration")
        self.assertEqual(rejected["diagnostics"]["selected_duration_seconds"], 6.8)

        sufficient_plan = """{"segments": [
            {"start": 0.5, "end": 4.21, "caption": "Opening look", "visual_signature": "standing full-body outfit"},
            {"start": 8.14, "end": 11.85, "caption": "Final detail", "visual_signature": "close-up holding sunglasses"}
        ]}"""
        accepted = _validate_edit_plan(
            sufficient_plan, [1, 10], 12.35,
            target_min_duration=12.35 * 0.60,
            maximum_duration=12.35 * 0.70,
            minimum_segments=2,
            minimum_timeline_span=0.35,
        )
        self.assertEqual(accepted["status"], "ready")
        self.assertAlmostEqual(accepted["diagnostics"]["selected_duration_seconds"], 7.42, places=2)


    def test_stage47_repairs_two_valid_moments_for_7_68_second_source(self):
        # Reproduces the production diagnostic: two distinct source moments
        # total 4.39s in a 7.68s clip, below the required 4.81s after crossfade.
        short_plan = """{"segments": [
            {"start": 0.25, "end": 2.45, "caption": "Opening pose",
             "visual_signature": "standing full body arms raised"},
            {"start": 5.23, "end": 7.42, "caption": "Final detail",
             "visual_signature": "close up seated pose head turned"}
        ]}"""
        repaired = _expand_short_source_segments(
            short_plan, [0.25, 3.84, 7.42], 7.68, 4.61, 5.38
        )
        self.assertIsNotNone(repaired)
        result = _validate_edit_plan(
            repaired, [0.25, 3.84, 7.42], 7.68,
            target_min_duration=4.61,
            maximum_duration=5.38,
            minimum_segments=2,
            minimum_timeline_span=0.35,
            transition_duration=0.20,
        )
        self.assertEqual(result["status"], "ready")
        self.assertGreaterEqual(
            result["diagnostics"]["selected_duration_seconds"] - 0.20,
            4.61 - 0.01,
        )
        self.assertEqual(len(result["segments"]), 2)
        self.assertLessEqual(result["segments"][0]["end"], result["segments"][1]["start"])
        self.assertTrue(all(0 <= item["start"] < item["end"] <= 7.68 for item in result["segments"]))

    def test_expands_two_short_moments_using_adjacent_source_without_overlap(self):
        short_plan = """{"segments": [
            {"start": 0.5, "end": 3.9, "caption": "Opening look", "visual_signature": "standing full-body outfit"},
            {"start": 8.45, "end": 11.85, "caption": "Final detail", "visual_signature": "close-up holding sunglasses"}
        ]}"""
        repaired = _expand_short_source_segments(
            short_plan, [1, 10], 12.35, 12.35 * 0.60, 12.35 * 0.70
        )
        self.assertIsNotNone(repaired)
        result = _validate_edit_plan(
            repaired, [1, 10], 12.35,
            target_min_duration=12.35 * 0.60,
            maximum_duration=12.35 * 0.70,
            minimum_segments=2,
            minimum_timeline_span=0.35,
            transition_duration=0.20,
        )
        self.assertEqual(result["status"], "ready")
        selected = result["diagnostics"]["selected_duration_seconds"]
        self.assertAlmostEqual(selected - 0.20, 12.35 * 0.60, places=2)
        self.assertLessEqual(result["segments"][0]["end"], result["segments"][1]["start"])
        self.assertTrue(all(item["start"] >= 0 and item["end"] <= 12.35 for item in result["segments"]))

    def test_does_not_expand_when_two_moments_are_visually_repetitive(self):
        short_plan = """{"segments": [
            {"start": 0.5, "end": 3.9, "caption": "Opening look", "visual_signature": "person seated in black outfit"},
            {"start": 8.45, "end": 11.85, "caption": "Final look", "visual_signature": "person seated in black outfit"}
        ]}"""
        repaired = _expand_short_source_segments(
            short_plan, [1, 10], 12.35, 12.35 * 0.60, 12.35 * 0.70
        )
        self.assertIsNone(repaired)




    def test_combines_one_valid_anchor_with_a_distinct_sampled_moment(self):
        anchor = {
            "start": 0.5, "end": 2.0, "caption": "Opening look",
            "visual_signature": "standing full body outfit",
        }
        candidate = """{"segments": [
            {"start": 9.0, "end": 10.5, "caption": "Final detail",
             "visual_signature": "close-up face with sunglasses"}
        ]}"""
        combined = _combine_short_source_anchor(
            anchor, candidate, [1, 5, 10], 12.35
        )
        self.assertIsNotNone(combined)
        result = _expand_short_source_segments(
            combined, [1, 5, 10], 12.35, 12.35 * 0.60, 12.35 * 0.70
        )
        self.assertIsNotNone(result)
        validated = _validate_edit_plan(
            result, [1, 5, 10], 12.35,
            target_min_duration=12.35 * 0.60,
            maximum_duration=12.35 * 0.70,
            minimum_segments=2,
            minimum_timeline_span=0.35,
            transition_duration=0.20,
        )
        self.assertEqual(validated["status"], "ready")
        self.assertEqual(len(validated["segments"]), 2)

    def test_does_not_combine_repeated_visual_anchor(self):
        anchor = {
            "start": 0.5, "end": 2.0, "caption": "Opening look",
            "visual_signature": "person standing in black outfit",
        }
        candidate = """{"segments": [
            {"start": 9.0, "end": 10.5, "caption": "Final look",
             "visual_signature": "person standing in black outfit"}
        ]}"""
        self.assertIsNone(
            _combine_short_source_anchor(anchor, candidate, [1, 10], 12.35)
        )

    def test_does_not_combine_unanchored_or_overlapping_candidate(self):
        anchor = {
            "start": 0.5, "end": 3.0, "caption": "Opening look",
            "visual_signature": "standing full body outfit",
        }
        unanchored = """{"segments": [
            {"start": 8.0, "end": 9.5, "caption": "Detail",
             "visual_signature": "close-up face and sunglasses"}
        ]}"""
        overlapping = """{"segments": [
            {"start": 2.5, "end": 4.0, "caption": "Detail",
             "visual_signature": "close-up face and sunglasses"}
        ]}"""
        self.assertIsNone(
            _combine_short_source_anchor(anchor, unanchored, [1, 10], 12.35)
        )
        self.assertIsNone(
            _combine_short_source_anchor(anchor, overlapping, [1, 3], 12.35)
        )


    def test_detects_repeated_pose_after_ignoring_generic_visual_words(self):
        self.assertTrue(_visual_signatures_are_similar(
            "person in black outfit standing full body camera wide",
            "woman wearing black outfit full body standing pose",
        ))

    def test_accepts_distinct_pose_and_camera_framing(self):
        self.assertFalse(_visual_signatures_are_similar(
            "standing full body with raised arms",
            "close up face holding sunglasses",
        ))

    def test_missing_distinctive_visual_evidence_is_not_treated_as_diverse(self):
        self.assertTrue(_visual_signatures_are_similar(
            "person wearing outfit in scene",
            "woman shown in background",
        ))



    def test_expands_three_distinct_moments_to_minimum_coverage_without_overlap(self):
        short_plan = """{"segments": [
            {"start": 0.5, "end": 2.8, "caption": "Opening pose", "visual_signature": "standing full body arms raised"},
            {"start": 4.2, "end": 6.5, "caption": "Middle action", "visual_signature": "seated side pose elbows on knees"},
            {"start": 9.0, "end": 11.12, "caption": "Final detail", "visual_signature": "close up holding sunglasses"}
        ]}"""
        repaired = _expand_short_source_segments(
            short_plan, [1, 5, 10], 12.35, 12.35 * 0.60, 12.35 * 0.70
        )
        self.assertIsNotNone(repaired)
        result = _validate_edit_plan(
            repaired, [1, 5, 10], 12.35,
            target_min_duration=12.35 * 0.60,
            maximum_duration=12.35 * 0.70,
            minimum_segments=2,
            minimum_timeline_span=0.35,
            transition_duration=0.20,
        )
        self.assertEqual(result["status"], "ready")
        self.assertEqual(len(result["segments"]), 3)
        selected = result["diagnostics"]["selected_duration_seconds"]
        self.assertGreaterEqual(selected - 0.40, 12.35 * 0.60)
        self.assertTrue(all(
            result["segments"][i - 1]["end"] <= result["segments"][i]["start"]
            for i in range(1, len(result["segments"]))
        ))
        self.assertTrue(all(0 <= item["start"] < item["end"] <= 12.35 for item in result["segments"]))

    def test_expansion_keeps_every_original_anchor_inside_its_segment(self):
        short_plan = """{"segments": [
            {"start": 0.5, "end": 2.8, "caption": "Opening pose", "visual_signature": "standing full body arms raised"},
            {"start": 4.2, "end": 6.5, "caption": "Middle action", "visual_signature": "seated side pose elbows on knees"},
            {"start": 9.0, "end": 11.12, "caption": "Final detail", "visual_signature": "close up holding sunglasses"}
        ]}"""
        repaired = _expand_short_source_segments(
            short_plan, [1, 5, 10], 12.35, 12.35 * 0.60, 12.35 * 0.70
        )
        self.assertIsNotNone(repaired)
        import json
        original_segments = json.loads(short_plan)["segments"]
        repaired_segments = json.loads(repaired)["segments"]
        for original, expanded in zip(original_segments, repaired_segments):
            self.assertLessEqual(expanded["start"], original["start"])
            self.assertGreaterEqual(expanded["end"], original["end"])

    def test_does_not_expand_three_moments_when_adjacent_unused_footage_is_insufficient(self):
        short_plan = """{"segments": [
            {"start": 0.5, "end": 2.0, "caption": "First", "visual_signature": "standing full body arms raised"},
            {"start": 2.1, "end": 3.6, "caption": "Second", "visual_signature": "seated side pose elbows on knees"},
            {"start": 3.7, "end": 5.2, "caption": "Third", "visual_signature": "close up holding sunglasses"}
        ]}"""
        repaired = _expand_short_source_segments(
            short_plan, [1, 3, 5], 12.35, 11.5, 12.0
        )
        self.assertIsNone(repaired)


    def test_three_moments_include_two_crossfades_in_minimum_duration(self):
        plan = """{"segments": [
            {"start": 0.5, "end": 3.0, "caption": "Opening pose", "visual_signature": "standing full body arms raised"},
            {"start": 4.2, "end": 6.7, "caption": "Middle action", "visual_signature": "seated side pose elbows on knees"},
            {"start": 9.0, "end": 11.5, "caption": "Final detail", "visual_signature": "close up holding sunglasses"}
        ]}"""
        result = _validate_edit_plan(
            plan, [1, 5, 10], 12.35,
            target_min_duration=12.35 * 0.60,
            maximum_duration=12.35 * 0.70,
            minimum_segments=2,
            minimum_timeline_span=0.35,
            transition_duration=0.20,
        )
        self.assertEqual(result["status"], "insufficient_duration")
        self.assertAlmostEqual(result["diagnostics"]["required_duration_seconds"], 7.81, places=2)

    def test_three_moments_pass_when_selected_source_covers_crossfade_loss(self):
        plan = """{"segments": [
            {"start": 0.5, "end": 3.0, "caption": "Opening pose", "visual_signature": "standing full body arms raised"},
            {"start": 4.2, "end": 6.8, "caption": "Middle action", "visual_signature": "seated side pose elbows on knees"},
            {"start": 9.0, "end": 11.91, "caption": "Final detail", "visual_signature": "close up holding sunglasses"}
        ]}"""
        result = _validate_edit_plan(
            plan, [1, 5, 10], 12.35,
            target_min_duration=12.35 * 0.60,
            maximum_duration=12.35 * 0.70,
            minimum_segments=2,
            minimum_timeline_span=0.35,
            transition_duration=0.20,
        )
        self.assertEqual(result["status"], "ready")
        selected = result["diagnostics"]["selected_duration_seconds"]
        self.assertGreaterEqual(selected - 0.40, 12.35 * 0.60)

    def test_three_moment_repair_expands_to_final_render_minimum(self):
        short_plan = """{"segments": [
            {"start": 0.5, "end": 2.8, "caption": "Opening pose", "visual_signature": "standing full body arms raised"},
            {"start": 4.2, "end": 6.5, "caption": "Middle action", "visual_signature": "seated side pose elbows on knees"},
            {"start": 9.0, "end": 11.12, "caption": "Final detail", "visual_signature": "close up holding sunglasses"}
        ]}"""
        repaired = _expand_short_source_segments(
            short_plan, [1, 5, 10], 12.35, 12.35 * 0.60, 12.35 * 0.70
        )
        self.assertIsNotNone(repaired)
        result = _validate_edit_plan(
            repaired, [1, 5, 10], 12.35,
            target_min_duration=12.35 * 0.60,
            maximum_duration=12.35 * 0.70,
            minimum_segments=2,
            minimum_timeline_span=0.35,
            transition_duration=0.20,
        )
        self.assertEqual(result["status"], "ready")
        selected = result["diagnostics"]["selected_duration_seconds"]
        self.assertGreaterEqual(selected - 0.40, 12.35 * 0.60)
        self.assertTrue(all(
            result["segments"][i - 1]["end"] <= result["segments"][i]["start"]
            for i in range(1, len(result["segments"]))
        ))


    def test_completes_four_long_source_anchors_with_one_distinct_sampled_moment(self):
        anchors = [
            {"start": 0.5, "end": 3.5, "caption": "Opening stance", "visual_signature": "standing full body arms extended"},
            {"start": 7.0, "end": 10.0, "caption": "Raised leg", "visual_signature": "one leg lifted beside pole"},
            {"start": 14.0, "end": 17.0, "caption": "Side rotation", "visual_signature": "torso turned sideways gripping pole"},
            {"start": 22.0, "end": 25.0, "caption": "Floor finish", "visual_signature": "seated on floor legs extended"},
        ]
        candidate = """{"segments": [
            {"start": 28.0, "end": 31.0, "caption": "Final smile",
             "visual_signature": "close view smiling toward camera"}
        ]}"""
        combined = _combine_long_source_moment_completion(
            anchors, candidate, [1, 8, 15, 23, 29], 32.4
        )
        self.assertIsNotNone(combined)
        result = _validate_edit_plan(
            combined, [1, 8, 15, 23, 29], 32.4,
            target_min_duration=15.0,
            minimum_segments=5,
            minimum_timeline_span=0.55,
        )
        self.assertEqual(result["status"], "ready")
        self.assertEqual(len(result["segments"]), 5)

    def test_long_source_completion_reports_specific_candidate_rejection(self):
        anchors = [
            {"start": 0.5, "end": 3.5, "caption": "Opening", "visual_signature": "standing full body arms extended"},
            {"start": 7.0, "end": 10.0, "caption": "Raised leg", "visual_signature": "one leg lifted beside pole"},
            {"start": 14.0, "end": 17.0, "caption": "Side turn", "visual_signature": "torso turned sideways gripping pole"},
            {"start": 22.0, "end": 25.0, "caption": "Floor pose", "visual_signature": "seated on floor legs extended"},
        ]
        repeated = """{\"segments\":[{\"start\":28,\"end\":31,\"caption\":\"Repeat\",\"visual_signature\":\"standing full body arms extended\"}]}"""
        diagnostics = []
        result = _combine_long_source_moment_completion(
            anchors, repeated, [1, 8, 15, 23, 29], 32.4, diagnostics=diagnostics
        )
        self.assertIsNone(result)
        self.assertEqual(diagnostics, ["candidate_visual_signature_too_similar"])
    def test_long_source_completion_rejects_repeated_or_unanchored_moment(self):
        anchors = [
            {"start": 0.5, "end": 3.5, "caption": "Opening", "visual_signature": "standing full body arms extended"},
            {"start": 7.0, "end": 10.0, "caption": "Raised leg", "visual_signature": "one leg lifted beside pole"},
            {"start": 14.0, "end": 17.0, "caption": "Side turn", "visual_signature": "torso turned sideways gripping pole"},
            {"start": 22.0, "end": 25.0, "caption": "Floor pose", "visual_signature": "seated on floor legs extended"},
        ]
        repeated = """{"segments": [
            {"start": 28.0, "end": 31.0, "caption": "Another stance",
             "visual_signature": "standing full body arms extended"}
        ]}"""
        unanchored = """{"segments": [
            {"start": 27.0, "end": 30.0, "caption": "New pose",
             "visual_signature": "close view smiling toward camera"}
        ]}"""
        self.assertIsNone(_combine_long_source_moment_completion(
            anchors, repeated, [1, 8, 15, 23, 29], 32.4
        ))
        self.assertIsNone(_combine_long_source_moment_completion(
            anchors, unanchored, [1, 8, 15, 23, 26], 32.4
        ))

    def test_long_source_completion_rejects_overlapping_moment(self):
        anchors = [
            {"start": 0.5, "end": 3.5, "caption": "Opening", "visual_signature": "standing full body arms extended"},
            {"start": 7.0, "end": 10.0, "caption": "Raised leg", "visual_signature": "one leg lifted beside pole"},
            {"start": 14.0, "end": 17.0, "caption": "Side turn", "visual_signature": "torso turned sideways gripping pole"},
            {"start": 22.0, "end": 25.0, "caption": "Floor pose", "visual_signature": "seated on floor legs extended"},
        ]
        overlapping = """{"segments": [
            {"start": 24.0, "end": 27.0, "caption": "New view",
             "visual_signature": "close view smiling toward camera"}
        ]}"""
        self.assertIsNone(_combine_long_source_moment_completion(
            anchors, overlapping, [1, 8, 15, 23, 26], 32.4
        ))


    def test_completes_three_long_source_anchors_with_two_distinct_sampled_moments(self):
        anchors = [
            {"start": 0.5, "end": 3.5, "caption": "Opening stance", "visual_signature": "standing full body arms extended"},
            {"start": 8.0, "end": 11.0, "caption": "Raised leg", "visual_signature": "one leg lifted beside pole"},
            {"start": 16.0, "end": 19.0, "caption": "Side rotation", "visual_signature": "torso turned sideways gripping pole"},
        ]
        first_candidate = """{"segments": [
            {"start": 23.0, "end": 27.0, "caption": "Floor finish",
             "visual_signature": "seated on floor legs extended"}
        ]}"""
        four_moments = _combine_long_source_moment_completion(
            anchors, first_candidate, [1, 9, 17, 25, 30], 32.4
        )
        self.assertIsNotNone(four_moments)

        import json
        expanded_anchors = json.loads(four_moments)["segments"]
        second_candidate = """{"segments": [
            {"start": 28.0, "end": 32.0, "caption": "Final smile",
             "visual_signature": "close view smiling toward camera"}
        ]}"""
        five_moments = _combine_long_source_moment_completion(
            expanded_anchors, second_candidate, [1, 9, 17, 25, 30], 32.4
        )
        self.assertIsNotNone(five_moments)
        result = _validate_edit_plan(
            five_moments, [1, 9, 17, 25, 30], 32.4,
            target_min_duration=15.0,
            minimum_segments=5,
            minimum_timeline_span=0.55,
        )
        self.assertEqual(result["status"], "ready")
        self.assertEqual(len(result["segments"]), 5)




    def test_long_source_completion_retries_rejected_candidates_until_five_distinct_moments(self):
        anchors = [
            {"start": 0.5, "end": 3.5, "caption": "Opening stance", "visual_signature": "standing full body arms extended"},
            {"start": 7.0, "end": 10.0, "caption": "Raised leg", "visual_signature": "one leg lifted beside pole"},
            {"start": 14.0, "end": 17.0, "caption": "Side rotation", "visual_signature": "torso turned sideways gripping pole"},
        ]
        proposals = [
            # Repeats an already validated visual moment and must be rejected.
            """{"segments":[{"start":19,"end":22,"caption":"Another stance","visual_signature":"standing full body arms extended"}]}""",
            # A distinct fourth moment, anchored at the sampled 23-second frame.
            """{"segments":[{"start":22,"end":25,"caption":"Floor finish","visual_signature":"seated on floor legs extended"}]}""",
            # Repeats the third anchor and must be rejected on the fifth slot.
            """{"segments":[{"start":26,"end":29,"caption":"Side turn","visual_signature":"torso turned sideways gripping pole"}]}""",
            # A distinct fifth moment, anchored at the sampled 29-second frame.
            """{"segments":[{"start":27,"end":30,"caption":"Close detail","visual_signature":"close view smiling toward camera"}]}""",
        ]
        calls = []

        def candidate_provider(current_anchors, rejected_candidates, next_slot):
            calls.append((len(current_anchors), len(rejected_candidates), next_slot))
            return proposals.pop(0)

        completed, attempts = _complete_long_source_moment_anchors(
            anchors, candidate_provider, [1, 8, 15, 20, 23, 29], 32.4,
            required_segments=5, attempts_per_moment=3,
        )
        self.assertEqual(attempts, 4)
        self.assertEqual(len(completed), 5)
        self.assertEqual(calls, [
            (3, 0, 4), (3, 1, 4), (4, 0, 5), (4, 1, 5),
        ])
        result = _validate_edit_plan(
            __import__("json").dumps({"segments": completed}),
            [1, 8, 15, 20, 23, 29], 32.4,
            target_min_duration=15.0, minimum_segments=5,
            minimum_timeline_span=0.55, require_visual_signatures=True,
        )
        self.assertEqual(result["status"], "ready")
        self.assertEqual(len(result["segments"]), 5)

    def test_long_source_completion_stops_after_bounded_rejected_candidates(self):
        anchors = [
            {"start": 0.5, "end": 3.5, "caption": "Opening", "visual_signature": "standing full body arms extended"},
            {"start": 7.0, "end": 10.0, "caption": "Raised leg", "visual_signature": "one leg lifted beside pole"},
            {"start": 14.0, "end": 17.0, "caption": "Side turn", "visual_signature": "torso turned sideways gripping pole"},
        ]
        repeated = """{"segments":[{"start":22,"end":25,"caption":"Repeat","visual_signature":"standing full body arms extended"}]}"""
        calls = []

        def candidate_provider(current_anchors, rejected_candidates, next_slot):
            calls.append(len(rejected_candidates))
            return repeated

        completed, attempts = _complete_long_source_moment_anchors(
            anchors, candidate_provider, [1, 8, 15, 23], 32.4,
            required_segments=5, attempts_per_moment=3,
        )
        self.assertEqual(attempts, 3)
        self.assertEqual(calls, [0, 1, 2])
        self.assertEqual(len(completed), 3)


    def test_additional_frame_sampling_targets_gaps_without_reusing_sampled_timestamps(self):
        from ai_video import _additional_frame_timestamps
        sampled = [round(index * 32.4 / 23, 2) for index in range(24)]
        extra = _additional_frame_timestamps(sampled, 32.4, max_frames=12)
        self.assertEqual(len(extra), 12)
        self.assertTrue(all(0 < stamp < 32.4 for stamp in extra))
        self.assertTrue(all(
            min(abs(stamp - existing) for existing in sampled) >= 0.25
            for stamp in extra
        ))
        self.assertEqual(extra, sorted(extra))

    def test_additional_frames_skip_intervals_already_used_by_selected_moments(self):
        from ai_video import _additional_frame_timestamps
        sampled = [round(index * 32.4 / 23, 2) for index in range(24)]
        used = [(4.0, 8.0), (14.0, 18.0), (23.0, 27.0)]
        extra = _additional_frame_timestamps(
            sampled, 32.4, max_frames=12, excluded_intervals=used
        )
        self.assertEqual(len(extra), 12)
        for stamp in extra:
            self.assertTrue(all(
                stamp < start - 0.35 or stamp > end + 0.35
                for start, end in used
            ))
        self.assertEqual(extra, sorted(extra))
        self.assertEqual(len(extra), len(set(extra)))

    def test_long_source_completion_requires_new_supplemental_frame_anchor(self):
        anchors = [
            {"start": 0.5, "end": 3.5, "caption": "Opening", "visual_signature": "standing full body arms extended"},
            {"start": 7.0, "end": 10.0, "caption": "Raised leg", "visual_signature": "one leg lifted beside pole"},
            {"start": 14.0, "end": 17.0, "caption": "Side turn", "visual_signature": "torso turned sideways gripping pole"},
            {"start": 22.0, "end": 25.0, "caption": "Floor finish", "visual_signature": "seated on floor legs extended"},
        ]
        old_sample_candidate = """{"segments":[{"start":18,"end":21,"caption":"Old sample","visual_signature":"close view smiling toward camera"}]}"""
        new_sample_candidate = """{"segments":[{"start":26,"end":29,"caption":"New sample","visual_signature":"close view smiling toward camera"}]}"""
        rejected = _combine_long_source_moment_completion(
            anchors, old_sample_candidate, [1, 8, 15, 20, 23, 27], 32.4,
            preferred_sampled_times=[27],
        )
        accepted = _combine_long_source_moment_completion(
            anchors, new_sample_candidate, [1, 8, 15, 20, 23, 27], 32.4,
            preferred_sampled_times=[27],
        )
        self.assertIsNone(rejected)
        self.assertIsNotNone(accepted)
        self.assertEqual(len(__import__("json").loads(accepted)["segments"]), 5)

    def test_four_of_five_long_source_moments_reports_exact_shortfall(self):
        plan = """{"segments": [
            {"start": 0.5, "end": 3.5, "caption": "Opening", "visual_signature": "standing full body arms extended"},
            {"start": 7.0, "end": 10.0, "caption": "Raised leg", "visual_signature": "one leg lifted beside pole"},
            {"start": 14.0, "end": 17.0, "caption": "Side turn", "visual_signature": "torso turned sideways gripping pole"},
            {"start": 22.0, "end": 25.0, "caption": "Floor finish", "visual_signature": "seated on floor legs extended"}
        ]}"""
        result = _validate_edit_plan(
            plan, [1, 8, 15, 23], 32.4,
            target_min_duration=15.0, minimum_segments=5,
            minimum_timeline_span=0.55, require_visual_signatures=True,
        )
        self.assertEqual(result["status"], "too_few_moments")
        self.assertEqual(result["diagnostics"]["accepted_moments"], 4)
        self.assertEqual(result["diagnostics"]["required_moments"], 5)
        self.assertIn("4 of 5", result["diagnostics"]["failure_reason"])

    def test_planning_prompt_requires_original_frame_evidence(self):
        self.assertIn("inspect the attached original images yourself", FRAME_GROUNDING_GUIDANCE)
        self.assertIn("whose timestamp lies inside that segment", FRAME_GROUNDING_GUIDANCE)
        self.assertIn("Never invent or substitute a person", FRAME_GROUNDING_GUIDANCE)

    def test_frame_grounded_input_attaches_exact_timestamp_and_original_image(self):
        with tempfile.TemporaryDirectory() as directory:
            frame_path = Path(directory) / "frame.jpg"
            frame_path.write_bytes(b"verified-frame-bytes")
            payload = _build_frame_grounded_input(
                "Check this source frame.", [(frame_path, 12.345)]
            )
        self.assertEqual(len(payload), 1)
        content = payload[0]["content"]
        self.assertEqual(content[0]["text"], "Check this source frame.")
        self.assertIn("12.35 seconds", content[1]["text"])
        self.assertEqual(content[2]["type"], "input_image")
        self.assertTrue(content[2]["image_url"].startswith("data:image/jpeg;base64,"))

    def test_too_few_moments_keeps_one_valid_anchor_in_validated_segments(self):
        plan = """{"segments": [
            {"start": 1.0, "end": 3.0, "caption": "Opening pose",
             "visual_signature": "standing full body arms raised"},
            {"start": 4.0, "end": 4.8, "caption": "Too short",
             "visual_signature": "seated floor pose legs extended"}
        ]}"""
        result = _validate_edit_plan(
            plan, [2.0, 4.5], 10.0,
            target_min_duration=6.0, maximum_duration=7.0,
            minimum_segments=2, minimum_timeline_span=0.35,
            require_visual_signatures=True, transition_duration=0.20,
        )
        self.assertEqual(result["status"], "too_few_moments")
        self.assertEqual(result["segments"], [])
        self.assertEqual(len(result["validated_segments"]), 1)
        self.assertEqual(result["validated_segments"][0]["start"], 1.0)
        self.assertEqual(result["diagnostics"]["accepted_moments"], 1)


    def test_caption_retry_recovers_from_incomplete_body_part_phrase(self):
        from types import SimpleNamespace

        class FakeResponses:
            def __init__(self):
                self.outputs = [
                    "Standing with one leg extended forward and arms",
                    "Standing side pose",
                ]
                self.inputs = []

            def create(self, **kwargs):
                self.inputs.append(kwargs["input"])
                return SimpleNamespace(output_text=self.outputs.pop(0))

        class FakeClient:
            def __init__(self):
                self.responses = FakeResponses()

        with tempfile.TemporaryDirectory() as directory:
            frame = Path(directory) / "source.jpg"
            frame.write_bytes(b"verified source frame")
            client = FakeClient()
            segments = [{"start": 1.0, "end": 3.0, "caption": "", "visual_signature": "standing pose"}]
            result = _generate_distinct_montage_captions(
                segments, [(frame, 2.0)], client
            )

        self.assertEqual(result[0]["caption"], "Standing side pose")
        self.assertEqual(len(client.responses.inputs), 2)
        retry_text = client.responses.inputs[1][0]["content"][0]["text"]
        self.assertIn("unfinished", retry_text)
        self.assertIn("simple standalone pose phrase", retry_text)
        self.assertIn("Standing with one leg extended forward and arms", retry_text)
        self.assertIn("Rejected candidates for this segment", retry_text)


    def test_caption_retry_logs_raw_cleaned_normalized_rule_and_segment_summary(self):
        import logging
        from types import SimpleNamespace

        class FakeResponses:
            def __init__(self):
                self.outputs = [
                    "Standing with one leg extended forward and arms",
                    "Standing side pose",
                ]

            def create(self, **kwargs):
                return SimpleNamespace(output_text=self.outputs.pop(0))

        class FakeClient:
            def __init__(self):
                self.responses = FakeResponses()

        with tempfile.TemporaryDirectory() as directory:
            frame = Path(directory) / "source.jpg"
            frame.write_bytes(b"verified source frame")
            client = FakeClient()
            segments = [{"start": 1.0, "end": 3.0, "caption": "",
                         "visual_signature": "standing pose"}]
            with self.assertLogs("ai_video", level="WARNING") as captured:
                result = _generate_distinct_montage_captions(
                    segments, [(frame, 2.0)], client
                )

        self.assertEqual(result[0]["caption"], "Standing side pose")
        logs = "\\n".join(captured.output)
        self.assertIn("raw='Standing with one leg extended forward and arms'", logs)
        self.assertIn("cleaned='Standing with one leg extended forward and arms'", logs)
        self.assertIn("normalized='standing with one leg extended forward and arms'", logs)
        self.assertIn("rejection_rule=incomplete_caption", logs)
        self.assertIn("montage_caption_segment_summary", logs)
        self.assertIn("final_caption='Standing side pose'", logs)
        self.assertIn('"accepted": true', logs.lower())

    def test_caption_cleaner_rejects_overlength_instead_of_truncating(self):
        from ai_video import _clean_montage_caption, _is_complete_montage_caption

        overlength = "Standing with one arm gripping pole and one arm extended sideward"
        self.assertEqual(_clean_montage_caption(overlength, limit=48), "")
        self.assertFalse(_is_complete_montage_caption(overlength))
        self.assertEqual(_clean_montage_caption("Standing side pose", limit=48),
                         "Standing side pose")
        self.assertTrue(_is_complete_montage_caption("Standing side pose"))


    def test_caption_logs_keep_original_segment_index_when_caption_is_empty(self):
        import logging
        from types import SimpleNamespace

        class FakeResponses:
            def create(self, **kwargs):
                return SimpleNamespace(output_text="Standing side pose")

        class FakeClient:
            responses = FakeResponses()

        with tempfile.TemporaryDirectory() as directory:
            frame = Path(directory) / "source.jpg"
            frame.write_bytes(b"verified source frame")
            segments = [
                {"start": 0.0, "end": 1.0, "caption": "", "visual_signature": "unclear"},
                {"start": 1.0, "end": 3.0, "caption": "", "visual_signature": "standing"},
            ]
            frames = [(frame, 2.0)]
            with self.assertLogs("ai_video", level="WARNING") as captured:
                result = _generate_distinct_montage_captions(segments, frames, FakeClient())

        logs = "\\n".join(captured.output)
        self.assertEqual(result[0]["caption"], "")
        self.assertEqual(result[1]["caption"], "Standing side pose")
        self.assertIn("montage_caption_segment_summary segment=1 start=0.00", logs)
        self.assertIn("montage_caption_attempt segment=2 start=1.00", logs)
        self.assertIn("montage_caption_segment_summary segment=2 start=1.00", logs)

    def test_caption_diagnostic_normalization_is_case_and_punctuation_stable(self):
        self.assertEqual(
            _normalize_caption_diagnostic("  Standing SIDE-pose!  "),
            "standing side pose",
        )


if __name__ == "__main__":
    unittest.main()


class OpenAICreditErrorMessageTests(unittest.TestCase):

    def test_recognizes_configured_spend_limit_429(self):
        from types import SimpleNamespace
        from ai_video import openai_credit_error_message

        error = SimpleNamespace(
            status_code=429,
            body={"error": {
                "code": "rate_limit_exceeded",
                "message": "Your API key has reached its configured spend limit.",
            }},
        )
        message = openai_credit_error_message(error)
        self.assertIsNotNone(message)
        self.assertIn("spend limit", message.lower())
        self.assertIn("No montage was created", message)

    def test_recognizes_spend_limit_in_exception_text(self):
        from ai_video import openai_credit_error_message

        error = Exception("429 Your API key has reached its configured spend limit.")
        error.status_code = 429
        message = openai_credit_error_message(error)
        self.assertIsNotNone(message)
        self.assertIn("spend limit", message.lower())

    def test_does_not_relabel_other_429_as_billing_error(self):
        from types import SimpleNamespace
        from ai_video import openai_credit_error_message

        error = SimpleNamespace(
            status_code=429,
            body={"error": {
                "code": "rate_limit_exceeded",
                "message": "Rate limit reached for requests per minute.",
            }},
        )
        self.assertIsNone(openai_credit_error_message(error))


class StrictAIPlanPromptContractTests(unittest.TestCase):
    def test_retry_contract_requires_exact_numeric_start_end_keys(self):
        from ai_video import EDIT_PLAN_JSON_CONTRACT, _append_edit_plan_json_contract

        prompt = _append_edit_plan_json_contract("Return corrected JSON.")
        self.assertIn('"start"', prompt)
        self.assertIn('"end"', prompt)
        self.assertIn("numeric start and end keys exactly", prompt)
        self.assertIn("do not use start_time, end_time", prompt)
        self.assertIn("Never infer or substitute timestamps", prompt)
        self.assertTrue(prompt.startswith("Return corrected JSON."))
        self.assertIn(EDIT_PLAN_JSON_CONTRACT, prompt)


class StrictAITimestampParsingTests(unittest.TestCase):
    def _validate(self, raw):
        from ai_video import _validate_edit_plan
        return _validate_edit_plan(raw, [2.0], 10.0, minimum_segments=1)

    def test_accepts_valid_json_numeric_timestamps(self):
        result = self._validate('{"segments":[{"start":1.0,"end":3.0,"visual_signature":"distinct grounded pose"}]}')
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["segments"][0]["start"], 1.0)

    def test_accepts_markdown_wrapped_json(self):
        result = self._validate("```json" + chr(10) + '{"segments":[{"start":1,"end":3,"visual_signature":"distinct grounded pose"}]}' + chr(10) + "```")
        self.assertEqual(result["status"], "ready")

    def test_reports_missing_start_or_end_key(self):
        result = self._validate('{"segments":[{"start":1}]}')
        self.assertEqual(result["diagnostics"]["rejected_candidate_counts"]["missing_key"], 1)

    def test_reports_null_timestamp(self):
        result = self._validate('{"segments":[{"start":null,"end":3}]}')
        self.assertEqual(result["diagnostics"]["rejected_candidate_counts"]["null_value"], 1)

    def test_rejects_string_timestamp_as_invalid_type(self):
        result = self._validate('{"segments":[{"start":"1","end":3}]}')
        self.assertEqual(result["diagnostics"]["rejected_candidate_counts"]["invalid_type"], 1)

    def test_rejects_boolean_timestamp_as_invalid_type(self):
        result = self._validate('{"segments":[{"start":true,"end":3}]}')
        self.assertEqual(result["diagnostics"]["rejected_candidate_counts"]["invalid_type"], 1)

    def test_rejects_non_finite_timestamp(self):
        result = self._validate('{"segments":[{"start":NaN,"end":3}]}')
        self.assertEqual(result["diagnostics"]["rejected_candidate_counts"]["invalid_number"], 1)

    def test_reports_source_bounds_violation(self):
        result = self._validate('{"segments":[{"start":-1,"end":3}]}')
        self.assertEqual(result["diagnostics"]["rejected_candidate_counts"]["out_of_bounds"], 1)

    def test_logs_limited_raw_plan_and_timestamp_field_types(self):
        with self.assertLogs("ai_video", level="WARNING") as captured:
            self._validate('{"segments":[{"start":"1","end":3}]}')
        logs = "\\n".join(captured.output)
        self.assertIn("montage_ai_plan_raw_preview", logs)
        self.assertIn("montage_ai_timestamp_fields", logs)
        self.assertIn('"type": "str"', logs)


class MontageCaptionRegressionTests(unittest.TestCase):

    def test_caption_within_final_48_character_limit_survives_cleanup(self):
        caption = "Standing side pose with bent arms"
        self.assertLessEqual(len(caption), 48)
        self.assertEqual(_clean_montage_caption(caption, limit=48), caption)

    def test_distinct_side_and_back_poses_with_shared_words_are_not_duplicates(self):
        side_pose = "Standing side pose with bent arms"
        back_pose = "Standing back pose with raised arms"
        self.assertFalse(_captions_are_too_similar(side_pose, back_pose))

    def test_near_duplicate_pose_wording_is_still_rejected(self):
        first = "Standing side pose with bent arms"
        near_duplicate = "Standing side pose and bent arms"
        self.assertTrue(_captions_are_too_similar(first, near_duplicate))


if __name__ == "__main__":
    unittest.main()


class FinalMontageCaptionValidationTests(unittest.TestCase):
    def test_rejects_duplicate_caption_in_adjacent_segments(self):
        from ai_video import _validate_final_montage_captions

        segments = [
            {"caption": "Standing side pose with bent arms"},
            {"caption": "Standing side pose with bent arms"},
        ]
        with self.assertRaisesRegex(ValueError, "segments 1 and 2"):
            _validate_final_montage_captions(segments)

    def test_accepts_distinct_adjacent_pose_captions(self):
        from ai_video import _validate_final_montage_captions

        segments = [
            {"caption": "Standing side pose with bent arms"},
            {"caption": "Standing back pose with raised arms"},
        ]
        self.assertIs(_validate_final_montage_captions(segments), segments)


class MontageCaptionStrictRegressionTests(unittest.TestCase):
    """Regression cases for strict caption cleanup and pose similarity."""

    def test_complete_caption_at_48_char_limit_survives_cleanup(self):
        from ai_video import _is_complete_montage_caption

        caption = "Standing side pose with both arms raised high"
        self.assertLessEqual(len(caption), 48)
        self.assertEqual(_clean_montage_caption(caption, limit=48), caption)
        self.assertTrue(_is_complete_montage_caption(caption))

    def test_cleanup_does_not_remove_dangling_connector(self):
        from ai_video import _is_complete_montage_caption

        caption = "Elegant knee lift while"
        cleaned = _clean_montage_caption(caption, limit=48)
        self.assertEqual(cleaned, caption)
        self.assertFalse(_is_complete_montage_caption(cleaned))

    def test_cleanup_does_not_rewrite_incomplete_body_position(self):
        from ai_video import _is_complete_montage_caption

        caption = "Standing with one leg extended forward and arms"
        cleaned = _clean_montage_caption(caption, limit=48)
        self.assertEqual(cleaned, caption)
        self.assertFalse(_is_complete_montage_caption(cleaned))

    def test_distinct_arm_positions_with_shared_pose_words_are_not_duplicates(self):
        first = "Standing side pose with both arms raised"
        second = "Standing side pose with one arm lowered"
        self.assertFalse(_captions_are_too_similar(first, second))

    def test_semantic_paraphrase_of_same_pose_is_rejected(self):
        first = "Standing side pose with bent arms"
        second = "Sideways stance with flexed elbows"
        self.assertTrue(_captions_are_too_similar(first, second))

    def test_final_validation_rejects_incomplete_caption_that_cleanup_would_shorten(self):
        from ai_video import _validate_final_montage_captions

        segments = [
            {"caption": "Elegant knee lift while"},
            {"caption": "Seated pose with legs extended"},
        ]
        with self.assertRaisesRegex(ValueError, "segment 1"):
            _validate_final_montage_captions(segments)
