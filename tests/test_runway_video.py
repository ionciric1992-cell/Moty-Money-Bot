import os
import tempfile
import unittest
from unittest.mock import patch

import runway_video


class FakeResponse:
    def __init__(self, payload=None, status_code=200, chunks=None):
        self.payload = payload or {}
        self.status_code = status_code
        self.chunks = chunks or [b"mock-video"]

    def json(self):
        return self.payload

    def iter_content(self, chunk_size):
        return iter(self.chunks)


class FakeSession:
    def __init__(self, post_response=None, get_responses=None):
        self.post_response = post_response or FakeResponse({"id": "task-12345678"})
        self.get_responses = list(get_responses or [])
        self.calls = []

    def post(self, url, **kwargs):
        self.calls.append(("POST", url, kwargs))
        return self.post_response

    def get(self, url, **kwargs):
        self.calls.append(("GET", url, kwargs))
        if "stream" in kwargs:
            return FakeResponse(chunks=[b"video"])
        return self.get_responses.pop(0)


class RunwayVideoTests(unittest.TestCase):
    def test_job_cost_applies_provider_minimum(self):
        self.assertEqual(runway_video.estimate_job_cost([
            {"duration_seconds": 4}, {"duration_seconds": 5}
        ]), 1.92)

    def test_job_cost_rejects_more_than_three_scenes(self):
        with self.assertRaises(ValueError):
            runway_video.estimate_job_cost([{"duration_seconds": 5}] * 4)

    def test_missing_secret_stops_before_api_call(self):
        with patch.dict(os.environ, {"RUNWAYML_API_SECRET": ""}):
            with self.assertRaisesRegex(ValueError, "not configured"):
                runway_video.start_text_to_video("fashion film", session=FakeSession())

    def test_create_task_uses_vertical_seedance_flash(self):
        session = FakeSession()
        with patch.dict(os.environ, {"RUNWAYML_API_SECRET": "test-secret"}):
            task_id = runway_video.start_text_to_video("fashion editorial", session=session)
        self.assertEqual(task_id, "task-12345678")
        body = session.calls[0][2]["json"]
        self.assertEqual(body["model"], "seedance2_5_flash")
        self.assertEqual(body["ratio"], "720:1280")

    def test_poll_returns_ephemeral_output_url(self):
        session = FakeSession(get_responses=[
            FakeResponse({"status": "RUNNING"}),
            FakeResponse({"status": "SUCCEEDED", "output": ["https://cdn.example/video.mp4"]}),
        ])
        with patch.dict(os.environ, {"RUNWAYML_API_SECRET": "test-secret"}), \
             patch.object(runway_video, "POLL_INTERVAL_SECONDS", 0):
            url = runway_video.wait_for_task("task-12345678", session=session)
        self.assertEqual(url, "https://cdn.example/video.mp4")

    def test_download_saves_file(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = runway_video.download_output(
                "https://cdn.example/video.mp4",
                os.path.join(temp_dir, "out.mp4"),
                session=FakeSession(),
            )
            with open(path, "rb") as handle:
                self.assertEqual(handle.read(), b"video")


if __name__ == "__main__":
    unittest.main()
