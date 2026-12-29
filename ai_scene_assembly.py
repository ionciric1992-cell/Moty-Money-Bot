"""Assemble normalized AI scene MP4s into one TikTok-ready video."""
import json
import math
import re
import subprocess
import tempfile
import uuid
from pathlib import Path

SCENE_DIR = Path("/data/ai_scenes")
OUTPUT_DIR = Path("/data/edited")
MAX_SCENES = 3
MAX_INPUT_BYTES = 150 * 1024 * 1024
FFMPEG_TIMEOUT = 300
FFPROBE_TIMEOUT = 30


def _scene_path(filename):
    if not isinstance(filename, str) or not re.fullmatch(r"[0-9a-f]{32}\.mp4", filename):
        raise ValueError("Invalid AI scene filename.")
    path = SCENE_DIR / filename
    # Reject symlinks before is_file()/stat() follows them to the target.
    if path.is_symlink():
        raise ValueError("AI scene input must not be a symlink.")
    if not path.is_file() or path.stat().st_size <= 0:
        raise ValueError(f"AI scene file is missing or empty: {filename}")
    if path.stat().st_size > MAX_INPUT_BYTES:
        raise ValueError("AI scene exceeds the 150 MB assembly input limit.")
    return path


def _probe(path):
    try:
        result = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries",
             "format=duration:stream=width,height,codec_type",
             "-of", "json", str(path)],
            capture_output=True, text=True, timeout=FFPROBE_TIMEOUT, check=True,
        )
        data = json.loads(result.stdout)
        duration = float(data["format"]["duration"])
        video = next((s for s in data.get("streams", [])
                      if s.get("codec_type") == "video"), None)
        if not video:
            raise ValueError("Video file has no video stream.")
        width, height = int(video.get("width", 0)), int(video.get("height", 0))
        if width <= 0 or height <= 0 or not math.isfinite(duration) or duration <= 0:
            raise ValueError("Video metadata has invalid dimensions or duration.")
        return duration, width, height
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired,
            FileNotFoundError, json.JSONDecodeError, KeyError, StopIteration,
            TypeError, ValueError, AttributeError, OverflowError) as exc:
        if isinstance(exc, ValueError) and not isinstance(exc, json.JSONDecodeError):
            raise
        raise ValueError("ffprobe metadata validation failed.") from exc


def _validate_scene_inputs(paths):
    """Reject corrupt, non-video, or unexpected-duration clips before FFmpeg."""
    for path in paths:
        duration, _width, _height = _probe(path)
        if not 4.0 <= duration <= 5.0:
            raise ValueError("AI scene input duration must be between 4 and 5 seconds.")


def assemble_ai_scenes(filenames):
    if not isinstance(filenames, (list, tuple)) or not 2 <= len(filenames) <= MAX_SCENES:
        raise ValueError(f"Assembly requires 2–{MAX_SCENES} scenes.")
    paths = [_scene_path(name) for name in filenames]
    if len(set(paths)) != len(paths):
        raise ValueError("The same scene cannot be included twice.")
    # ffprobe every input before creating temp files or invoking FFmpeg.
    _validate_scene_inputs(paths)
    SCENE_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output = OUTPUT_DIR / f"{uuid.uuid4().hex}.mp4"
    temporary_output = OUTPUT_DIR / f".{uuid.uuid4().hex}.tmp.mp4"
    with tempfile.TemporaryDirectory(prefix="moty-ai-assembly-") as tmp:
        concat_file = Path(tmp) / "scenes.txt"
        concat_file.write_text(
            "".join("file '" + str(p).replace("'", "'\\''") + "'\n" for p in paths),
            encoding="utf-8",
        )
        command = [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-threads", "1", "-f", "concat", "-safe", "0",
            "-i", str(concat_file), "-vf",
            "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
            "fps=30,setsar=1,format=yuv420p",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart", str(temporary_output),
        ]
        try:
            subprocess.run(command, capture_output=True, text=True,
                           timeout=FFMPEG_TIMEOUT, check=True)
            duration, width, height = _probe(temporary_output)
            expected_min = 4.0 * len(paths) - 0.35
            expected_max = 5.0 * len(paths) + 0.35
            if not expected_min <= duration <= expected_max:
                raise ValueError("Final video duration is outside expected scene limits.")
            if (width, height) != (1080, 1920):
                raise ValueError("Final video is not 1080x1920 vertical.")
            if temporary_output.stat().st_size <= 0:
                raise ValueError("Final MP4 is empty.")
            # Publish only after FFmpeg and metadata checks succeed. Same-directory
            # replace is atomic, so listing/download routes never see a partial MP4.
            temporary_output.replace(output)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired,
                FileNotFoundError, json.JSONDecodeError, KeyError, StopIteration,
                TypeError, ValueError) as exc:
            if temporary_output.exists():
                temporary_output.unlink()
            if isinstance(exc, ValueError) and not isinstance(exc, json.JSONDecodeError):
                raise
            raise ValueError("FFmpeg assembly or final video validation failed.") from exc
    return {"filename": output.name, "path": output,
            "duration_seconds": round(duration, 2),
            "width": width, "height": height, "scenes_used": len(paths)}
