import logging
import math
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
MAX_AI_SEGMENTS = 7
MAX_AI_EDIT_DURATION = 90.0
MAX_AI_SEGMENT_DURATION = 45.0
MIN_SEGMENT_DURATION = 0.5
AI_MONTAGE_WORK_WIDTH = 540
AI_MONTAGE_WORK_HEIGHT = 960
AI_MONTAGE_CAPTION_FONT_SIZE = 52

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
    """Convert the entire source to portrait format with memory-bounded FFmpeg filters."""
    initialize_editor()
    input_path = validate_video(filename)
    output_filename = f"{uuid.uuid4().hex}.mp4"
    output_path = EDITED_DIR / output_filename
    temporary_path = EDITED_DIR / f"{uuid.uuid4().hex}.tmp.mp4"

    # Keep the blurred background at half resolution before enlarging it.
    # This avoids holding two full-resolution 1080x1920 filter branches in RAM.
    filter_complex = (
        "[0:v]split=2[background][foreground];"
        "[background]scale=540:960:force_original_aspect_ratio=increase,"
        "crop=540:960,boxblur=12:6,"
        "scale=1080:1920,eq=brightness=-0.035:contrast=1.02:saturation=0.90[bg];"
        "[foreground]scale=1080:1920:force_original_aspect_ratio=decrease,"
        "eq=brightness=0.015:contrast=1.04:saturation=1.06,"
        "setsar=1[fg];"
        "[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1,fps=30,"
        "format=yuv420p[v]"
    )
    command = [
        "ffmpeg", "-hide_banner", "-loglevel", "warning", "-nostdin", "-y",
        "-filter_complex_threads", "1",
        "-i", str(input_path), "-filter_complex", filter_complex,
        "-map", "[v]", "-map", "0:a?", "-c:v", "libx264",
        "-threads", "1", "-preset", "ultrafast", "-crf", "24",
        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
        str(temporary_path),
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
        if not math.isfinite(start) or not math.isfinite(end):
            raise ValueError(f"AI segment {index} timestamps must be finite numbers.")
        if start < 0 or end <= start:
            raise ValueError(f"AI segment {index} has invalid timestamps.")
        if end > source_duration:
            raise ValueError(f"AI segment {index} ends after the source video duration.")
        length = end - start
        if length > MAX_AI_SEGMENT_DURATION:
            raise ValueError(
                f"AI segment {index} is too long. Maximum is "
                f"{int(MAX_AI_SEGMENT_DURATION)} seconds."
            )
        if length < MIN_SEGMENT_DURATION:
            raise ValueError(
                f"AI segment {index} is too short. Minimum is {MIN_SEGMENT_DURATION} seconds."
            )
        if validated and start < validated[-1]["end"]:
            raise ValueError(f"AI segment {index} overlaps the previous segment.")
        total_duration += length
        caption = str(segment.get("caption", "") or "").strip()
        caption = re.sub(r"[\r\n]+", " ", caption)
        caption = caption[:80]
        validated.append({"start": start, "end": end, "caption": caption})

    if total_duration > MAX_AI_EDIT_DURATION:
        raise ValueError(
            f"AI montage is too long. Maximum combined duration is "
            f"{int(MAX_AI_EDIT_DURATION)} seconds."
        )
    return validated, total_duration


def _ai_montage_work_filter():
    """Normalize montage clips at half resolution to reduce FFmpeg peak RAM."""
    return (
        f"scale={AI_MONTAGE_WORK_WIDTH}:{AI_MONTAGE_WORK_HEIGHT}:"
        "force_original_aspect_ratio=decrease,"
        f"pad={AI_MONTAGE_WORK_WIDTH}:{AI_MONTAGE_WORK_HEIGHT}:"
        "(ow-iw)/2:(oh-ih)/2:color=black,"
        "setsar=1,fps=30,format=yuv420p,settb=AVTB"
    )


def _wrap_montage_caption(caption, max_line_chars=24):
    """Wrap short captions into readable lines without splitting words."""
    words = str(caption or "").split()
    lines = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if current and len(candidate) > max_line_chars:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return "\n".join(lines)


def _ai_montage_caption_filter(caption_path):
    """Render larger, high-contrast, wrapped captions with safe vertical margins."""
    # Caption files are generated internally with UUID-based names under EDITED_DIR.
    escaped_path = str(caption_path)
    return (
        f"drawtext=textfile='{escaped_path}':"
        f"fontcolor=white:fontsize={AI_MONTAGE_CAPTION_FONT_SIZE}:"
        "line_spacing=8:borderw=3:bordercolor=black:"
        "box=1:boxcolor=black@0.72:boxborderw=14:"
        "x=(w-text_w)/2:y=h*0.64"
    )


def _ai_montage_final_audio_filter():
    """Apply a conservative pre-AAC ceiling to leave room for codec overshoot."""
    return (
        "aresample=48000,"
        "aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
        "alimiter=limit=0.80:level=disabled"
    )


def _verify_ai_montage_audio_true_peak(path, ceiling_db=-1.10):
    """Measure decoded AAC true peak; reject outputs that exceed the safety ceiling."""
    command = [
        "ffmpeg", "-hide_banner", "-nostats", "-i", str(path),
        "-filter_complex", "ebur128=peak=true", "-f", "null", "-",
    ]
    try:
        result = subprocess.run(
            command, capture_output=True, text=True, errors="replace",
            timeout=60, check=True,
        )
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as exc:
        logger.error("Could not measure final montage true peak: %s", getattr(exc, "stderr", ""))
        raise ValueError("Could not verify the final montage audio true peak.") from exc

    match = re.search(r"True peak:\s*Peak:\s*(-?\d+(?:\.\d+)?) dBFS", result.stderr)
    if not match:
        logger.error("FFmpeg ebur128 true-peak result was not found: %s", result.stderr[-4000:])
        raise ValueError("FFmpeg did not report a measurable true peak for the final montage audio.")
    measured_db = float(match.group(1))
    if measured_db > ceiling_db:
        raise ValueError(
            f"Final montage audio true peak is {measured_db:.2f} dBFS; "
            f"maximum allowed is {ceiling_db:.2f} dBFS."
        )
    return measured_db


def _ai_montage_transition_duration(segment_durations):
    """Use a slightly longer, bounded video/audio crossfade for cleaner cuts."""
    if not segment_durations:
        return 0.0
    return min(0.30, min(float(value) for value in segment_durations) / 2.0)


def _validate_unique_montage_captions(segments):
    """Reject duplicate non-empty captions before rendering; never silently rewrite them."""
    seen = set()
    validated = []
    for index, segment in enumerate(segments, start=1):
        item = dict(segment)
        caption = re.sub(r"\s+", " ", str(item.get("caption", "") or "")).strip()
        key = re.sub(r"[\W_]+", " ", caption.casefold()).strip()
        if key and key in seen:
            raise ValueError(
                f"AI montage caption {index} duplicates an earlier caption; "
                "regenerate captions before rendering."
            )
        if key:
            seen.add(key)
        item["caption"] = caption
        validated.append(item)
    return validated


def _deduplicate_montage_captions(segments):
    """Normalize captions and suppress repeats or unusable fragments without inventing text."""
    seen = set()
    result = []
    for segment in segments:
        item = dict(segment)
        caption = re.sub(r"\s+", " ", str(item.get("caption", "") or "")).strip()
        # Compare captions after removing case, punctuation, and formatting
        # differences so visually identical text is not repeated.
        key = re.sub(r"[\W_]+", " ", caption.casefold()).strip()
        if len(key) < 4 or key in seen:
            caption = ""
        else:
            seen.add(key)
        item["caption"] = caption
        result.append(item)
    return result

def _montage_caption_timeline(segment_durations, caption_paths, fade_duration):
    """Return each caption's own stable timeline window, avoiding crossfade overlaps."""
    timeline = []
    offset = 0.0
    count = len(segment_durations)
    for index, duration in enumerate(segment_durations):
        start = offset + (fade_duration / 2.0 if index else 0.0)
        end = offset + duration - (fade_duration / 2.0 if index < count - 1 else 0.0)
        path = caption_paths[index] if index < len(caption_paths) else None
        if path and end > start:
            timeline.append((path, start, end))
        offset += duration - (fade_duration if index < count - 1 else 0.0)
    return timeline


def _build_final_montage_video_filter(caption_paths, segment_durations, fade_duration):
    """Apply captions after transitions with bounded fade-in/out inside each clip window."""
    video_filter = "scale=1080:1920:flags=bilinear,setsar=1,format=yuv420p"
    caption_fade = 0.12
    for caption_path, start, end in _montage_caption_timeline(
        segment_durations, caption_paths, fade_duration
    ):
        segment_caption_fade = min(caption_fade, max(0.0, (end - start) / 4.0))
        video_filter += "," + _ai_montage_caption_filter(caption_path)
        video_filter += ":enable='gte(t,{:.3f})*lt(t,{:.3f})'".format(start, end)
        if segment_caption_fade:
            # Escape expression commas for FFmpeg filtergraph parsing. Alpha
            # reaches 1 between fades; text never fades outside its own window.
            alpha = (
                "if(lt(t,{start:.3f}+{fade:.3f})\\,(t-{start:.3f})/{fade:.3f}\\,"
                "if(gt(t,{end:.3f}-{fade:.3f})\\,({end:.3f}-t)/{fade:.3f}\\,1))"
            ).format(start=start, end=end, fade=segment_caption_fade)
            video_filter += ":alpha='{}'".format(alpha)
    return video_filter


def create_ai_edited_video(filename, segments):
    """Create a vertical montage from source intervals with smooth crossfades.

    Each selected source interval is normalized separately, then joined with
    short video and audio crossfades. No generated footage is introduced.
    """
    initialize_editor()
    input_path = validate_video(filename)
    source_duration, has_audio = _probe_video(input_path)
    selected, _ = _validate_ai_segments(segments, source_duration)
    selected = _validate_unique_montage_captions(selected)

    output_filename = f"{uuid.uuid4().hex}.mp4"
    output_path = EDITED_DIR / output_filename
    work_id = uuid.uuid4().hex
    temporary_output = EDITED_DIR / f"{work_id}.tmp.mp4"
    segment_paths = []
    caption_paths = []

    try:
        segment_durations = []
        # Render one source interval at a time to keep peak memory use low.
        for index, segment in enumerate(selected):
            segment_path = EDITED_DIR / f"{work_id}.segment{index}.mp4"
            segment_paths.append(segment_path)
            start_time = segment["start"]
            end_time = segment["end"]
            segment_duration = end_time - start_time

            command = [
                "ffmpeg", "-hide_banner", "-loglevel", "warning",
                "-nostdin", "-y", "-threads", "1",
                "-i", str(input_path),
                "-ss", f"{start_time:.3f}",
                "-t", f"{segment_duration:.3f}",
                "-map", "0:v:0",
            ]
            if has_audio:
                command.extend(["-map", "0:a:0?"])

            video_filter = _ai_montage_work_filter()
            caption = segment.get("caption", "")
            caption_paths.append(None)
            if caption:
                caption_path = EDITED_DIR / f"{work_id}.caption{index}.txt"
                caption_path.write_text(_wrap_montage_caption(caption), encoding="utf-8")
                caption_paths[-1] = caption_path
            command.extend([
                "-vf", video_filter,
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23",
                "-pix_fmt", "yuv420p", "-r", "30", "-threads", "1",
            ])
            if has_audio:
                command.extend([
                    "-af",
                    "asetpts=PTS-STARTPTS,aresample=48000,"
                    "aformat=sample_fmts=fltp:sample_rates=48000:"
                    "channel_layouts=stereo,alimiter=limit=0.95:level=disabled",
                    "-c:a", "aac", "-b:a", "160k",
                    "-ar", "48000", "-ac", "2",
                ])
            command.extend(["-movflags", "+faststart", str(segment_path)])
            _run_ffmpeg(command, segment_path)

            rendered_duration, rendered_has_audio = _probe_video(segment_path)
            if has_audio and not rendered_has_audio:
                raise ValueError(f"Audio is missing from montage segment {index + 1}.")
            segment_durations.append(rendered_duration)

        if len(segment_paths) == 1:
            # A single selected interval needs no transition graph.
            single_command = [
                "ffmpeg", "-hide_banner", "-loglevel", "warning",
                "-nostdin", "-y", "-i", str(segment_paths[0]),
                "-map", "0:v:0",
            ]
            if has_audio:
                single_command.extend(["-map", "0:a:0?"])
            single_command.extend([
                "-vf", "scale=1080:1920:flags=bilinear,setsar=1,format=yuv420p",
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23",
                "-pix_fmt", "yuv420p", "-r", "30", "-threads", "1",
            ])
            if has_audio:
                single_command.extend([
                    "-af", _ai_montage_final_audio_filter(),
                    "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2",
                ])
            single_command.extend(["-movflags", "+faststart", str(temporary_output)])
            _run_ffmpeg(single_command, temporary_output)
        else:
            # Join clips incrementally. Each FFmpeg transition process receives
            # exactly two inputs, avoiding a large multi-input xfade graph.
            fade_duration = _ai_montage_transition_duration(segment_durations)
            current_path = segment_paths[0]
            current_duration = segment_durations[0]
            merge_paths = []

            for index in range(1, len(segment_paths)):
                next_path = EDITED_DIR / f"{work_id}.merge{index}.mp4"
                merge_paths.append(next_path)
                offset = max(0.0, current_duration - fade_duration)
                filters = [
                    "[0:v]settb=AVTB[v0];[1:v]settb=AVTB[v1];"
                    f"[v0][v1]xfade=transition=fade:"
                    f"duration={fade_duration:.3f}:offset={offset:.3f},"
                    "setsar=1,fps=30,format=yuv420p,settb=AVTB[vout]"
                ]
                if has_audio:
                    filters.append(
                        f"[0:a][1:a]acrossfade=d={fade_duration:.3f}:"
                        "c1=tri:c2=tri,alimiter=limit=0.95:level=disabled[aout]"
                    )

                command = [
                    "ffmpeg", "-hide_banner", "-loglevel", "warning",
                    "-nostdin", "-y", "-filter_complex_threads", "1",
                    "-threads", "1", "-i", str(current_path),
                    "-threads", "1", "-i", str(segment_paths[index]),
                    "-filter_complex", ";".join(filters),
                    "-map", "[vout]",
                ]
                if has_audio:
                    command.extend(["-map", "[aout]"])
                command.extend([
                    "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23",
                    "-pix_fmt", "yuv420p", "-r", "30", "-threads", "1",
                ])
                if has_audio:
                    command.extend([
                        "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2",
                    ])
                command.extend(["-movflags", "+faststart", str(next_path)])
                _run_ffmpeg(command, next_path)

                current_duration += segment_durations[index] - fade_duration
                current_path = next_path

            # Upscale only once after all low-resolution pairwise joins.
            final_command = [
                "ffmpeg", "-hide_banner", "-loglevel", "warning",
                "-nostdin", "-y", "-threads", "1",
                "-i", str(current_path),
                "-vf", _build_final_montage_video_filter(
                    caption_paths, segment_durations, fade_duration
                ),
                "-map", "0:v:0",
            ]
            if has_audio:
                final_command.extend(["-map", "0:a:0?"])
            final_command.extend([
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "23",
                "-pix_fmt", "yuv420p", "-r", "30", "-threads", "1",
            ])
            if has_audio:
                # Apply a final limiter after all crossfades; copying intermediate
                # audio bypassed this safety stage and could retain transition peaks.
                final_command.extend([
                    "-af", _ai_montage_final_audio_filter(),
                    "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2",
                ])
            final_command.extend(["-movflags", "+faststart", str(temporary_output)])
            _run_ffmpeg(final_command, temporary_output)
        actual_duration, output_has_audio = _probe_video(temporary_output)
        if has_audio and not output_has_audio:
            raise ValueError("The montage was created but its audio track is missing.")
        if has_audio:
            _verify_ai_montage_audio_true_peak(temporary_output)
        expected_duration = sum(segment_durations)
        if len(segment_paths) > 1:
            expected_duration -= fade_duration * (len(segment_paths) - 1)
        if abs(actual_duration - expected_duration) > 0.60:
            raise ValueError(
                "The montage duration does not match the selected segments "
                f"(expected about {expected_duration:.2f}s, got {actual_duration:.2f}s)."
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
            "edit_mode": "ai_selected_source_segments_crossfade",
            "segments_used": len(selected),
            "source_segments": selected,
            "transition": "fade",
            "transition_duration_seconds": round(fade_duration, 2) if len(selected) > 1 else 0,
            "duration_seconds": round(actual_duration, 2),
            "source_has_audio": has_audio,
            "audio_included": output_has_audio,
        }
    finally:
        for path in [temporary_output, *segment_paths, *caption_paths, *locals().get("merge_paths", [])]:
            if path and path.exists():
                try:
                    path.unlink()
                except OSError:
                    logger.exception("Could not remove temporary montage file: %s", path)



def build_local_test_segments(source_duration):
    """Build a no-AI test plan from real source time ranges spread across the video.

    This is an editor/FFmpeg smoke test, not an AI best-moment selector.
    No generated frames, captions, or repeated source footage are introduced.
    """
    duration = float(source_duration)
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("The source video has an invalid duration.")

    if duration >= 20:
        count = 5
        clip_length = 3.0
        centers = [
            duration * fraction
            for fraction in (0.12, 0.31, 0.50, 0.69, 0.88)
        ]
    elif duration >= 6:
        count = 2
        clip_length = min(3.0, duration * 0.35)
        centers = [duration * 0.25, duration * 0.75]
    else:
        count = 1
        clip_length = duration
        centers = [duration / 2.0]

    segments = []
    for center in centers[:count]:
        length = min(clip_length, duration)
        start = max(0.0, min(duration - length, center - length / 2.0))
        end = min(duration, start + length)
        segments.append({
            "start": round(start, 3),
            "end": round(end, 3),
            "caption": "",
        })

    segments.sort(key=lambda item: item["start"])
    validated, _ = _validate_ai_segments(segments, duration)
    return validated


def create_local_test_montage(filename):
    """Render an evenly spaced real-footage montage without any OpenAI/API call."""
    initialize_editor()
    input_path = validate_video(filename)
    source_duration, _ = _probe_video(input_path)
    segments = build_local_test_segments(source_duration)
    result = create_ai_edited_video(filename, segments)
    result["edit_mode"] = "local_no_ai_evenly_spaced_source_segments"
    result["ai_api_used"] = False
    return result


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
    # Do not follow a symlink out of the edited-video storage directory.
    if path.is_symlink() or not path.is_file():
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