import logging
import subprocess
import tempfile
import uuid
from pathlib import Path

import runway_video

SCENE_DIR = Path("/data/ai_scenes")
FFMPEG_TIMEOUT = 240


def generate_vertical_scene(prompt, duration=5):
    """Generate one paid AI scene, then normalize it to a TikTok-ready MP4."""
    SCENE_DIR.mkdir(parents=True, exist_ok=True)
    estimated_cost = runway_video.estimate_job_cost([{"duration_seconds": duration}])
    task_id = runway_video.start_text_to_video(prompt, duration=duration)
    output_url = runway_video.wait_for_task(task_id)

    final_name = f"{uuid.uuid4().hex}.mp4"
    final_path = SCENE_DIR / final_name
    with tempfile.TemporaryDirectory(prefix="moty-ai-scene-") as temp_dir:
        source_path = Path(temp_dir) / "runway-output.mp4"
        runway_video.download_output(output_url, source_path)
        command = [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-threads", "1", "-i", str(source_path),
            "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
            "-filter_complex",
            "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,"
            "crop=1080:1920,fps=30,setsar=1,format=yuv420p[v];"
            "[1:a]atrim=duration=" + str(duration) + ",asetpts=PTS-STARTPTS,"
            "aformat=channel_layouts=stereo[a]",
            "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
            "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
            str(final_path),
        ]
        try:
            subprocess.run(
                command, capture_output=True, text=True,
                timeout=FFMPEG_TIMEOUT, check=True,
            )
        except FileNotFoundError as exc:
            raise ValueError("FFmpeg is not installed on the server.") from exc
        except subprocess.TimeoutExpired as exc:
            raise ValueError("Vertical scene conversion timed out.") from exc
        except subprocess.CalledProcessError as exc:
            diagnostic = (exc.stderr or "")[-1200:]
            logging.error("AI scene FFmpeg conversion failed: %s", diagnostic)
            raise ValueError("Could not convert generated scene to TikTok MP4.") from exc
    if not final_path.is_file() or final_path.stat().st_size <= 0:
        raise ValueError("Video conversion completed without a valid MP4.")
    return {"filename": final_name, "path": final_path, "estimated_cost_usd": estimated_cost}


def list_ai_scenes():
    """Return generated AI scene clips from their dedicated persistent directory."""
    SCENE_DIR.mkdir(parents=True, exist_ok=True)
    files = []
    for path in sorted(SCENE_DIR.glob("*.mp4"), key=lambda item: item.stat().st_mtime, reverse=True):
        if path.is_file() and path.stat().st_size > 0:
            files.append({"filename": path.name, "size": path.stat().st_size})
    return files
