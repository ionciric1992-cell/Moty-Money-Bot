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
MAX_AI_SEGMENTS = 8
MAX_AI_EDIT_DURATION = 90.0
MIN_SEGMENT_DURATION = 0.5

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


def _run_ffmpeg(command, temporary_path):
    """Run FFmpeg and preserve enough diagnostic output to identify failures."""
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=PROCESS_TIMEOUT,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        stderr = exc.stderr or ""
        if isinstance(stderr, bytes):
            stderr = stderr.decode("utf-8", errors="replace")
        logger.error(
            "FFmpeg timed out after %s seconds. stderr: %s",
            PROCESS_TIMEOUT,
            stderr[-6000:],
        )
        raise ValueError(
            "Video processing timed out. Try a shorter video."
        ) from exc

    if result.returncode != 0:
        stderr = (result.stderr or "").strip()
        stdout = (result.stdout or "").strip()
        logger.error(
            "FFmpeg failed with exit code %s. Command: %r. stderr: %s. stdout: %s",
            result.returncode,
            command,
            stderr[-6000:] or "<empty>",
            stdout[-2000:] or "<empty>",
        )
        diagnostic = stderr[-1800:] or stdout[-1800:] or "FFmpeg returned no diagnostic output."
        raise ValueError(
            "FFmpeg could not create the video (exit code "
            f"{result.returncode}). Details: {diagnostic}"
        )

    if not temporary_path.is_file() or temporary_path.stat().st_size <= 0:
        logger.error(
            "FFmpeg returned success but output is missing or empty: %s",
            temporary_path,
        )
        raise ValueError("FFmpeg finished without producing a valid output file.")


def _probe_video(path):
    command = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration:stream=codec_type",
        "-of", "default=noprint_wrappers=1", str(path),
    ]
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, timeout=30, check=True,
        )
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as exc:
        logger.error("ffprobe failed: %s", getattr(exc, "stderr", ""))
        raise ValueError("Could not read the source video's information.") from exc

    duration = None
    has_audio = False
    for line in result.stdout.splitlines():
        if line.startswith("duration="):
            try:
                duration = float(line.split("=", 1)[1])
            except ValueError:
                duration = None
        elif line.strip() == "codec_type=audio":
            has_audio = True

    if duration is None or duration <= 0:
        raise ValueError("The source video has an invalid duration.")
    return duration, has_audio


def _make_vertical_filter(input_label, output_label):
    return (
        f"{input_label}split=2[bgsrc{output_label}][fgsrc{output_label}];"
        f"[bgsrc{output_label}]"
        "scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,boxblur=20:10,"
        "eq=brightness=-0.035:contrast=1.02:saturation=0.90"
        f"[bg{output_label}];"
        f"[fgsrc{output_label}]"
        "scale=1080:1920:force_original_aspect_ratio=decrease,"
        "eq=brightness=0.015:contrast=1.04:saturation=1.06,"
        "unsharp=5:5:0.30:5:5:0.0,setsar=1"
        f"[fg{output_label}];"
        f"[bg{output_label}][fg{output_label}]"
        "overlay=(W-w)/2:(H-h)/2,setsar=1,fps=30,format=yuv420p"
        f"[{output_label}]"
    )


def create_vertical_video(filename):
    """Convert the entire source to portrait format without cropping the subject."""
    initialize_editor()
    input_path = validate_video(filename)
    output_filename = f"{uuid.uuid4().hex}.mp4"
    output_path = EDITED_DIR / output_filename
    temporary_path = EDITED_DIR / f"{uuid.uuid4().hex}.tmp.mp4"

    filter_complex = (
        "[0:v]split=2[background][foreground];"
        "[background]scale=1080:1920:force_original_aspect_ratio=increase,"
        "crop=1080:1920,boxblur=20:10,"
        "eq=brightness=-0.035:contrast=1.02:saturation=0.90[bg];"
        "[foreground]scale=1080:1920:force_original_aspect_ratio=decrease,"
        "eq=brightness=0.015:contrast=1.04:saturation=1.06,"
        "unsharp=5:5:0.30:5:5:0.0,setsar=1[fg];"
        "[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1,fps=30,"
        "format=yuv420p[v]"
    )
    command = [
        "ffmpeg", "-hide_banner", "-loglevel", "warning", "-nostdin", "-y",
        "-i", str(input_path), "-filter_complex", filter_complex,
        "-map", "[v]", "-map", "0:a?", "-c:v", "libx264",
        "-preset", "veryfast", "-crf", "23", "-c:a", "aac",
        "-b:a", "192k", "-movflags", "+faststart", str(temporary_path),
    ]
    try:
        _run_ffmpeg(command, temporary_path)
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
            "edit_mode": "full_video_vertical",
        }
    finally:
        if temporary_path.exists():
            try:
                temporary_path.unlink()
            except OSError:
                logger.exception("Could not remove temporary video file.")


def _validate_ai_segments(segments, source_duration):
    """Validate source-video time ranges; no generated footage is accepted."""
    if not isinstance(segments, list) or not segments:
        raise ValueError("AI edit plan must contain at least one video segment.")
    if len(segments) > MAX_AI_SEGMENTS:
        raise ValueError(f"AI edit plan cannot contain more than {MAX_AI_SEGMENTS} segments.")

    validated = []
    total_duration = 0.0
    for index, segment in enumerate(segments, start=1):
        if not isinstance(segment, dict):
            raise ValueError(f"AI segment {index} has an invalid format.")
        try:
            start = float(segment["start"])
            end = float(segment["end"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(
                f"AI segment {index} must include numeric start and end timestamps."
            ) from exc
        if start < 0 or end <= start:
            raise ValueError(f"AI segment {index} has invalid timestamps.")
        if end > source_duration:
            raise ValueError(f"AI segment {index} ends after the source video duration.")
        length = end - start
        if length < MIN_SEGMENT_DURATION:
            raise ValueError(
                f"AI segment {index} is too short. Minimum is {MIN_SEGMENT_DURATION} seconds."
            )
        total_duration += length
        validated.append({"start": start, "end": end})

    if total_duration > MAX_AI_EDIT_DURATION:
        raise ValueError(
            f"AI montage is too long. Maximum combined duration is "
            f"{int(MAX_AI_EDIT_DURATION)} seconds."
        )
    return validated, total_duration


def create_ai_edited_video(filename, segments):
    """Create a low-memory AI montage with short fade transitions between clips.

    Each source interval is rendered separately to keep memory use low. A brief
    fade to/from black is applied at each clip boundary, with matching audio
    fades where the source has an audio track.
    """
    initialize_editor()
    input_path = validate_video(filename)
    source_duration, has_audio = _probe_video(input_path)
    selected, total_duration = _validate_ai_segments(segments, source_duration)

    output_filename = f"{uuid.uuid4().hex}.mp4"
    output_path = EDITED_DIR / output_filename
    work_id = uuid.uuid4().hex
    temporary_output = EDITED_DIR / f"{work_id}.tmp.mp4"
    concat_list = EDITED_DIR / f"{work_id}.concat.txt"
    segment_paths = []
    caption_paths = []

    # A simple fit-and-pad filter avoids the two full-resolution split/blur
    # branches that caused high memory use in the previous montage graph.
    video_filter_template = (
        "trim=start={start:.3f}:end={end:.3f},"
        "setpts=PTS-STARTPTS,"
        "scale=1080:1920:force_original_aspect_ratio=decrease,"
        "pad=1080:1920:(ow-iw)/2:(oh-ih)/2,"
        "setsar=1,fps=30,format=yuv420p"
    )

    try:
        # Render one segment at a time. This keeps only one video filter graph
        # active instead of processing all selected segments in parallel.
        for index, segment in enumerate(selected):
            start_time = segment["start"]
            end_time = segment["end"]
            segment_path = EDITED_DIR / f"{work_id}.segment{index}.mp4"
            segment_paths.append(segment_path)

            command = [
                "ffmpeg", "-hide_banner", "-loglevel", "warning",
                "-nostdin", "-y",
                "-filter_threads", "1",
                "-threads", "1",
                "-i", str(input_path),
                "-map", "0:v:0",
            ]
            if has_audio:
                command.extend(["-map", "0:a:0?"])

            segment_duration = end_time - start_time
            fade_duration = min(0.18, segment_duration / 4.0)
            fade_out_start = max(0.0, segment_duration - fade_duration)

            segment_video_filter = (
                video_filter_template.format(
                    start=start_time, end=end_time
                )
                + f",fade=t=in:st=0:d={fade_duration:.3f},"
                + f"fade=t=out:st={fade_out_start:.3f}:d={fade_duration:.3f}"
            )

            # Add restrained English on-screen text to selected moments.
            # Text is placed near the top safe area and never replaces footage.
            caption_by_index = {}
            if len(selected) == 1:
                caption_by_index[0] = "STRENGTH & GRACE"
            elif len(selected) == 2:
                caption_by_index[0] = "STRENGTH & GRACE"
                caption_by_index[1] = "FOLLOW FOR MORE"
            else:
                caption_by_index[0] = "STRENGTH & GRACE"
                caption_by_index[len(selected) // 2] = "FIND YOUR FLOW"
                caption_by_index[len(selected) - 1] = "FOLLOW FOR MORE"

            caption = caption_by_index.get(index)
            if caption:
                caption_path = EDITED_DIR / f"{work_id}.caption{index}.txt"
                caption_path.write_text(caption, encoding="utf-8")
                caption_paths.append(caption_path)
                textfile = caption_path.as_posix().replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
                font_candidates = [
                    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
                    Path("/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf"),
                ]
                fontfile = next((font for font in font_candidates if font.is_file()), None)
                drawtext_options = [f"textfile='{textfile}'", "fontcolor=white", "fontsize=48", "borderw=3", "bordercolor=black@0.75", "x=(w-text_w)/2", "y=h*0.80", "enable='between(t,0,1.8)'" ]
                if fontfile:
                    font_path = fontfile.as_posix().replace(":", "\\:").replace("'", "\\'")
                    drawtext_options.insert(0, f"fontfile='{font_path}'")
                segment_video_filter += ",drawtext=" + ":".join(drawtext_options)

            command.extend([
                "-vf", segment_video_filter,
            ])
            if has_audio:
                command.extend([
                    "-af",
                    f"atrim=start={start_time:.3f}:end={end_time:.3f},"
                    "asetpts=PTS-STARTPTS,"
                    f"afade=t=in:st=0:d={fade_duration:.3f},"
                    f"afade=t=out:st={fade_out_start:.3f}:d={fade_duration:.3f}",
                    "-ar", "48000",
                    "-ac", "2",
                    "-c:a", "aac",
                    "-b:a", "128k",
                ])

            command.extend([
                "-c:v", "libx264",
                "-preset", "ultrafast",
                "-crf", "24",
                "-pix_fmt", "yuv420p",
                "-r", "30",
                "-threads", "1",
                "-movflags", "+faststart",
                str(segment_path),
            ])
            _run_ffmpeg(command, segment_path)

        # All segment files have identical video/audio encoding parameters,
        # so the concat demuxer can join them without another expensive encode.
        with concat_list.open("w", encoding="utf-8") as handle:
            for segment_path in segment_paths:
                handle.write(f"file '{segment_path.as_posix()}'\n")

        concat_command = [
            "ffmpeg", "-hide_banner", "-loglevel", "warning",
            "-nostdin", "-y",
            "-threads", "1",
            "-f", "concat",
            "-safe", "0",
            "-i", str(concat_list),
            "-map", "0:v:0",
        ]
        if has_audio:
            concat_command.extend(["-map", "0:a:0?"])
        # Re-encode the joined result instead of stream-copying it. This
        # normalizes timestamps from independently rendered segments and
        # prevents the concat demuxer from shortening the final montage.
        concat_command.extend([
            "-fflags", "+genpts",
            "-avoid_negative_ts", "make_zero",
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-crf", "24",
            "-pix_fmt", "yuv420p",
            "-r", "30",
            "-threads", "1",
        ])
        if has_audio:
            concat_command.extend([
                "-c:a", "aac",
                "-b:a", "128k",
                "-ar", "48000",
                "-ac", "2",
            ])
        concat_command.extend([
            "-movflags", "+faststart",
            str(temporary_output),
        ])
        _run_ffmpeg(concat_command, temporary_output)

        # Confirm the result is readable and its duration matches the sum
        # of the selected intervals. Never publish a silently shortened file.
        actual_duration, output_has_audio = _probe_video(temporary_output)
        if has_audio and not output_has_audio:
            raise ValueError("The montage was created but its audio track is missing.")
        if actual_duration <= 0:
            raise ValueError("The montage was created with an invalid duration.")
        duration_difference = abs(actual_duration - total_duration)
        if duration_difference > 0.40:
            raise ValueError(
                "The montage duration does not match the selected segments "
                f"(expected {total_duration:.2f}s, got {actual_duration:.2f}s). "
                "The file was not saved to the edited videos list."
            )

        temporary_output.replace(output_path)
        return {
            "original_filename": filename,
            "edited_filename": output_filename,
            "output_path": str(output_path),
            "width": OUTPUT_WIDTH,
            "height": OUTPUT_HEIGHT,
            "fps": OUTPUT_FPS,
            "format": "MP4",
            "size_bytes": output_path.stat().st_size,
            "edit_mode": "ai_selected_source_segments",
            "segments_used": len(selected),
            "source_segments": selected,
            "duration_seconds": round(actual_duration, 2),
        }
    finally:
        for path in [temporary_output, concat_list, *segment_paths, *caption_paths]:
            if path.exists():
                try:
                    path.unlink()
                except OSError:
                    logger.exception("Could not remove temporary montage file: %s", path)


def list_edited_videos():
    initialize_editor()
    results = []
    for path in EDITED_DIR.iterdir():
        if path.is_file() and re.fullmatch(r"[0-9a-f]{32}\.mp4", path.name):
            results.append({"filename": path.name, "size": path.stat().st_size})
    return sorted(results, key=lambda item: item["filename"], reverse=True)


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
    return {"deleted_count": deleted_count, "errors": errors}
