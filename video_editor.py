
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
OUTPUT_FPS = 30

MAX_VIDEO_SIZE = 200 * 1024 * 1024
PROCESS_TIMEOUT = 600
PROBE_TIMEOUT = 30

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
    """Inspect video dimensions, codec and rotation metadata."""

    command = [
        "ffprobe",
        "-v", "error",
        "-select_streams", "v:0",
        "-show_entries",
        "stream=codec_name,width,height:stream_tags=rotate:stream_side_data=rotation",
        "-of", "json",
        str(input_path),
    ]

    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=PROBE_TIMEOUT,
            check=True,
        )

    except subprocess.TimeoutExpired as error:
        raise ValueError("Video inspection timed out.") from error

    except subprocess.CalledProcessError as error:
        details = (error.stderr or "").strip()
        logger.error(
            "FFprobe failed for %s: %s",
            input_path.name,
            details[-2000:],
        )
        raise ValueError(
            "FFprobe could not read this video. "
            "Check the video file and its encoding."
        ) from error

    except FileNotFoundError as error:
        logger.exception("FFprobe executable is missing")
        raise ValueError(
            "FFprobe is not installed in the Railway service."
        ) from error

    try:
        data = json.loads(result.stdout or "{}")
    except json.JSONDecodeError as error:
        raise ValueError(
            "FFprobe returned invalid video information."
        ) from error

    streams = data.get("streams", [])

    if not streams:
        raise ValueError(
            "The selected file does not contain a readable video stream."
        )

    stream = streams[0]

    width = stream.get("width")
    height = stream.get("height")

    if not width or not height:
        raise ValueError("The video stream has invalid dimensions.")

    width = int(width)
    height = int(height)

    if width <= 0 or height <= 0:
        raise ValueError("The video dimensions are invalid.")

    rotation = 0
    tags = stream.get("tags", {})

    if "rotate" in tags:
        try:
            rotation = float(tags["rotate"])
        except (TypeError, ValueError):
            rotation = 0

    for side_data in stream.get("side_data_list", []):
        if "rotation" in side_data:
            try:
                rotation = float(side_data["rotation"])
                break
            except (TypeError, ValueError):
                pass

    rotation = int(round(rotation)) % 360

    if rotation in (90, 270):
        display_width = height
        display_height = width
    else:
        display_width = width
        display_height = height

    stream["display_width"] = display_width
    stream["display_height"] = display_height
    stream["rotation"] = rotation

    return stream


def create_vertical_video(filename):
    initialize_editor()

    input_path = validate_video(filename)
    stream_info = inspect_video(input_path)

    width = stream_info["display_width"]
    height = stream_info["display_height"]

    is_landscape = width > height

    output_filename = f"{uuid.uuid4().hex}.mp4"
    output_path = EDITED_DIR / output_filename
    temporary_path = EDITED_DIR / f"{uuid.uuid4().hex}.tmp.mp4"

    color_filter = (
        "eq=brightness=0.02:contrast=1.06:saturation=1.08"
    )

    if is_landscape:
        filter_complex = (
            "[0:v:0]split=2[bgsrc][fgsrc];"
            "[bgsrc]"
            "scale=270:480:"
            "force_original_aspect_ratio=increase,"
            "crop=270:480,"
            "boxblur=8:1,"
            "scale=1080:1920[bg];"
            "[fgsrc]"
            "scale=1080:1920:"
            "force_original_aspect_ratio=decrease,"
            f"{color_filter}[fg];"
            "[bg][fg]"
            "overlay=(W-w)/2:(H-h)/2,"
            "setsar=1,"
            "fps=30,"
            "format=yuv420p[v]"
        )
    else:
        video_filter = (
            "scale=1080:1920:"
            "force_original_aspect_ratio=decrease,"
            "pad=1080:1920:(ow-iw)/2:(oh-ih)/2,"
            f"{color_filter},"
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
        "-filter_complex_threads", "1",
        "-i", str(input_path),
    ]

    if is_landscape:
        command.extend([
            "-filter_complex", filter_complex,
            "-map", "[v]",
        ])
    else:
        command.extend([
            "-vf", video_filter,
            "-map", "0:v:0",
        ])

    command.extend([
        "-map", "0:a:0?",
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-crf", "26",
        "-pix_fmt", "yuv420p",
        "-threads", "1",
        "-c:a", "aac",
        "-b:a", "128k",
        "-movflags", "+faststart",
        "-f", "mp4",
        str(temporary_path),
    ])

    try:
        logger.info(
            "Starting video conversion: %s, %sx%s, "
            "landscape=%s, rotation=%s",
            input_path.name,
            width,
            height,
            is_landscape,
            stream_info["rotation"],
        )

        subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=PROCESS_TIMEOUT,
            check=True,
        )

        if not temporary_path.is_file():
            raise ValueError(
                "Video export failed: output file is missing."
            )

        output_size = temporary_path.stat().st_size

        if output_size <= 0:
            raise ValueError(
                "Video export produced an empty file."
            )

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
        logger.error(
            "FFmpeg timed out while processing %s",
            input_path.name,
        )
        raise ValueError(
            "Video processing timed out. "
            "Try a shorter or smaller video."
        ) from error

    except subprocess.CalledProcessError as error:
        stderr = (error.stderr or "").strip()
        diagnostic = (
            stderr[-2000:]
            if stderr
            else "No error message returned."
        )

        logger.error(
            "FFmpeg failed: exit=%s, diagnostic=%s",
            error.returncode,
            diagnostic,
        )

        raise ValueError(
            "FFmpeg could not process this video. "
            f"Exit code: {error.returncode}. "
            f"Diagnostic: {diagnostic[-1000:]}"
        ) from error

    except FileNotFoundError as error:
        logger.exception("FFmpeg executable is missing")
        raise ValueError(
            "FFmpeg is not installed in the Railway service."
        ) from error

    finally:
        if temporary_path.exists():
            try:
                temporary_path.unlink()
            except OSError:
                logger.warning(
                    "Could not remove temporary file: %s",
                    temporary_path,
                )


def list_edited_videos():
    initialize_editor()

    results = []

    for path in EDITED_DIR.iterdir():
        if (
            path.is_file()
            and re.fullmatch(r"[0-9a-f]{32}\.mp4", path.name)
        ):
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
    """Delete all generated MP4 videos from the edited directory."""
    initialize_editor()

    deleted_count = 0
    errors = []

    for path in EDITED_DIR.iterdir():
        if (
            path.is_file()
            and re.fullmatch(r"[0-9a-f]{32}\.mp4", path.name)
        ):
            try:
                path.unlink()
                deleted_count += 1
            except OSError:
                logger.exception(
                    "Could not delete edited video: %s",
                    path.name,
                )
                errors.append(path.name)

    return {
        "deleted_count": deleted_count,
        "errors": errors,
    }
