import unittest
from types import SimpleNamespace

from ai_video import openai_credit_error_message


class OpenAICreditErrorTests(unittest.TestCase):
    def test_detects_exhausted_credits_from_openai_error_body(self):
        error = SimpleNamespace(
            status_code=429,
            body={"error": {
                "code": "insufficient_quota",
                "message": "You have no credits remaining.",
            }},
        )
        message = openai_credit_error_message(error)
        self.assertIsNotNone(message)
        self.assertIn("API credits are exhausted", message)
        self.assertIn("will not", message)

    def test_detects_credit_exhaustion_from_error_text(self):
        error = SimpleNamespace(
            status_code=429,
            body=None,
            __str__=lambda self: "You have no credits remaining",
        )
        message = openai_credit_error_message(
            RuntimeError("429 You have no credits remaining")
        )
        self.assertIsNotNone(message)
        self.assertIn("No montage was created", message)

    def test_does_not_mislabel_regular_rate_limit_as_billing_error(self):
        error = SimpleNamespace(
            status_code=429,
            body={"error": {
                "code": "rate_limit_exceeded",
                "message": "Too many requests. Please try again later.",
            }},
        )
        self.assertIsNone(openai_credit_error_message(error))

    def test_non_429_error_is_not_reported_as_credit_exhaustion(self):
        error = SimpleNamespace(
            status_code=500,
            body={"error": {"message": "Internal server error"}},
        )
        self.assertIsNone(openai_credit_error_message(error))


if __name__ == "__main__":
    unittest.main()
