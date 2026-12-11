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
OUTPUT_FPS = 30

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


def create_vertical_video(filename):
    """Create a 1080x1920 video while preserving the complete source frame.

    The source video is fitted inside the portrait canvas. A blurred copy of
    the source fills the background, so the subject is not cropped to force
    a portrait aspect ratio. Mild image adjustments are applied to the
    foreground only.
    """
    initialize_editor()
    input_path = validate_video(filename)

    output_filename = f"{uuid.uuid4().hex}.mp4"
    output_path = EDITED_DIR / output_filename
    temporary_path = EDITED_DIR / f"{uuid.uuid4().hex}.tmp.mp4"

    filter_complex = (
        "[0:v]split=2[background][foreground];"
        "[background]"
        "scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,"
        "boxblur=20:10,"
        "eq=brightness=-0.035:contrast=1.02:saturation=0.90"
        "[bg];"
        "[foreground]"
        "scale=1080:1920:force_original_aspect_ratio=decrease,"
        "eq=brightness=0.015:contrast=1.04:saturation=1.06,"
        "unsharp=5:5:0.30:5:5:0.0,"
        "setsar=1"
        "[fg];"
        "[bg][fg]"
        "overlay=(W-w)/2:(H-h)/2,"
        "setsar=1,"
        "fps=30,"
        "format=yuv420p"
        "[v]"
    )

    command = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel", "error",
        "-y",
        "-i", str(input_path),
        "-filter_complex", filter_complex,
        "-map", "[v]",
        "-map", "0:a?",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", "23",
        "-c:a", "aac",
        "-b:a", "192k",
        "-movflags", "+faststart",
        str(temporary_path),
    ]

    try:
        subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=PROCESS_TIMEOUT,
            check=True,
        )

        if not temporary_path.is_file() or temporary_path.stat().st_size <= 0:
            raise ValueError("Video export produced an empty file.")

        temporary_path.replace(output_path)

        return {
            "original_filename": filename,
            "edited_filename": output_filename,
            "output_path": str(output_path),
            "width": OUTPUT_WIDTH,
            "height": OUTPUT_HEIGHT,
            "fps": OUTPUT_FPS,
            "format": "MP4",
            "size_bytes": output_path.stat().st_size,
        }

    except subprocess.TimeoutExpired as exc:
        raise ValueError(
            "Video processing timed out. Try a shorter video."
        ) from exc
    except subprocess.CalledProcessError as exc:
        logger.error("FFmpeg failed: %s", (exc.stderr or "")[-4000:])
        raise ValueError(
            "FFmpeg could not process this video. "
            "Check that the video file is valid."
        ) from exc
    finally:
        if temporary_path.exists():
            try:
                temporary_path.unlink()
            except OSError:
                logger.exception("Could not remove temporary video file.")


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


def delete_all_edited_videos():
    """Delete generated UUID-named MP4 files only from EDITED_DIR."""
    initialize_editor()

    deleted_count = 0
    errors = []

    for path in EDITED_DIR.iterdir():
        if path.is_file() and re.fullmatch(r"[0-9a-f]{32}\.mp4", path.name):
            try:
                path.unlink()
                deleted_count += 1
            except OSError:
                logger.exception("Could not delete edited video: %s", path.name)
                errors.append(path.name)

    return {
        "deleted_count": deleted_count,
        "errors": errors,
    }
