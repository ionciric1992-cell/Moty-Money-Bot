import os
import re
import base64
import json
import subprocess
import tempfile

from pathlib import Path

from openai import OpenAI


UPLOAD_DIR = Path("/data/uploads")
MODEL = os.getenv("OPENAI_VISION_MODEL", "gpt-4.1-mini")

ALLOWED_EXTENSIONS = {".mp4", ".mov", ".webm"}
MAX_FRAMES = 8
MAX_VIDEO_SIZE = 200 * 1024 * 1024
FFPROBE_TIMEOUT = 30
FRAME_TIMEOUT = 45


def validate_video_filename(filename):
    if not isinstance(filename, str):
        raise ValueError("Invalid filename.")

    if not re.fullmatch(r"[0-9a-f]{32}\.(mp4|mov|webm)", filename):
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
            timeout=FFPROBE_TIMEOUT,
            check=True,
        )
        duration = float(result.stdout.strip())
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, ValueError) as exc:
        raise ValueError("Could not read the video duration.") from exc

    if duration <= 0:
        raise ValueError("Could not determine video duration.")

    return duration


def extract_frames(video_path, output_dir):
    """Extract evenly spaced real frames and retain their video timestamps."""
    duration = get_video_duration(video_path)

    # Avoid the very first/last instant, where a frame may be black or absent.
    if duration <= 1:
        timestamps = [duration * 0.5]
    else:
        start = min(0.25, duration * 0.05)
        end = max(start, duration - min(0.25, duration * 0.05))
        if MAX_FRAMES == 1:
            timestamps = [(start + end) / 2]
        else:
            step = (end - start) / (MAX_FRAMES - 1)
            timestamps = [start + step * i for i in range(MAX_FRAMES)]

    frames = []

    for index, timestamp in enumerate(timestamps):
        output_path = output_dir / f"frame_{index}.jpg"

        command = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel", "error",
            "-y",
            "-ss", f"{timestamp:.3f}",
            "-i", str(video_path),
            "-frames:v", "1",
            "-vf", "scale=1280:-2",
            "-q:v", "2",
            str(output_path),
        ]

        try:
            subprocess.run(
                command,
                capture_output=True,
                text=True,
                timeout=FRAME_TIMEOUT,
                check=True,
            )
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            # One unreadable timestamp should not prevent analysis of the
            # remaining frames.
            continue

        if output_path.is_file() and output_path.stat().st_size > 0:
            frames.append((output_path, timestamp))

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

        frames, duration = extract_frames(video_path, temp_dir)

        instructions = (
            "You are analyzing sampled still images taken directly from one "
            "creator video. The images are supplied in chronological order, "
            "and each image is labeled with its exact timestamp. "
            "STRICT EVIDENCE RULES: describe only people, objects, clothing, "
            "backgrounds, poses, and actions that are actually visible in "
            "the supplied images. Never invent a movement, pose, camera angle, "
            "clothing detail, object, scene, or event. Do not claim that a "
            "person spins, jumps, kneels, lifts a leg, changes position, or "
            "performs any other movement unless the sampled images visibly "
            "support that claim. Still images cannot prove what happens "
            "between timestamps. If an action or detail is unclear, say "
            "'not clear from the sampled frames'. Do not describe an imagined "
            "sequence between two frames. Do not infer identity, age, or "
            "personal characteristics. "
            "Separate direct visual observations from editing suggestions. "
            "When describing a frame, cite its supplied timestamp. "
            "If there is not enough visual evidence for a section, say so "
            "instead of filling the gap. "
            "\n\nReturn a concise production report with these sections:\n"
            "1. Video summary: only the overall content directly supported "
            "by the sampled frames.\n"
            "2. Visual style and mood: visible lighting, colors, framing, "
            "and setting.\n"
            "3. Clothing, setting and visible objects/actions: list only "
            "clearly visible details.\n"
            "4. Sampled-frame observations: describe each supplied frame "
            "separately, using its timestamp; do not invent motion between "
            "frames.\n"
            "5. Best visible moments to keep or emphasize: refer only to "
            "specific supplied timestamps.\n"
            "6. Suggested on-screen text: suggestions must fit the content "
            "actually visible; do not present them as facts from the video.\n"
            "7. Editing recommendations for a vertical 9:16 TikTok: give "
            "practical recommendations without claiming that edits already "
            "exist in the source.\n"
            "8. Suggested caption and call to action: keep them relevant "
            "to the visible content and avoid unsupported claims.\n"
            f"\nVideo duration: {duration:.1f} seconds. "
            f"Number of successfully sampled frames: {len(frames)}."
        )

        content = [
            {
                "type": "input_text",
                "text": instructions,
            }
        ]

        for frame_path, timestamp in frames:
            with open(frame_path, "rb") as image_file:
                encoded = base64.b64encode(
                    image_file.read()
                ).decode("utf-8")

            content.append({
                "type": "input_text",
                "text": f"Actual video frame at {timestamp:.2f} seconds:",
            })
            content.append({
                "type": "input_image",
                "image_url": f"data:image/jpeg;base64,{encoded}",
                "detail": "high",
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

        report = (response.output_text or "").strip()

        if not report:
            raise ValueError("AI returned an empty analysis.")

        # Ask for a conservative edit plan anchored to the exact sampled
        # timestamps. Still frames cannot establish motion between samples,
        # so each selected interval stays close to a frame that was actually seen.
        sampled_times = [round(timestamp, 2) for _, timestamp in frames]
        plan_prompt = (
            "Create a conservative short-form edit plan using ONLY the supplied "
            "sampled timestamps and the visual report. Return valid JSON only "
            "with this shape: {\"segments\":[{\"start\":number,"
            "\"end\":number,\"caption\":string}]}. Choose 2 to 4 "
            "strong, visually distinct moments if possible. Every segment must "
            "contain at least one sampled timestamp inside it, must be 1.5 to "
            "3.5 seconds long, and must stay within the source duration. Keep "
            "segments in chronological order and do not overlap. Do not claim "
            "unobserved actions. For each segment, write a natural, concise on-screen caption "
            "based only on visible details nearest its midpoint. Write like a "
            "human TikTok editor: a short, clear phrase of 2 to 5 words, not a "
            "literal narration of the frame and not an awkward gerund phrase. "
            "Use natural English and correct grammar. Do not invent dialogue, "
            "emotions, relationships, events, or actions that a still frame "
            "cannot prove. Mention objects or activities only when clearly "
            "visible. Do not reuse or paraphrase captions across segments. "
            "Avoid generic praise and filler such as 'amazing moment', "
            "'great vibes', 'dynamic action', or 'strength and skill'. If no "
            "natural accurate caption is possible, use an empty caption string. "
            "Maximum 30 characters per caption. Prefer 2 or 3 distinct accurate "
            "captions over repetitive ones. If evidence is insufficient, return "
            "{\\"segments\\":[]} . "
            f"Source duration: {duration:.2f} seconds. "
            f"Observed frame timestamps: {sampled_times}. Visual report: {report}"
        )
        plan_response = client.responses.create(
            model=MODEL,
            input=plan_prompt,
        )
        plan_text = (plan_response.output_text or "").strip()
        edit_segments = []
        try:
            # Tolerate a fenced JSON response while rejecting malformed plans.
            cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", plan_text, flags=re.I)
            payload = json.loads(cleaned)
            proposed = payload.get("segments", []) if isinstance(payload, dict) else []
            if isinstance(proposed, list):
                for item in proposed[:4]:
                    if not isinstance(item, dict):
                        continue
                    start = float(item["start"])
                    end = float(item["end"])
                    caption = re.sub(r"[\r\n]+", " ", str(item.get("caption", ""))).strip()[:30]
                    # Suppress exact duplicate captions while retaining valid footage.
                    if caption and any(
                        caption.casefold() == existing["caption"].casefold()
                        for existing in edit_segments
                    ):
                        caption = ""
                    anchor_ok = any(start <= stamp <= end for stamp in sampled_times)
                    if (anchor_ok and start >= 0 and end <= duration and
                            1.5 <= end - start <= 3.5 and
                            (not edit_segments or start >= edit_segments[-1]["end"])):
                        edit_segments.append({"start": round(start, 3), "end": round(end, 3), "caption": caption})
        except (ValueError, TypeError, KeyError, json.JSONDecodeError):
            edit_segments = []

        return {
            "filename": filename,
            "duration_seconds": round(duration, 1),
            "frames_analyzed": len(frames),
            "model": MODEL,
            "analysis": report,
            "edit_segments": edit_segments,
            "edit_plan_status": "ready" if edit_segments else "no_reliable_segments",
        }
