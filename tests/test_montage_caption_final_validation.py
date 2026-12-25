import unittest

from ai_video import (
    _build_caption_retry_instruction,
    _is_complete_montage_caption,
    _validate_final_montage_captions,
)


class MontageCaptionFinalValidationTests(unittest.TestCase):
    def test_retry_instruction_names_rejected_candidates_and_distinct_visual_focus(self):
        instruction = _build_caption_retry_instruction(
            ["Standing side pose"],
            ["Standing side position with raised knee"],
            "duplicate_or_semantically_similar",
        )
        self.assertIn("Rejected candidates for this segment", instruction)
        self.assertIn("Standing side position with raised knee", instruction)
        self.assertIn("different clearly visible pose", instruction)
        self.assertIn("return an empty string", instruction)

    def test_rejects_incomplete_body_part_conjunction(self):
        self.assertFalse(
            _is_complete_montage_caption(
                "Standing with one leg extended forward and arms"
            )
        )

    def test_accepts_complete_caption_with_body_part_detail(self):
        self.assertTrue(
            _is_complete_montage_caption(
                "Standing with one leg extended"
            )
        )
        self.assertTrue(
            _is_complete_montage_caption(
                "Seated pose with arms raised"
            )
        )

    def test_rejects_caption_cut_off_at_length_limit(self):
        self.assertFalse(
            _is_complete_montage_caption(
                "Standing with one leg extended forward and arms extended overhead"
            )
        )

    def test_final_gate_rejects_empty_caption_without_fallback(self):
        with self.assertRaisesRegex(ValueError, "segment 2"):
            _validate_final_montage_captions([
                {"caption": "Standing pose"},
                {"caption": ""},
            ])

    def test_final_gate_rejects_exact_and_semantic_duplicates(self):
        with self.assertRaisesRegex(ValueError, "segments 1 and 2"):
            _validate_final_montage_captions([
                {"caption": "Back-facing pole climb"},
                {"caption": "Pole climb from behind"},
            ])

    def test_final_gate_allows_distinct_pose_descriptions_with_shared_topic(self):
        segments = [
            {"caption": "Standing side pose"},
            {"caption": "Seated floor position"},
            {"caption": "Raised leg extension"},
        ]
        self.assertIs(_validate_final_montage_captions(segments), segments)

    def test_allows_distinct_pose_captions_sharing_common_action_words(self):
        from ai_video import _captions_are_too_similar

        self.assertFalse(_captions_are_too_similar(
            "Standing with one leg raised",
            "Standing side pose with arms extended",
        ))

    def test_still_rejects_short_rephrased_same_action(self):
        from ai_video import _captions_are_too_similar

        self.assertTrue(_captions_are_too_similar(
            "Pole climb from behind",
            "Back-facing pole climb",
        ))


if __name__ == "__main__":
    unittest.main()
