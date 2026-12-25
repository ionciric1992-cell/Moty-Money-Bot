import unittest

from ai_video import _caption_rate_limit_retry_delay


class CaptionRateLimitRetryTests(unittest.TestCase):
    def test_non_429_error_does_not_trigger_wait(self):
        error = type("APIError", (), {"status_code": 500})()
        self.assertIsNone(_caption_rate_limit_retry_delay(error, 0))

    def test_429_uses_retry_after_header(self):
        response = type("Response", (), {"headers": {"retry-after": "4.5"}})()
        error = type("RateLimitError", (), {"status_code": 429, "response": response})()
        self.assertEqual(_caption_rate_limit_retry_delay(error, 0), 4.5)

    def test_429_falls_back_to_exponential_delay(self):
        error = type("RateLimitError", (), {"status_code": 429})()
        self.assertEqual(_caption_rate_limit_retry_delay(error, 0), 1.0)
        self.assertEqual(_caption_rate_limit_retry_delay(error, 2), 4.0)

    def test_429_delay_is_capped(self):
        response = type("Response", (), {"headers": {"Retry-After": "90"}})()
        error = type("RateLimitError", (), {"status_code": 429, "response": response})()
        self.assertEqual(_caption_rate_limit_retry_delay(error, 0), 12.0)


if __name__ == "__main__":
    unittest.main()
