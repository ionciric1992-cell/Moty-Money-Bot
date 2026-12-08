import json
import logging
import re
import subprocess
import uuid

from pathlib import Path


UPLOAD_DIR = Path("/data/uploads")
EDITED_DIR = Path("/data/edited")

ALLOWED_EXTENSIONS = {".mp4", ".mov", ".webm"}

OUTPUT_WIDTH = 1080
OUTPUT_HEIGHT = 1920

MAX_VIDEO_SIZE = 200 * 1024 * 1024
PROCESS_TIMEOUT = 600

logger = logging.getLogger(__name__)


def initialize_editor():
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    EDITED_DIR.mkdir(parents=True, exist_ok=True)


def validate_video(filename):
    if not isinstance(filename, str):
        raise ValueError("Invalid video filename.")

    if not re.fullmatch(r"[0-9a-f]{32}\.(mp4|mov|webm)", filename):
        raise ValueError("Invalid video filename.")

    video_path = UPLOAD_DIR / filename

    if not video_path.is_file():
        raise ValueError("Video file was not found.")

    size = video_path.stat().st_size

    if size <= 0:
        raise ValueError("Video file is empty.")

    if size > MAX_VIDEO_SIZE:
        raise ValueError("Video exceeds the 200 MB limit.")

    return video_path


def inspect_video(input_path):
    """Confirm that ffprobe can read the file and that it has a video stream."""
    command = [
        "ffprobe",
        "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=codec_name,width,height",
        "-of", "json",
        str(input_path),
    ]

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=30,
            check=True,
        )
    except subprocess.TimeoutExpired as error:
        raise ValueError("Video inspection timed out.") from error
    except subprocess.CalledProcessError as error:
        details = (error.stderr or "").strip()
        logger.error("ffprobe failed for %s: %s", input_path.name, details[-2000:])
        raise ValueError(
            "FFprobe could not read this video. "
            "Check the video file and its encoding."
        ) from error
    except FileNotFoundError as error:
        logger.exception("ffprobe executable is missing")
        raise ValueError("FFprobe is not installed in the Railway service.") from error

    try:
        data = json.loads(result.stdout or "{}")
    except json.JSONDecodeError as error:
        raise ValueError("FFprobe returned invalid video information.") from error

    streams = data.get("streams", [])
    if not streams:
        raise ValueError("The selected file does not contain a readable video stream.")

    stream = streams[0]
    if not stream.get("width") or not stream.get("height"):
        raise ValueError("The video stream has invalid dimensions.")

    return stream


def create_vertical_video(filename):
    initialize_editor()

    input_path = validate_video(filename)
    stream_info = inspect_video(input_path)

    output_filename = f"{uuid.uuid4().hex}.mp4"
    output_path = EDITED_DIR / output_filename
    temporary_path = EDITED_DIR / f"{uuid.uuid4().hex}.tmp.mp4"

    # Lightweight vertical conversion: one video stream, no blur.
    video_filter = (
        "scale=1080:1920:"
        "force_original_aspect_ratio=decrease,"
        "pad=1080:1920:(ow-iw)/2:(oh-ih)/2,"
        "setsar=1,"
        "fps=30,"
        "format=yuv420p"
    )

    command = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel", "error",
        "-y",
        "-filter_threads", "1",
        "-i", str(input_path),
        "-map", "0:v:0",
        "-map", "0:a:0?",
        "-vf", video_filter,
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-crf", "26",
        "-threads", "1",
        "-c:a", "aac",
        "-b:a", "128k",
        "-movflags", "+faststart",
        "-f", "mp4",
        str(temporary_path),
    ]

    try:
        logger.info(
            "Starting lightweight conversion: %s (%sx%s)",
            input_path.name,
            stream_info.get("width"),
            stream_info.get("height"),
        )

        subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=PROCESS_TIMEOUT,
            check=True,
        )

        if not temporary_path.is_file():
            raise ValueError("Video export failed: output file is missing.")

        if temporary_path.stat().st_size <= 0:
            raise ValueError("Video export produced an empty file.")

        temporary_path.replace(output_path)

        logger.info(
            "Video conversion completed: %s (%s bytes)",
            output_filename,
            output_path.stat().st_size,
        )

        return {
            "original_filename": filename,
            "edited_filename": output_filename,
            "output_path": str(output_path),
            "width": OUTPUT_WIDTH,
            "height": OUTPUT_HEIGHT,
            "format": "MP4",
            "size_bytes": output_path.stat().st_size,
        }

    except subprocess.TimeoutExpired as error:
        logger.error("FFmpeg timed out: %s", input_path.name)
        raise ValueError(
            "Video processing timed out. Try a shorter video."
        ) from error

    except subprocess.CalledProcessError as error:
        stderr = (error.stderr or "").strip()

        logger.error(
            "FFmpeg failed: exit=%s, diagnostic=%s",
            error.returncode,
            stderr[-2000:] or "No error message returned.",
        )

        raise ValueError(
            "FFmpeg could not process this video. "
            f"Exit code: {error.returncode}. "
            f"Diagnostic: {stderr[-1000:] or 'No error message.'}"
        ) from error

    except FileNotFoundError as error:
        logger.exception("FFmpeg executable is missing")
        raise ValueError(
            "FFmpeg is not installed in the Railway service."
        ) from error

    finally:
        if temporary_path.exists():
         temporary_path.unlink()

def list_edited_videos():
    initialize_editor()
    results = []

    for path in EDITED_DIR.iterdir():
        if path.is_file() and re.fullmatch(r"[0-9a-f]{32}\.mp4", path.name):
            results.append({
                "filename": path.name,
                "size": path.stat().st_size,
            })

    return sorted(
        results,
        key=lambda item: item["filename"],
        reverse=True,
    )


def get_edited_video(filename):
    if not isinstance(filename, str):
        raise ValueError("Invalid edited filename.")

    if not re.fullmatch(r"[0-9a-f]{32}\.mp4", filename):
        raise ValueError("Invalid edited filename.")

    path = EDITED_DIR / filename

    if not path.is_file():
        raise ValueError("Edited video was not found.")

    return path

