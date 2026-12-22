
import os
import re
import json
import base64
import logging
import subprocess
import tempfile

from pathlib import Path

from openai import OpenAI
from openai import APIError, APIConnectionError, RateLimitError


UPLOAD_DIR = Path("/data/uploads")

MODEL = os.getenv(
    "OPENAI_VISION_MODEL",
    "gpt-4.1-mini"
)

MAX_VIDEO_SIZE = 200 * 1024 * 1024
MAX_VIDEO_DURATION = 600

MAX_FRAMES = 5
PROBE_TIMEOUT = 30
FRAME_TIMEOUT = 45

logger = logging.getLogger(__name__)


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

    size = path.stat().st_size

    if size <= 0:
        raise ValueError("Video file is empty.")

    if size > MAX_VIDEO_SIZE:
        raise ValueError("Video exceeds the 200 MB limit.")

    return path


def get_video_duration(path):
    command = [
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(path),
    ]

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=PROBE_TIMEOUT,
            check=True,
        )

        duration = float(result.stdout.strip())

    except FileNotFoundError as error:
        logger.exception("FFprobe executable is missing while probing %s", path.name)
        raise ValueError("FFprobe is not installed or is not available on PATH.") from error

    except subprocess.TimeoutExpired as error:
        logger.exception("FFprobe timed out while probing %s", path.name)
        raise ValueError("FFprobe timed out while inspecting video metadata.") from error

    except subprocess.CalledProcessError as error:
        stderr = (error.stderr or "").decode("utf-8", errors="replace")[-1500:]
        logger.error("FFprobe failed for %s (exit %s): %s", path.name, error.returncode, stderr)
        raise ValueError(
            "FFprobe could not read this video. Check the file and its container codecs."
        ) from error

    except ValueError as error:
        logger.exception("FFprobe returned an invalid duration for %s", path.name)
        raise ValueError("FFprobe returned an invalid video duration.") from error

    if not 0 < duration <= MAX_VIDEO_DURATION:
        raise ValueError(
            "Video duration must be between 0 and 600 seconds."
        )

    return duration


def extract_frames(video_path, output_dir):
    duration = get_video_duration(video_path)

    # Sample five positions throughout the video.
    timestamps = [
        duration * 0.05,
        duration * 0.25,
        duration * 0.50,
        duration * 0.75,
        duration * 0.95,
    ]

    # Decode once at a low sampling rate rather than spawning five FFmpeg
    # decoders with separate seeks, which can trigger Railway OOM kills.
    sample_count = min(MAX_FRAMES, len(timestamps))
    output_pattern = output_dir / "frame_%03d.jpg"
    sample_rate = max(1, sample_count) / max(duration, 0.1)
    command = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-threads", "1", "-filter_threads", "1",
        "-i", str(video_path),
        "-vf", f"fps={sample_rate:.8f},scale=768:768:force_original_aspect_ratio=decrease",
        "-frames:v", str(sample_count),
        "-q:v", "4", str(output_pattern),
    ]

    try:
        subprocess.run(command, capture_output=True, timeout=max(FRAME_TIMEOUT, 60), check=True)
    except FileNotFoundError as error:
        logger.exception("FFmpeg executable is missing during frame extraction")
        raise ValueError("FFmpeg is not installed or is not available on PATH.") from error
    except subprocess.TimeoutExpired as error:
        logger.error("FFmpeg timed out extracting frames from %s", video_path.name)
        raise ValueError("FFmpeg timed out while extracting video frames.") from error
    except subprocess.CalledProcessError as error:
        stderr = (error.stderr or b"").decode("utf-8", errors="replace")[-1500:]
        logger.error("Single-pass FFmpeg extraction failed for %s (exit %s): %s",
                     video_path.name, error.returncode, stderr)
        raise ValueError(
            "FFmpeg could not decode this video in a single pass. Check its codec, "
            "resolution, and Railway memory limits. "
            f"FFmpeg diagnostic: {stderr or f'exit code {error.returncode}'}"
        ) from error

    frames = [
        output_dir / f"frame_{index:03d}.jpg"
        for index in range(sample_count)
        if (output_dir / f"frame_{index:03d}.jpg").is_file()
        and (output_dir / f"frame_{index:03d}.jpg").stat().st_size > 0
    ]
    if not frames:
        raise ValueError("FFmpeg completed but produced no sampled video frames.")

    return frames, duration


def analyze_video(filename):
    api_key = os.getenv("OPENAI_API_KEY", "").strip()

    if not api_key:
        raise ValueError(
            "OPENAI_API_KEY is not configured."
        )

    video_path = validate_video_filename(filename)

    with tempfile.TemporaryDirectory(
        prefix="moty_ai_"
    ) as temp:

        temp_dir = Path(temp)

        frames, duration = extract_frames(
            video_path,
            temp_dir
        )

        content = [
            {
                "type": "input_text",
                "text": (
                    "You are an expert TikTok video editor "
                    "and fashion/lifestyle content strategist.\n\n"

                    "Analyze the supplied video frames in chronological order.\n"
                    "Describe only visually supported information.\n"
                    "Never guess the person's identity.\n\n"

                    "Prepare a detailed production report:\n\n"

                    "1. Video summary.\n"
                    "2. Visual style and mood.\n"
                    "3. Clothing and styling.\n"
                    "4. Background and environment.\n"
                    "5. Visible actions and scene changes.\n"
                    "6. Most interesting moments.\n"
                    "7. Recommended editing improvements.\n"
                    "8. Suggested on-screen text.\n"
                    "9. TikTok caption.\n"
                    "10. Catchy video title.\n"
                    "11. Relevant hashtags.\n"
                    "12. Call to action.\n\n"

                    "Optimize recommendations for vertical "
                    "TikTok videos in 9:16 format.\n\n"

                    f"Duration: {duration:.1f} seconds.\n"
                    f"Analyzed frames: {len(frames)}."
                ),
            }
        ]

        for frame_path in frames:

            with open(frame_path, "rb") as image_file:

                encoded = base64.b64encode(
                    image_file.read()
                ).decode("ascii")

            content.append({
                "type": "input_image",
                "image_url": (
                    f"data:image/jpeg;base64,{encoded}"
                ),
                "detail": "low",
            })

        client = OpenAI(
            api_key=api_key,
            timeout=90.0,
            max_retries=2,
        )

        try:
            response = client.responses.create(
                model=MODEL,
                input=[
                    {
                        "role": "user",
                        "content": content,
                    }
                ],
            )

        except RateLimitError as error:
            logger.warning("OpenAI rate limit reached.")
            raise ValueError(
                "AI service rate limit reached. Try again later."
            ) from error

        except APIConnectionError as error:
            logger.exception("OpenAI connection failed.")
            raise ValueError(
                "Could not connect to the AI service."
            ) from error

        except APIError as error:
            logger.exception("OpenAI API request failed.")
            raise ValueError(
                "AI video analysis failed. Try again later."
            ) from error

        report = (response.output_text or "").strip()

        if not report:
            raise ValueError(
                "AI returned an empty analysis."
            )

        return {
            "filename": filename,
            "duration_seconds": round(duration, 1),
            "frames_analyzed": len(frames),
            "model": MODEL,
            "analysis": report,
        }
