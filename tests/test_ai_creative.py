import json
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



    def test_generate_brief_accepts_ui_durations_and_rejects_20(self):
        from unittest.mock import patch
        from types import SimpleNamespace

        def fake_create(**kwargs):
            user_prompt = kwargs["messages"][1]["content"]
            count = 2 if "exactly 2 distinct scenes" in user_prompt else 3
            scenes = [{"duration_seconds": 5, "prompt": f"scene {i}"} for i in range(count)]
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
                content=json.dumps({"title": "Test", "concept": "Concept", "scenes": scenes})
            ))])

        fake_client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=fake_create)))
        with patch.dict("os.environ", {"OPENAI_API_KEY": "test-key"}), \\
             patch.object(ai_creative, "OpenAI", return_value=fake_client):
            self.assertEqual(len(ai_creative.generate_creative_brief("style", "audience", "", 10)["scenes"]), 2)
            self.assertEqual(len(ai_creative.generate_creative_brief("style", "audience", "", 15)["scenes"]), 3)
            with self.assertRaisesRegex(ValueError, "10 or 15 seconds"):
                ai_creative.generate_creative_brief("style", "audience", "", 20)

if __name__ == "__main__":
    unittest.main()
