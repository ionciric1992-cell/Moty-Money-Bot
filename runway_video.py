"""Runway Dev video generation adapter with explicit spend and timeout guards."""
import os
import re
import time
from pathlib import Path
from urllib.parse import urlparse

import requests

API_BASE = "https://api.dev.runwayml.com/v1"
API_VERSION = "2024-11-06"
MODEL = os.getenv("RUNWAY_VIDEO_MODEL", "seedance2_5_flash")
MAX_SCENES_PER_JOB = 3
MAX_SCENE_SECONDS = 5
DEFAULT_COST_CAP_USD = 3.00
PRICE_PER_SECOND_USD = 0.20
MIN_GENERATION_COST_USD = 0.52
REQUEST_TIMEOUT = 30
POLL_INTERVAL_SECONDS = 5
MAX_WAIT_SECONDS = 600
MAX_OUTPUT_BYTES = 150 * 1024 * 1024


def estimate_job_cost(scenes):
    if not isinstance(scenes, list) or not 1 <= len(scenes) <= MAX_SCENES_PER_JOB:
        raise ValueError(f"Generation is limited to 1–{MAX_SCENES_PER_JOB} scenes per job.")
    total = 0.0
    for scene in scenes:
        seconds = scene.get("duration_seconds", MAX_SCENE_SECONDS)
        if not isinstance(seconds, int) or seconds < 4 or seconds > MAX_SCENE_SECONDS:
            raise ValueError("Runway scenes must be 4–5 seconds in this MVP.")
        total += max(MIN_GENERATION_COST_USD, seconds * PRICE_PER_SECOND_USD)
    return round(total, 2)


def _headers():
    key = os.getenv("RUNWAYML_API_SECRET", "").strip()
    if not key:
        raise ValueError("RUNWAYML_API_SECRET is not configured. No paid video generation was started.")
    return {
        "Authorization": f"Bearer {key}",
        "X-Runway-Version": API_VERSION,
        "Content-Type": "application/json",
    }


def start_text_to_video(prompt, duration=5, ratio="720:1280", session=requests):
    prompt = re.sub(r"\s+", " ", str(prompt or "")).strip()
    if not prompt or len(prompt) > 1000:
        raise ValueError("Video prompt must contain 1–1000 characters.")
    if not isinstance(duration, int) or duration < 4 or duration > MAX_SCENE_SECONDS:
        raise ValueError("Scene duration must be 4 or 5 seconds.")
    if ratio not in {"720:1280", "1280:720"}:
        raise ValueError("Unsupported video aspect ratio.")
    response = session.post(
        f"{API_BASE}/text_to_video",
        headers=_headers(),
        json={"model": MODEL, "promptText": prompt, "ratio": ratio, "duration": duration},
        timeout=REQUEST_TIMEOUT,
    )
    if response.status_code >= 400:
        raise RuntimeError(f"Runway task creation failed (HTTP {response.status_code}).")
    payload = response.json()
    task_id = payload.get("id")
    if not isinstance(task_id, str) or not task_id:
        raise RuntimeError("Runway returned no task ID.")
    return task_id


def wait_for_task(task_id, session=requests, max_wait=MAX_WAIT_SECONDS):
    if not re.fullmatch(r"[A-Za-z0-9-]{8,80}", str(task_id or "")):
        raise ValueError("Invalid Runway task ID.")
    deadline = time.monotonic() + max_wait
    while time.monotonic() < deadline:
        response = session.get(
            f"{API_BASE}/tasks/{task_id}",
            headers=_headers(),
            timeout=REQUEST_TIMEOUT,
        )
        if response.status_code >= 400:
            raise RuntimeError(f"Runway task status failed (HTTP {response.status_code}).")
        data = response.json()
        status = str(data.get("status", "")).upper()
        if status == "SUCCEEDED":
            output = data.get("output")
            if not isinstance(output, list) or not output or not isinstance(output[0], str):
                raise RuntimeError("Runway succeeded but returned no video output URL.")
            parsed = urlparse(output[0])
            if parsed.scheme != "https" or not parsed.netloc:
                raise RuntimeError("Runway returned an invalid output URL.")
            return output[0]
        if status in {"FAILED", "CANCELED"}:
            raise RuntimeError(f"Runway video generation ended with status {status}.")
        time.sleep(POLL_INTERVAL_SECONDS)
    raise TimeoutError("Runway video generation timed out; do not retry automatically.")


def download_output(output_url, destination, session=requests):
    parsed = urlparse(str(output_url))
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError("Output URL must be HTTPS.")
    response = session.get(output_url, stream=True, timeout=REQUEST_TIMEOUT)
    if response.status_code >= 400:
        raise RuntimeError(f"Runway output download failed (HTTP {response.status_code}).")
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".part")
    total = 0
    try:
        with temporary.open("wb") as handle:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if not chunk:
                    continue
                total += len(chunk)
                if total > MAX_OUTPUT_BYTES:
                    raise ValueError("Generated video exceeds the 150 MB download limit.")
                handle.write(chunk)
        if total <= 0:
            raise RuntimeError("Runway returned an empty video file.")
        temporary.replace(destination)
    finally:
        if temporary.exists():
            temporary.unlink()
    return destination
