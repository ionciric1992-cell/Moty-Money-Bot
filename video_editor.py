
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


def initialize_editor():
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    EDITED_DIR.mkdir(parents=True, exist_ok=True)


def validate_video(filename):
    if not isinstance(filename, str):
        raise ValueError("Invalid video filename.")

    if not re.fullmatch(
        r"[0-9a-f]{32}\.(mp4|mov|webm)",
        filename
    ):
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
    initialize_editor()

    input_path = validate_video(filename)

    output_filename = f"{uuid.uuid4().hex}.mp4"
    output_path = EDITED_DIR / output_filename

    temporary_path = EDITED_DIR / (
        f"{uuid.uuid4().hex}.tmp.mp4"
    )

    filter_complex = (
        "[0:v]split=2[background][foreground];"
        "[background]"
        "scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,"
        "boxblur=20:10[bg];"
        "[foreground]"
        "scale=1080:1920:force_original_aspect_ratio=decrease"
        "[fg];"
        "[bg][fg]"
        "overlay=(W-w)/2:(H-h)/2,"
        "setsar=1,"
        "fps=30,"
        "format=yuv420p[v]"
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

        if (
            not temporary_path.is_file()
            or temporary_path.stat().st_size <= 0
        ):
            raise ValueError("Video export produced an empty file.")

        temporary_path.replace(output_path)

        return {
            "original_filename": filename,
            "edited_filename": output_filename,
            "output_path": str(output_path),
            "width": OUTPUT_WIDTH,
            "height": OUTPUT_HEIGHT,
            "format": "MP4",
            "size_bytes": output_path.stat().st_size,
        }

    except subprocess.TimeoutExpired:
        raise ValueError(
            "Video processing timed out. Try a shorter video."
        )

    except subprocess.CalledProcessError:
        raise ValueError(
            "FFmpeg could not process this video. "
            "Check that the video file is valid."
        )

    finally:
        if temporary_path.exists():
            temporary_path.unlink()


def list_edited_videos():
    initialize_editor()

    results = []

    for path in EDITED_DIR.iterdir():
        if (
            path.is_file()
            and re.fullmatch(
                r"[0-9a-f]{32}\.mp4",
                path.name
            )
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
