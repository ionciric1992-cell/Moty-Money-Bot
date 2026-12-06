
import os
import re
import base64
import subprocess
import tempfile

from pathlib import Path

from openai import OpenAI


UPLOAD_DIR = Path("/data/uploads")
MODEL = os.getenv("OPENAI_VISION_MODEL", "gpt-4.1-mini")

ALLOWED_EXTENSIONS = {".mp4", ".mov", ".webm"}
MAX_FRAMES = 5


def validate_video_filename(filename):
    if not isinstance(filename, str):
        raise ValueError("Invalid filename.")

    if not re.fullmatch(
        r"[0-9a-f]{32}\.(mp4|mov|webm)",
        filename
    ):
        raise ValueError("Invalid video filename.")

    path = UPLOAD_DIR / filename

    if not path.is_file():
        raise ValueError("Video file was not found.")

    if path.stat().st_size <= 0:
        raise ValueError("Video file is empty.")

    return path


def get_video_duration(path):
    command = [
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(path),
    ]

    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )

    duration = float(result.stdout.strip())

    if duration <= 0:
        raise ValueError("Could not determine video duration.")

    return duration


def extract_frames(video_path, output_dir):
    duration = get_video_duration(video_path)

    timestamps = [
        duration * 0.05,
        duration * 0.25,
        duration * 0.50,
        duration * 0.75,
        duration * 0.95,
    ]

    frames = []

    for index, timestamp in enumerate(timestamps[:MAX_FRAMES]):
        output_path = output_dir / f"frame_{index}.jpg"

        command = [
            "ffmpeg",
            "-y",
            "-ss", str(timestamp),
            "-i", str(video_path),
            "-frames:v", "1",
            "-vf", "scale=768:-1",
            "-q:v", "4",
            str(output_path),
        ]

        subprocess.run(
            command,
            capture_output=True,
            timeout=45,
            check=True,
        )

        if output_path.is_file() and output_path.stat().st_size > 0:
            frames.append(output_path)

    if not frames:
        raise ValueError("Could not extract video frames.")

    return frames, duration


def analyze_video(filename):
    api_key = os.getenv("OPENAI_API_KEY", "").strip()

    if not api_key:
        raise ValueError("OpenAI API key is not configured.")

    video_path = validate_video_filename(filename)

    with tempfile.TemporaryDirectory(prefix="moty_ai_") as temp:
        temp_dir = Path(temp)

        frames, duration = extract_frames(
            video_path,
            temp_dir
        )

        content = [
            {
                "type": "input_text",
                "text": (
                    "Analyze these sampled frames from a creator's "
                    "TikTok video. The frames are in chronological order. "
                    "Describe only what is visually supported. "
                    "Do not guess the person's identity. "
                    "Return a useful production report with these sections: "
                    "1. Video summary. "
                    "2. Visual style and mood. "
                    "3. Clothing, setting and visible actions. "
                    "4. Scene-by-scene observations. "
                    "5. Best moments to keep or emphasize. "
                    "6. Suggested on-screen text. "
                    "7. Editing recommendations for a vertical 9:16 TikTok. "
                    "8. Suggested caption and call to action. "
                    f"Video duration: {duration:.1f} seconds. "
                    f"Number of sampled frames: {len(frames)}."
                ),
            }
        ]

        for frame_path in frames:
            with open(frame_path, "rb") as image_file:
                encoded = base64.b64encode(
                    image_file.read()
                ).decode("utf-8")

            content.append({
                "type": "input_image",
                "image_url": f"data:image/jpeg;base64,{encoded}",
                "detail": "low",
            })

        client = OpenAI(api_key=api_key)

        response = client.responses.create(
            model=MODEL,
            input=[
                {
                    "role": "user",
                    "content": content,
                }
            ],
        )

        report = response.output_text.strip()

        if not report:
            raise ValueError("AI returned an empty analysis.")

        return {
            "filename": filename,
            "duration_seconds": round(duration, 1),
            "frames_analyzed": len(frames),
            "model": MODEL,
            "analysis": report,
        }
