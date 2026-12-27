import unittest

import ai_creative


class CreativeBriefValidationTests(unittest.TestCase):
    def test_cost_estimate_for_three_five_second_scenes(self):
        self.assertEqual(ai_creative.estimate_runway_cost(5, 3), 3.0)

    def test_cost_estimate_rejects_more_than_three_scenes(self):
        with self.assertRaises(ValueError):
            ai_creative.estimate_runway_cost(5, 4)

    def test_brief_normalizes_scene_numbers_and_text(self):
        result = ai_creative.validate_creative_brief({
            "title": "  Summer   street style ",
            "concept": "A coordinated fashion story",
            "scenes": [
                {"duration_seconds": 5, "prompt": "  walking   in city ", "on_screen_text": "Look 1"},
                {"duration_seconds": 5, "prompt": " close-up accessories ", "transition": "match cut"},
            ],
        })
        self.assertEqual(result["title"], "Summer street style")
        self.assertEqual(result["scenes"][0]["scene"], 1)
        self.assertEqual(result["scenes"][0]["prompt"], "walking in city")
        self.assertEqual(result["scenes"][1]["scene"], 2)

    def test_brief_rejects_empty_prompt(self):
        with self.assertRaises(ValueError):
            ai_creative.validate_creative_brief({
                "title": "Test", "concept": "Test concept",
                "scenes": [{"duration_seconds": 5, "prompt": " "}],
            })

    def test_brief_rejects_too_many_scenes(self):
        with self.assertRaises(ValueError):
            ai_creative.validate_creative_brief({
                "title": "Test", "concept": "Test concept",
                "scenes": [
                    {"duration_seconds": 5, "prompt": "scene one"},
                    {"duration_seconds": 5, "prompt": "scene two"},
                    {"duration_seconds": 5, "prompt": "scene three"},
                    {"duration_seconds": 5, "prompt": "scene four"},
                ],
            })


if __name__ == "__main__":
    unittest.main()
