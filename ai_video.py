import os
import re
import logging
import base64
import difflib
import json
import math
import subprocess
import tempfile
import time

from pathlib import Path

from openai import OpenAI


logger = logging.getLogger(__name__)

UPLOAD_DIR = Path("/data/uploads")
MODEL = os.getenv("OPENAI_VISION_MODEL", "gpt-4.1-mini")

ALLOWED_EXTENSIONS = {".mp4", ".mov", ".webm"}
MAX_FRAMES = 24
MAX_VIDEO_SIZE = 200 * 1024 * 1024
FFPROBE_TIMEOUT = 30
FRAME_TIMEOUT = 45


def openai_credit_error_message(error):
    """Return a user-safe message only for exhausted OpenAI API credits."""
    status_code = getattr(error, "status_code", None)
    body = getattr(error, "body", None)
    if isinstance(body, dict):
        details = body.get("error", body)
        if isinstance(details, dict):
            code = str(details.get("code", "")).lower()
            message = str(details.get("message", "")).lower()
        else:
            code, message = "", str(details).lower()
    else:
        code, message = "", str(error).lower()

    if status_code == 429 and (
        code in {"insufficient_quota", "billing_hard_limit_reached"}
        or "you have no credits remaining" in message
        or "insufficient_quota" in message
        or "billing hard limit" in message
        or "configured spend limit" in message
        or "spend limit" in message
    ):
        return (
            "OpenAI API credits are exhausted or a billing/spend limit has been reached. "
            "No montage was created. Check API billing, usage, and project/org spend limits "
            "before retrying; the bot will not automatically repeat this paid request."
        )
    return None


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
    except FileNotFoundError as exc:
        logger.exception("FFprobe executable is missing while probing %s", path.name)
        raise ValueError("FFprobe is not installed or is not available on PATH.") from exc
    except subprocess.TimeoutExpired as exc:
        logger.exception("FFprobe timed out while probing %s", path.name)
        raise ValueError("FFprobe timed out while reading video metadata.") from exc
    except subprocess.CalledProcessError as exc:
        stderr = (exc.stderr or "").strip()[-1500:]
        logger.error("FFprobe failed for %s (exit %s): %s", path.name, exc.returncode, stderr)
        raise ValueError("FFprobe could not read this video. Check the file/container codecs.") from exc
    except ValueError as exc:
        logger.exception("FFprobe returned an invalid duration for %s", path.name)
        raise ValueError("FFprobe returned an invalid video duration.") from exc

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

    # Decode the source once instead of launching one FFmpeg process per
    # timestamp. Repeated seeking/decoding can exhaust Railway's memory and
    # cause the OS to kill each FFmpeg process with exit code -9.
    output_pattern = output_dir / "frame_%03d.jpg"
    sample_rate = max(1, len(timestamps)) / max(duration, 0.1)
    command = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-threads", "1", "-filter_threads", "1",
        "-i", str(video_path),
        "-vf", f"fps={sample_rate:.8f},scale=1280:-2",
        "-frames:v", str(len(timestamps)),
        "-q:v", "2", str(output_pattern),
    ]

    try:
        subprocess.run(command, capture_output=True, text=True,
                       timeout=max(FRAME_TIMEOUT, 60), check=True)
    except FileNotFoundError as exc:
        logger.exception("FFmpeg executable is missing during frame extraction")
        raise ValueError("FFmpeg is not installed or is not available on PATH.") from exc
    except subprocess.TimeoutExpired as exc:
        logger.error("FFmpeg timed out extracting frames from %s (duration %.2fs)",
                     video_path.name, duration)
        raise ValueError("FFmpeg timed out while extracting video frames.") from exc
    except subprocess.CalledProcessError as exc:
        stderr = (exc.stderr or "").strip()[-1500:]
        logger.error("Single-pass FFmpeg extraction failed for %s (exit %s): %s",
                     video_path.name, exc.returncode, stderr)
        raise ValueError(
            "FFmpeg could not decode this video in a single pass. Check its codec, "
            "resolution, and Railway memory limits. "
            f"FFmpeg diagnostic: {stderr or f'exit code {exc.returncode}'}"
        ) from exc

    frames = []
    for index, timestamp in enumerate(timestamps):
        output_path = output_dir / f"frame_{index:03d}.jpg"
        if output_path.is_file() and output_path.stat().st_size > 0:
            frames.append((output_path, timestamp))

    if not frames:
        raise ValueError("FFmpeg completed but produced no sampled video frames.")

    return frames, duration



def _additional_frame_timestamps(sampled_times, duration, max_frames=12,
                                excluded_intervals=None):
    """Choose supplemental source timestamps from gaps not already used by anchors."""
    if max_frames <= 0:
        return []
    ordered = sorted({
        float(value) for value in sampled_times
        if 0.0 <= float(value) <= duration
    })
    excluded = sorted(
        (max(0.0, float(start)), min(duration, float(end)))
        for start, end in (excluded_intervals or [])
        if float(start) < float(end)
    )

    def is_near_used_interval(stamp, margin=0.35):
        return any(start - margin <= stamp <= end + margin for start, end in excluded)

    # Midpoints provide genuinely new evidence between the original samples.
    candidates = []
    for left, right in zip(ordered, ordered[1:]):
        if right - left < 0.50:
            continue
        stamp = round((left + right) / 2.0, 3)
        if any(abs(stamp - existing) < 0.25 for existing in ordered):
            continue
        if not is_near_used_interval(stamp):
            candidates.append(stamp)

    candidates = sorted(set(candidates))
    if len(candidates) <= max_frames:
        return candidates

    # Farthest-point selection spreads the limited frame budget across the
    # remaining usable timeline instead of repeatedly sampling one region.
    selected = [candidates[0], candidates[-1]] if max_frames > 1 else [candidates[len(candidates) // 2]]
    while len(selected) < max_frames:
        remaining = [stamp for stamp in candidates if stamp not in selected]
        if not remaining:
            break
        next_stamp = max(
            remaining,
            key=lambda stamp: min(abs(stamp - chosen) for chosen in selected),
        )
        selected.append(next_stamp)
    return sorted(selected)


def extract_additional_frames(video_path, output_dir, sampled_times, duration,
                              max_frames=12, excluded_intervals=None):
    """Extract supplemental original frames for analysis only; never render or alter video."""
    timestamps = _additional_frame_timestamps(
        sampled_times, duration, max_frames=max_frames,
        excluded_intervals=excluded_intervals,
    )
    frames = []
    for index, timestamp in enumerate(timestamps):
        output_path = output_dir / f"extra_frame_{index}.jpg"
        command = [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-ss", f"{timestamp:.3f}", "-i", str(video_path),
            "-frames:v", "1", "-vf", "scale=1280:-2", "-q:v", "2",
            str(output_path),
        ]
        try:
            subprocess.run(
                command, capture_output=True, text=True,
                timeout=FRAME_TIMEOUT, check=True,
            )
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            continue
        if output_path.is_file() and output_path.stat().st_size > 0:
            frames.append((output_path, timestamp))
    return frames



def _build_frame_grounded_input(prompt, frames):
    """Attach original sampled frames and exact timestamps to a vision request."""
    content = [{"type": "input_text", "text": prompt}]
    for frame_path, timestamp in frames:
        with open(frame_path, "rb") as image_file:
            encoded = base64.b64encode(image_file.read()).decode("ascii")
        content.append({
            "type": "input_text",
            "text": f"Actual source frame at {timestamp:.2f} seconds:",
        })
        content.append({
            "type": "input_image",
            "image_url": f"data:image/jpeg;base64,{encoded}",
            "detail": "high",
        })
    return [{"role": "user", "content": content}]


def _normalize_caption_diagnostic(value):
    """Return a stable diagnostic form without changing caption acceptance."""
    return re.sub(r"\s+", " ", re.sub(
        r"[^a-z0-9 ]+", " ", str(value or "").casefold()
    )).strip()


def _caption_content_words(value):
    """Normalize caption words so inflections do not disguise repeated ideas."""
    stop_words = {
        "a", "an", "and", "at", "by", "for", "from", "in", "near",
        "of", "on", "the", "to", "with", "behind",
    }
    words = re.sub(r"[^a-z0-9 ]+", " ", str(value).casefold()).split()
    normalized = []
    for word in words:
        if word in stop_words:
            continue
        # Small deterministic stemmer for common caption inflections.
        if len(word) > 5 and word.endswith("ing"):
            word = word[:-3]
        elif len(word) > 4 and word.endswith("ed"):
            word = word[:-2]
        elif len(word) > 4 and word.endswith("s"):
            word = word[:-1]
        normalized.append(word)
    return normalized


_CAPTION_DANGLING_ENDINGS = {
    "a", "an", "the", "and", "or", "but", "to", "of", "for",
    "with", "from", "while", "as", "at", "in", "on", "by",
    "into", "during", "after", "before", "through", "around", "near",
    "over", "under", "because", "against", "beside", "onto", "off",
    "along", "across", "above", "below", "within", "without", "about",
}
_CAPTION_DANGLING_STARTS = {"and", "or", "but", "while", "because", "although"}


def _clean_montage_caption(value, limit=30):
    """Normalize a caption and reject overlength text instead of truncating it."""
    caption = re.sub(r"[\r\n]+", " ", str(value or "")).strip().strip("\\\"'“”")
    caption = re.sub(r"\s+", " ", caption)
    # Truncation can silently turn a grounded sentence into an incomplete
    # fragment. Reject it and let the bounded model retry produce a shorter
    # complete caption; never alter the model's wording to make it fit.
    if len(caption) > limit:
        return ""

    words = caption.split()
    if not words:
        return ""
    # Cleanup is formatting-only: never remove words to make an unfinished
    # model caption appear complete. Completeness checks reject dangling tails.
    return " ".join(words).strip()


def _captions_are_too_similar(first, second):
    """Detect repeated wording and captions that describe the same core action."""
    first_words = _caption_content_words(first)
    second_words = _caption_content_words(second)
    if not first_words or not second_words:
        return False

    # Canonicalize a small, conservative set of common pose synonyms.
    pose_aliases = {
        "sideways": "side", "stance": "pose", "flex": "bent", "flexed": "bent",
        "elbow": "arm", "elbows": "arm", "arms": "arm",
        "raised": "raise", "lifted": "raise", "lowered": "lower",
    }
    first_words = [pose_aliases.get(word, word) for word in first_words]
    second_words = [pose_aliases.get(word, word) for word in second_words]

    first_text = " ".join(first_words)
    second_text = " ".join(second_words)
    if first_text == second_text:
        return True

    first_set, second_set = set(first_words), set(second_words)
    shared = first_set & second_set

    # Different explicit body orientations are meaningful visual distinctions,
    # even when the captions share generic terms such as standing/pose/arms.
    orientation_terms = {"front", "side", "back", "profile", "threequarter"}
    first_orientations = first_set & orientation_terms
    second_orientations = second_set & orientation_terms
    if first_orientations and second_orientations and first_orientations != second_orientations:
        return False

    # Normalize common pose/action paraphrases before comparing. This is a
    # deliberately small vocabulary, not a broad semantic guess.
    aliases = {
        "sideways": "side", "stance": "pose", "flexed": "bent",
        "elbows": "arms", "elbow": "arm", "raised": "lifted",
        "lowered": "down", "arms": "arm", "legs": "leg",
    }
    first_words = [aliases.get(word, word) for word in first_words]
    second_words = [aliases.get(word, word) for word in second_words]
    first_text = " ".join(first_words)
    second_text = " ".join(second_words)
    if first_text == second_text:
        return True

    first_set, second_set = set(first_words), set(second_words)
    shared = first_set & second_set
    overlap = len(shared) / len(first_set | second_set)
    sequence_similarity = difflib.SequenceMatcher(
        None, first_text, second_text
    ).ratio()

    # Contrasting limb configurations describe different poses, even when
    # generic framing words overlap heavily.
    pose_contrasts = ({"both", "one"}, {"raised", "down"}, {"lifted", "lowered"})
    if any(pair <= first_set | second_set and (pair & first_set) and (pair & second_set)
           and (pair & first_set) != (pair & second_set) for pair in pose_contrasts):
        return False

    return (
        (len(shared) >= 2 and overlap >= 0.50)
        or overlap >= 0.40
        or sequence_similarity >= 0.72
    )


_NEUTRAL_MONTAGE_CAPTIONS = (
    "A visible pose",
    "A clear view",
    "A steady position",
    "A still moment",
    "A framed scene",
    "A visual detail",
    "A separate frame",
)


def _next_neutral_montage_caption(previous_captions):
    """Choose a complete, non-repeating neutral fallback without inventing motion."""
    for candidate in _NEUTRAL_MONTAGE_CAPTIONS:
        if not any(
            _captions_are_too_similar(candidate, previous)
            for previous in previous_captions
            if previous
        ):
            return candidate
    return "Visible moment"



_CAPTION_INCOMPLETE_BODY_PART_TAIL = re.compile(
    r"\b(?:and|with)\s+(?:the\s+)?"
    r"(?:arms|hands|legs|feet|knees|elbows|shoulders|fingers|toes)\s*$",
    re.IGNORECASE,
)


def _is_complete_montage_caption(value):
    """Reject empty, truncated, or obviously unfinished caption fragments."""
    caption = _clean_montage_caption(value, limit=48)
    words = caption.split()
    if not caption or len(words) < 2 or len(words) > 8:
        return False
    if words[0].casefold().strip(".,!?;:") in _CAPTION_DANGLING_STARTS:
        return False
    if words[-1].casefold().strip(".,!?;:") in _CAPTION_DANGLING_ENDINGS:
        return False
    # Catches a known incomplete construction such as
    # "Standing with one leg extended forward and arms".
    if _CAPTION_INCOMPLETE_BODY_PART_TAIL.search(caption):
        return False
    return True


def _validate_final_montage_captions(segments):
    """Fail closed before rendering if any final caption is invalid or repeated."""
    captions = [str(segment.get("caption") or "").strip() for segment in segments]
    for index, caption in enumerate(captions, start=1):
        if not _is_complete_montage_caption(caption):
            raise ValueError(
                f"Montage caption validation failed for segment {index}: "
                "caption is empty, incomplete, or outside the allowed length."
            )
        for previous_index, previous in enumerate(captions[:index - 1], start=1):
            if _captions_are_too_similar(caption, previous):
                raise ValueError(
                    f"Montage caption validation failed for segments "
                    f"{previous_index} and {index}: duplicate or similar captions."
                )
    return segments


def _build_caption_retry_instruction(previous_captions, rejected_candidates, rejection_reason):
    """Give caption retry a concrete distinct-focus target without relaxing validation."""
    return (
        "\\nThe previous caption attempt was rejected. "
        f"Reason: {rejection_reason or 'invalid or too similar'}. "
        f"Earlier accepted captions: {json.dumps(previous_captions)}. "
        f"Rejected candidates for this segment: {json.dumps(rejected_candidates)}. "
        "Do not merely reorder or paraphrase these phrases. Reinspect the supplied "
        "original frames and choose a different clearly visible pose, body position, "
        "or supported action as the visual focus. Use a complete natural English "
        "caption of 2 to 8 words and at most 48 characters. Prefer a simple standalone pose phrase, such as 'Standing side pose'. Avoid clauses joined by 'and' or 'with' that leave a body part or action unfinished. Do not infer movement "
        "from a still frame or add unsupported details. If the frames do not support "
        "a genuinely distinct caption, return an empty string."
    )



def _caption_rate_limit_retry_delay(error, attempt, max_delay=12.0):
    """Return a bounded wait for HTTP 429, or None for other failures."""
    if getattr(error, "status_code", None) != 429:
        return None
    response = getattr(error, "response", None)
    headers = getattr(response, "headers", {}) or {}
    retry_after = headers.get("retry-after") or headers.get("Retry-After")
    try:
        delay = float(retry_after)
    except (TypeError, ValueError):
        delay = min(2.0 ** max(0, int(attempt)), max_delay)
    return max(0.0, min(delay, max_delay))


def _generate_distinct_montage_captions(segments, frames, client, model=MODEL):
    """Generate one frame-grounded caption per segment and enforce uniqueness."""
    result = [dict(segment) for segment in segments]
    previous_captions = []

    for segment_index, segment in enumerate(result):
        segment_number = segment_index + 1
        start, end = float(segment["start"]), float(segment["end"])
        evidence_frames = [
            (path, timestamp) for path, timestamp in frames
            if start <= float(timestamp) <= end
        ]
        caption = ""
        rejected_candidates = []
        attempt_diagnostics = []

        if evidence_frames:
            prompt = (
                "Write exactly ONE short, complete on-screen caption for this "
                "montage segment. Inspect every attached original source frame "
                "whose timestamp falls inside this segment, in chronological order. "
                "PRIORITY: describe the creator's clearly visible body position, "
                "pose, or specific action. Do not default to clothing, appearance, "
                "the room, the pole, or generic camera descriptions when a distinct "
                "pose is visible. Name a movement only when the sequence of attached "
                "frames inside this segment clearly demonstrates that movement; "
                "never infer motion from one still frame. If movement is uncertain, "
                "describe the visible pose in a neutral but specific complete phrase "
                "(for example, 'Seated floor pose' or 'Standing side pose'). "
                "Do not invent a person, appearance, clothing, action, object, or "
                "scene. Use natural English, 2 to 8 words, at most 48 characters. "
                "The caption must be a grammatically complete standalone phrase, "
                "not an unfinished clause or awkward fragment. Give it a distinct "
                "visual focus from every earlier caption; do not repeat or paraphrase "
                "them. If no distinct detail is supported by the frames, return an "
                "empty string rather than a generic slogan such as 'A clear view' "
                "or 'A visible pose'. Return the caption only, without quotes, "
                "labels, or explanation.\n"
                f"Earlier captions to avoid: {json.dumps(previous_captions)}\n"
                f"Segment: {start:.2f} to {end:.2f} seconds.\n"
                f"Evidence frame timestamps: {[round(float(ts), 2) for _, ts in evidence_frames]}."
            )
            for attempt in range(3):
                try:
                    response = client.responses.create(
                        model=model,
                        input=_build_frame_grounded_input(prompt, evidence_frames),
                    )
                    raw_candidate = str(getattr(response, "output_text", "") or "").strip()
                    candidate = _clean_montage_caption(raw_candidate, limit=48)
                    rejection_reason = ""
                except Exception as exc:
                    raw_candidate = ""
                    candidate = ""
                    rejection_reason = f"model_error:{type(exc).__name__}"
                    rate_limit_delay = _caption_rate_limit_retry_delay(exc, attempt)
                    if rate_limit_delay is not None and attempt < 2:
                        logger.warning(
                            "montage_caption_rate_limit segment=%s attempt=%s "
                            "retry_after_seconds=%.1f; delaying next API attempt",
                            segment_number, attempt + 1, rate_limit_delay,
                        )
                        time.sleep(rate_limit_delay)
                    elif rate_limit_delay is not None:
                        logger.warning(
                            "montage_caption_rate_limit segment=%s attempts_exhausted=true; "
                            "leaving caption empty rather than issuing more paid requests",
                            segment_number,
                        )

                if not rejection_reason and not candidate:
                    rejection_reason = "empty_or_invalid_caption"
                elif candidate and not _is_complete_montage_caption(candidate):
                    rejection_reason = "incomplete_caption"
                    rejected_candidates.append(candidate)
                elif candidate and any(
                    _captions_are_too_similar(candidate, previous)
                    for previous in previous_captions
                ):
                    rejection_reason = "duplicate_or_semantically_similar"
                    rejected_candidates.append(candidate)
                elif candidate:
                    caption = candidate

                diagnostic = {
                    "attempt": attempt + 1,
                    "raw": raw_candidate[:160],
                    "cleaned": candidate[:160],
                    "normalized": _normalize_caption_diagnostic(candidate),
                    "accepted": bool(caption),
                    "rejection_rule": rejection_reason or None,
                }
                attempt_diagnostics.append(diagnostic)
                logger.warning(
                    "montage_caption_attempt segment=%s start=%.2f end=%.2f "
                    "attempt=%s evidence_timestamps=%s raw=%r cleaned=%r "
                    "normalized=%r accepted=%s rejection_rule=%s",
                    segment_number,
                    start,
                    end,
                    attempt + 1,
                    [round(float(ts), 2) for _, ts in evidence_frames],
                    raw_candidate[:160],
                    candidate[:160],
                    diagnostic["normalized"],
                    bool(caption),
                    rejection_reason or None,
                )
                if caption:
                    break

                prompt += _build_caption_retry_instruction(
                    previous_captions, rejected_candidates, rejection_reason
                )

        logger.warning(
            "montage_caption_segment_summary segment=%s start=%.2f end=%.2f "
            "accepted=%s final_caption=%r final_normalized=%r attempts=%s",
            segment_number,
            start,
            end,
            bool(caption),
            caption[:160],
            _normalize_caption_diagnostic(caption),
            json.dumps(attempt_diagnostics, ensure_ascii=False),
        )
        if not caption:
            logger.warning(
                "montage_caption segment=%s start=%.2f end=%.2f "
                "accepted=false fallback=empty_caption reason=no_valid_distinct_caption",
                segment_number,
                start,
                end,
            )

        segment["caption"] = caption
        if caption:
            previous_captions.append(caption)

    return result


FRAME_GROUNDING_GUIDANCE = (
    "FRAME-GROUNDED EVIDENCE: inspect the attached original images yourself; do not rely only on the written analysis. Every selected segment's visual_signature and caption must be supported by an attached source frame whose timestamp lies inside that segment. Do not infer movement between still frames. Never invent or substitute a person, appearance, clothing, pose, action, object, camera angle, or scene. If evidence is ambiguous, omit the detail or leave the caption empty. "
)

SHOT_DIVERSITY_GUIDANCE = (
    "SHOT-SCALE AND POSE DIVERSITY: inspect the full set of sampled frames before choosing moments. "
    "For each visual_signature, explicitly describe the visible body position or pose AND the camera framing/shot scale "
    "(wide or full-body, medium, close-up, or detail) whenever that information is visible. "
    "For a montage with three or more moments, prioritize a genuine mix of shot scales when the source contains them; "
    "do not select several moments with the same framing and nearly unchanged pose. "
    "If the original video uses one fixed camera scale, do not invent reframing: choose the most different clearly visible "
    "body positions or actions instead, and accept that shot-scale variety is unavailable. "
    "Lighting changes, tiny crop shifts, clothing details, and timestamp differences alone never count as a distinct shot. "
    "Compare every candidate against every other candidate and keep the strongest varied set, not merely the first acceptable timestamps. "
    "CAPTION DIVERSITY: each caption must identify a different visible detail or action and belong only to its own segment. "
    "Do not reuse a caption, its key phrase, or a generic slogan across segments. If a specific action or movement "
    "is uncertain, use a neutral, complete phrase about the visible pose or framing instead of guessing. Never add "
    "captions to compensate for a visually repetitive selection. CAPTION COMPLETENESS: every caption must be a "
    "complete standalone phrase with natural grammar. "
    "Never end with an unfinished conjunction, preposition, or clause (such as 'and', 'with', 'from', or 'while'). "
    "If a complete phrase cannot fit the 30-character limit, shorten it at a natural phrase boundary or leave it empty. "
)

_VISUAL_GENERIC_WORDS = {
    "person", "people", "woman", "man", "subject", "creator",
    "outfit", "clothing", "wear", "wearing", "dress", "look",
    "video", "frame", "shot", "scene", "background", "camera",
    "visible", "appears", "shown", "image", "still",
}


def _visual_signature_content_words(value):
    """Keep discriminative pose, framing, action, and object terms."""
    return {
        word for word in _caption_content_words(value)
        if word not in _VISUAL_GENERIC_WORDS
    }


def _visual_signatures_are_similar(first, second):
    """Conservatively reject moments whose distinctive visual evidence repeats."""
    first_words = _visual_signature_content_words(first)
    second_words = _visual_signature_content_words(second)
    # If the model supplied no useful distinguishing evidence, do not treat
    # the moments as safely diverse.
    if not first_words or not second_words:
        return True
    overlap = len(first_words & second_words) / len(first_words | second_words)
    containment = len(first_words & second_words) / min(len(first_words), len(second_words))
    return overlap >= 0.50 or containment >= 0.80


def _edit_plan_result(status, segments, duration, target_min_duration=None,
                       maximum_duration=None, minimum_segments=None,
                       minimum_timeline_span=0.55, failure_reason="",
                       rejected_candidate_counts=None, proposed_moments=0,
                       rejected_candidate_details=None):
    """Return stable status and measurable selection/rejection diagnostics."""
    selected = sum(item["end"] - item["start"] for item in segments)
    midpoints = [(item["start"] + item["end"]) / 2 for item in segments]
    timeline_span = midpoints[-1] - midpoints[0] if len(midpoints) > 1 else 0.0
    required_segments = minimum_segments if minimum_segments is not None else (5 if duration >= 20 else 2)
    required_duration = target_min_duration if target_min_duration is not None else 0.0
    if not failure_reason and status == "too_few_moments":
        failure_reason = f"Only {len(segments)} of {required_segments} distinct moments passed validation."
    return {
        "status": status,
        "segments": segments if status == "ready" else [],
        "validated_segments": segments,
        "diagnostics": {
            "source_duration_seconds": round(duration, 2),
            "selected_duration_seconds": round(selected, 2),
            "coverage_percent": round(selected / duration * 100, 1) if duration > 0 else 0.0,
            "required_duration_seconds": round(required_duration, 2),
            "maximum_duration_seconds": round(maximum_duration, 2) if maximum_duration is not None else None,
            "accepted_moments": len(segments),
            "required_moments": required_segments,
            "proposed_moments": proposed_moments,
            "rejected_candidate_counts": rejected_candidate_counts or {},
            "rejected_candidate_details": rejected_candidate_details or {},
            "timeline_span_seconds": round(timeline_span, 2),
            "required_timeline_span_seconds": round(duration * minimum_timeline_span, 2),
            "failure_reason": failure_reason,
        },
    }


EDIT_PLAN_JSON_CONTRACT = (
    'STRICT OUTPUT SCHEMA: Return JSON only, with a top-level object containing '
    'a segments array. Every segment MUST use numeric start and end keys exactly; '
    'do not use start_time, end_time, timestamps, or alternate key names. '
    'Each segment may also contain caption and visual_signature strings. '
    'Example: {"segments":[{"start":1.25,"end":3.50,"caption":"Standing side pose",'
    '"visual_signature":"Frame-grounded pose"}]}. '
    'Never infer or substitute timestamps; use only supplied sampled-frame evidence.'
)


def _append_edit_plan_json_contract(prompt):
    """Repeat the exact plan schema in every plan retry/completion request."""
    return f"{prompt}\n\n{EDIT_PLAN_JSON_CONTRACT}"


def _validate_edit_plan(
    plan_text, sampled_times, duration, target_min_duration=None,
    maximum_duration=None, minimum_segments=None, minimum_timeline_span=0.55,
    transition_duration=0.0, require_visual_signatures=False,
):
    """Validate AI plan, accounting for overlap consumed by crossfades."""
    raw_plan = str(plan_text or "")
    logger.warning("montage_ai_plan_raw_preview length=%s preview=%r",
                   len(raw_plan), raw_plan[:1200])
    try:
        cleaned = re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$", "", raw_plan.strip(), flags=re.I)
        payload = json.loads(cleaned)
    except (AttributeError, TypeError, json.JSONDecodeError):
        return _edit_plan_result(
            "invalid_ai_response", [], duration, target_min_duration,
            maximum_duration, minimum_segments, minimum_timeline_span,
            failure_reason="AI response was not valid JSON.",
        )

    proposed = payload.get("segments") if isinstance(payload, dict) else None
    if not isinstance(proposed, list):
        return _edit_plan_result(
            "invalid_ai_response", [], duration, target_min_duration,
            maximum_duration, minimum_segments, minimum_timeline_span,
            failure_reason="AI response did not contain a segments list.",
        )

    minimum = 3.0 if duration >= 20 else 1.5
    required = minimum_segments if minimum_segments is not None else (5 if duration >= 20 else 2)
    accepted = []
    signatures = []
    rejected = {}
    rejected_details = {}

    def reject(reason, detail=None):
        rejected[reason] = rejected.get(reason, 0) + 1
        if detail:
            rejected_details[detail] = rejected_details.get(detail, 0) + 1

    # AI may return otherwise valid moments in arbitrary JSON order. Normalize
    # their source-time order before overlap checks; comparing a later clip to
    # an earlier clip in the response must not falsely reject it as overlapping.
    def _proposal_start(item):
        if not isinstance(item, dict):
            return float("inf")
        try:
            return float(item.get("start"))
        except (TypeError, ValueError):
            return float("inf")

    considered = sorted(proposed, key=_proposal_start)[:7]
    for item in considered:
        if not isinstance(item, dict):
            reject("not_an_object")
            continue
        timestamp_values = {}
        timestamp_errors = []
        for key in ("start", "end"):
            if key not in item:
                timestamp_errors.append("missing_key")
                timestamp_values[key] = {"present": False, "type": None}
                continue
            value = item[key]
            value_type = type(value).__name__
            timestamp_values[key] = {"present": True, "type": value_type}
            if value is None:
                timestamp_errors.append("null_value")
            elif isinstance(value, bool) or not isinstance(value, (int, float)):
                timestamp_errors.append("invalid_type")
            elif not math.isfinite(value):
                timestamp_errors.append("invalid_number")
        logger.warning(
            "montage_ai_timestamp_fields proposal=%s fields=%s errors=%s",
            len(accepted) + sum(rejected.values()) + 1,
            json.dumps(timestamp_values, sort_keys=True),
            sorted(set(timestamp_errors)),
        )
        if timestamp_errors:
            for reason in sorted(set(timestamp_errors)):
                reject(reason)
            continue
        start, end = item["start"], item["end"]
        if not (math.isfinite(start) and math.isfinite(end)):
            reject("invalid_number")
            continue
        start, end = float(start), float(end)
        if start < 0 or end > duration:
            reject("out_of_bounds", "source_bounds_violation")
            continue
        if not start < end:
            reject("invalid_number", "invalid_timestamp_order")
            continue
        segment_duration = end - start
        if segment_duration < minimum:
            reject("outside_source_or_invalid_duration", "segment_too_short")
            continue
        if segment_duration > 5.0:
            reject("outside_source_or_invalid_duration", "segment_too_long")
            continue
        if not any(start <= stamp <= end for stamp in sampled_times):
            reject("no_sampled_frame_inside_segment")
            continue
        if accepted and start < accepted[-1]["end"]:
            reject("overlaps_previous_segment")
            continue

        signature = re.sub(r"[\r\n]+", " ", str(item.get("visual_signature", ""))).strip()[:100]
        if (require_visual_signatures or duration < 20) and not signature:
            reject("missing_visual_signature")
            continue
        if duration >= 20 and signature and any(
            _visual_signatures_are_similar(signature, prior)
            for prior in signatures if prior
        ):
            reject("duplicate_visual_signature")
            continue
        caption = _clean_montage_caption(item.get("caption", ""))
        if caption and any(_captions_are_too_similar(caption, x["caption"]) for x in accepted if x["caption"]):
            caption = ""
        accepted.append({
            "start": round(start, 3), "end": round(end, 3),
            "caption": caption, "visual_signature": signature,
        })
        signatures.append(signature)

    if not accepted:
        summary = ", ".join(f"{key}: {value}" for key, value in sorted(rejected.items())) or "no candidate segments supplied"
        return _edit_plan_result(
            "invalid_ai_response", [], duration, target_min_duration,
            maximum_duration, required, minimum_timeline_span,
            failure_reason=f"All {len(considered)} proposed moments were rejected ({summary}).",
            rejected_candidate_counts=rejected, proposed_moments=len(proposed),
            rejected_candidate_details=rejected_details,
        )

    if len(accepted) < required:
        summary = ", ".join(f"{key}: {value}" for key, value in sorted(rejected.items()))
        reason = f"Only {len(accepted)} of {required} distinct moments passed validation."
        if summary:
            reason += f" Rejected candidates: {summary}."
        return _edit_plan_result(
            "too_few_moments", accepted, duration, target_min_duration,
            maximum_duration, required, minimum_timeline_span,
            failure_reason=reason, rejected_candidate_counts=rejected,
            proposed_moments=len(proposed),
            rejected_candidate_details=rejected_details,
        )

    if duration < 20:
        for index, signature in enumerate(signatures):
            if any(_visual_signatures_are_similar(signature, prior) for prior in signatures[:index]):
                return _edit_plan_result("repetitive_visual_moments", accepted, duration, target_min_duration, maximum_duration, required, minimum_timeline_span)

    total = sum(x["end"] - x["start"] for x in accepted)
    transition_overlap = max(0, len(accepted) - 1) * max(0.0, transition_duration)
    required_selected_duration = (
        target_min_duration + transition_overlap
        if target_min_duration is not None else None
    )
    maximum_selected_duration = (
        maximum_duration + transition_overlap
        if maximum_duration is not None else None
    )
    if required_selected_duration is not None and total + 1e-6 < required_selected_duration:
        return _edit_plan_result(
            "insufficient_duration", accepted, duration,
            required_selected_duration, maximum_selected_duration, required,
            minimum_timeline_span,
            failure_reason=(
                f"Validated moments total {total:.2f}s, below the required "
                f"{required_selected_duration:.2f}s. No footage was repeated."
            ),
            rejected_candidate_counts=rejected,
            proposed_moments=len(proposed),
            rejected_candidate_details=rejected_details,
        )
    if maximum_selected_duration is not None and total > maximum_selected_duration + 1e-6:
        return _edit_plan_result(
            "duration_out_of_range", accepted, duration,
            required_selected_duration, maximum_selected_duration, required,
            minimum_timeline_span,
            failure_reason=(
                f"Validated moments total {total:.2f}s, above the allowed "
                f"{maximum_selected_duration:.2f}s."
            ),
            rejected_candidate_counts=rejected,
            proposed_moments=len(proposed),
            rejected_candidate_details=rejected_details,
        )

    midpoints = [(x["start"] + x["end"]) / 2 for x in accepted]
    actual_timeline_span = midpoints[-1] - midpoints[0] if len(midpoints) > 1 else 0.0
    required_timeline_span_seconds = duration * minimum_timeline_span
    if target_min_duration is not None and actual_timeline_span < required_timeline_span_seconds:
        return _edit_plan_result(
            "insufficient_timeline_span", accepted, duration,
            target_min_duration, maximum_duration, required,
            minimum_timeline_span,
            failure_reason=(
                f"Selected moment midpoints span {actual_timeline_span:.2f}s, "
                f"below the required {required_timeline_span_seconds:.2f}s."
            ),
            rejected_candidate_counts=rejected,
            proposed_moments=len(proposed),
            rejected_candidate_details=rejected_details,
        )

    for item in accepted:
        item.pop("visual_signature", None)
    return _edit_plan_result("ready", accepted, duration, target_min_duration, maximum_duration, required, minimum_timeline_span)


def _expand_short_source_segments(plan_text, sampled_times, duration,
                                  target_min_duration, maximum_duration):
    """Expand 2+ distinct anchored moments into adjacent unused source footage.

    Each original interval remains fully inside its repaired interval. Expansion
    is limited to the source edges and midpoint partitions between neighboring
    intervals, which prevents overlap and repeated footage for any segment count.
    """
    try:
        cleaned = re.sub(r"^\x60\x60\x60(?:json)?\s*|\s*\x60\x60\x60$", "", plan_text.strip(), flags=re.I)
        payload = json.loads(cleaned)
    except (AttributeError, TypeError, json.JSONDecodeError):
        return None

    proposed = payload.get("segments") if isinstance(payload, dict) else None
    if not isinstance(proposed, list) or not 2 <= len(proposed) <= 7:
        return None

    segments = []
    for item in proposed:
        if not isinstance(item, dict):
            return None
        try:
            start, end = float(item["start"]), float(item["end"])
        except (KeyError, TypeError, ValueError):
            return None
        if not (0 <= start < end <= duration and 1.5 <= end - start <= 5.0):
            return None
        if not any(start <= stamp <= end for stamp in sampled_times):
            return None
        signature = re.sub(r"[\r\n]+", " ", str(item.get("visual_signature", ""))).strip()[:100]
        if not signature:
            return None
        caption = _clean_montage_caption(item.get("caption", ""))
        segments.append({
            "start": start, "end": end,
            "caption": caption, "visual_signature": signature,
        })

    segments.sort(key=lambda item: item["start"])
    for index, item in enumerate(segments):
        if index and segments[index - 1]["end"] > item["start"]:
            return None
        if any(
            _visual_signatures_are_similar(item["visual_signature"], prior["visual_signature"])
            for prior in segments[:index]
        ):
            return None

    selected = sum(item["end"] - item["start"] for item in segments)
    transition_overlap = 0.20 * max(0, len(segments) - 1)
    selected_target_min = target_min_duration + transition_overlap
    selected_target_max = maximum_duration + transition_overlap
    if selected + 1e-6 >= selected_target_min:
        return json.dumps({"segments": segments})
    if selected_target_min > selected_target_max + 1e-6:
        return None

    # Split every unused gap at its midpoint. Each source interval can grow
    # only inside its own partition, so expansions can never collide.
    bounds = []
    for index, item in enumerate(segments):
        lower = 0.0 if index == 0 else (
            segments[index - 1]["end"] + item["start"]
        ) / 2.0
        upper = duration if index == len(segments) - 1 else (
            item["end"] + segments[index + 1]["start"]
        ) / 2.0
        bounds.append((lower, upper))

    capacities = []
    for item, (lower, upper) in zip(segments, bounds):
        current = item["end"] - item["start"]
        capacities.append(max(0.0, min(5.0 - current, item["start"] - lower + upper - item["end"])))

    deficit = selected_target_min - selected
    additions = [0.0] * len(segments)
    active = {i for i, capacity in enumerate(capacities) if capacity > 1e-6}
    while deficit > 1e-6 and active:
        share = deficit / len(active)
        progressed = 0.0
        for index in list(active):
            remaining_capacity = capacities[index] - additions[index]
            amount = min(share, remaining_capacity)
            additions[index] += amount
            progressed += amount
            if capacities[index] - additions[index] <= 1e-6:
                active.remove(index)
        deficit -= progressed
        if progressed <= 1e-9:
            break

    if deficit > 1e-4:
        return None

    expanded = []
    for item, (lower, upper), addition in zip(segments, bounds, additions):
        start, end = item["start"], item["end"]
        remaining = addition
        left = min(remaining / 2.0, start - lower)
        start -= left
        remaining -= left
        right = min(remaining, upper - end)
        end += right
        remaining -= right
        if remaining > 1e-5:
            extra_left = min(remaining, start - lower)
            start -= extra_left
            remaining -= extra_left
        if remaining > 1e-5:
            return None
        expanded.append({
            # Round outward to milliseconds so quantization cannot reduce
            # selected coverage below the required minimum.
            "start": math.floor(start * 1000) / 1000,
            "end": math.ceil(end * 1000) / 1000,
            "caption": item["caption"],
            "visual_signature": item["visual_signature"],
        })

    expanded.sort(key=lambda item: item["start"])
    if any(expanded[i - 1]["end"] > expanded[i]["start"] + 1e-6 for i in range(1, len(expanded))):
        return None
    repaired_duration = sum(item["end"] - item["start"] for item in expanded)
    if repaired_duration + 1e-3 < selected_target_min or repaired_duration > selected_target_max + 1e-3:
        return None

    return json.dumps({"segments": expanded})

def _combine_short_source_anchor(anchor, candidate_text, sampled_times, duration):
    """Combine one validated moment with one separately proposed distinct anchor."""
    try:
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", candidate_text.strip(), flags=re.I)
        payload = json.loads(cleaned)
    except (AttributeError, TypeError, json.JSONDecodeError):
        return None

    proposed = payload.get("segments") if isinstance(payload, dict) else None
    if not isinstance(proposed, list) or len(proposed) != 1:
        return None
    item = proposed[0]
    if not isinstance(anchor, dict) or not isinstance(item, dict):
        return None
    try:
        start, end = float(item["start"]), float(item["end"])
        anchor_start, anchor_end = float(anchor["start"]), float(anchor["end"])
    except (KeyError, TypeError, ValueError):
        return None
    if not (0 <= start < end <= duration and 1.5 <= end - start <= 5.0):
        return None
    if not any(start <= stamp <= end for stamp in sampled_times):
        return None
    signature = re.sub(r"[\r\n]+", " ", str(item.get("visual_signature", ""))).strip()[:100]
    anchor_signature = re.sub(
        r"[\r\n]+", " ", str(anchor.get("visual_signature", ""))
    ).strip()[:100]
    if not signature or not anchor_signature:
        return None
    if _visual_signatures_are_similar(signature, anchor_signature):
        return None
    if start < anchor_end and anchor_start < end:
        return None

    caption = _clean_montage_caption(item.get("caption", ""))
    combined = [
        {
            "start": round(anchor_start, 3),
            "end": round(anchor_end, 3),
            "caption": _clean_montage_caption(anchor.get("caption", "")),
            "visual_signature": anchor_signature,
        },
        {
            "start": round(start, 3),
            "end": round(end, 3),
            "caption": caption,
            "visual_signature": signature,
        },
    ]
    combined.sort(key=lambda segment: segment["start"])
    return json.dumps({"segments": combined})


def _combine_long_source_moment_completion(existing_segments, candidate_text,
                                           sampled_times, duration,
                                           preferred_sampled_times=None, diagnostics=None):
    """Add one verified moment; optionally record a concise rejection reason."""
    def reject(reason):
        if diagnostics is not None:
            diagnostics.append(reason)
        return None
    try:
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", candidate_text.strip(), flags=re.I)
        payload = json.loads(cleaned)
    except (AttributeError, TypeError, json.JSONDecodeError):
        return reject("invalid_json")

    proposed = payload.get("segments") if isinstance(payload, dict) else None
    if not isinstance(proposed, list) or len(proposed) != 1:
        return reject("expected_one_candidate")
    candidate = proposed[0]
    if not isinstance(candidate, dict) or not 1 <= len(existing_segments) <= 6:
        return reject("invalid_candidate_or_anchor_count")

    anchors = []
    for item in existing_segments:
        try:
            start, end = float(item["start"]), float(item["end"])
        except (KeyError, TypeError, ValueError):
            return reject("existing_anchor_missing_or_invalid_time")
        signature = re.sub(r"[\r\n]+", " ", str(item.get("visual_signature", ""))).strip()[:100]
        if not (0 <= start < end <= duration and 3.0 <= end - start <= 5.0):
            return reject("existing_anchor_duration_or_bounds")
        if not any(start <= stamp <= end for stamp in sampled_times) or not signature:
            return reject("existing_anchor_not_frame_grounded")
        anchors.append({
            "start": start, "end": end,
            "caption": str(item.get("caption", ""))[:30],
            "visual_signature": signature,
        })

    anchors.sort(key=lambda item: item["start"])
    for index, item in enumerate(anchors):
        if index and anchors[index - 1]["end"] > item["start"]:
            return reject("existing_anchors_overlap")
        if any(
            _visual_signatures_are_similar(item["visual_signature"], prior["visual_signature"])
            for prior in anchors[:index]
        ):
            return reject("existing_anchors_visually_similar")

    try:
        start, end = float(candidate["start"]), float(candidate["end"])
    except (KeyError, TypeError, ValueError):
        return reject("candidate_missing_or_invalid_time")
    signature = re.sub(
        r"[\r\n]+", " ", str(candidate.get("visual_signature", ""))
    ).strip()[:100]
    if not (0 <= start < end <= duration and 3.0 <= end - start <= 5.0):
        return reject("candidate_duration_or_bounds")
    if not any(start <= stamp <= end for stamp in sampled_times) or not signature:
        return reject("candidate_not_frame_grounded")
    preferred = [float(value) for value in (preferred_sampled_times or [])]
    if preferred and not any(start <= stamp <= end for stamp in preferred):
        return reject("candidate_misses_preferred_frames")
    if any(start < item["end"] and item["start"] < end for item in anchors):
        return reject("candidate_overlaps_existing_moment")
    if any(
        _visual_signatures_are_similar(signature, item["visual_signature"])
        for item in anchors
    ):
        return reject("candidate_visual_signature_too_similar")

    caption = re.sub(r"[\r\n]+", " ", str(candidate.get("caption", ""))).strip()[:30]
    if caption and any(_captions_are_too_similar(caption, item["caption"]) for item in anchors if item["caption"]):
        caption = ""
    anchors.append({
        "start": round(start, 3), "end": round(end, 3),
        "caption": caption, "visual_signature": signature,
    })
    anchors.sort(key=lambda item: item["start"])
    return json.dumps({"segments": anchors})



def _complete_long_source_moment_anchors(
    existing_segments, candidate_provider, sampled_times, duration,
    required_segments=5, attempts_per_moment=3,
    preferred_sampled_times=None,
):
    """Complete a partial long-source plan, retrying rejected candidates safely.

    candidate_provider receives the current validated anchors and the raw
    rejected proposals for this missing slot. Only candidates accepted by
    _combine_long_source_moment_completion are added; failure never pads footage.
    """
    anchors = list(existing_segments)
    attempts = 0
    while len(anchors) < required_segments:
        rejected_candidates = []
        accepted = False
        for _ in range(max(1, attempts_per_moment)):
            candidate_text = candidate_provider(
                list(anchors), list(rejected_candidates), len(anchors) + 1
            )
            attempts += 1
            candidate_diagnostics = []
            candidate_summary = {
                "attempt": attempts,
                "slot": len(anchors) + 1,
                "proposal": "unparsed",
            }
            try:
                candidate_payload = json.loads(re.sub(
                    r"^```(?:json)?\\s*|\\s*```$", "",
                    candidate_text.strip(), flags=re.I,
                ))
                candidate_list = candidate_payload.get("segments") if isinstance(candidate_payload, dict) else None
                if isinstance(candidate_list, list) and candidate_list:
                    candidate = candidate_list[0]
                    if isinstance(candidate, dict):
                        candidate_summary["proposal"] = {
                            "start": candidate.get("start"),
                            "end": candidate.get("end"),
                            "visual_signature": str(candidate.get("visual_signature", ""))[:160],
                            "caption": str(candidate.get("caption", ""))[:80],
                        }
                    else:
                        candidate_summary["proposal"] = "not_an_object"
                elif isinstance(candidate_list, list):
                    candidate_summary["proposal"] = "empty_segments"
                else:
                    candidate_summary["proposal"] = "missing_segments_list"
            except (AttributeError, TypeError, json.JSONDecodeError):
                candidate_summary["proposal"] = "invalid_json"

            completed_plan = _combine_long_source_moment_completion(
                anchors, candidate_text, sampled_times, duration,
                preferred_sampled_times=preferred_sampled_times,
                diagnostics=candidate_diagnostics,
            )
            if completed_plan:
                candidate_summary["result"] = "accepted"
                logger.warning("montage_completion_candidate %s", json.dumps(candidate_summary, sort_keys=True))
                anchors = json.loads(completed_plan)["segments"]
                accepted = True
                break
            candidate_summary["result"] = "rejected"
            candidate_summary["rejection_reason"] = (
                candidate_diagnostics[-1] if candidate_diagnostics
                else "rejected_without_reason"
            )
            logger.warning("montage_completion_candidate %s", json.dumps(candidate_summary, sort_keys=True))
            if isinstance(candidate_text, str):
                rejected_candidates.append(candidate_text[:3000])
            else:
                rejected_candidates.append(repr(candidate_text)[:3000])
        if not accepted:
            break
    return anchors, attempts


def _parse_edit_plan(
    plan_text, sampled_times, duration, target_min_duration=None,
    maximum_duration=None, minimum_segments=None, minimum_timeline_span=0.55,
):
    """Compatibility wrapper returning only validated segments."""
    return _validate_edit_plan(
        plan_text, sampled_times, duration, target_min_duration,
        maximum_duration, minimum_segments, minimum_timeline_span,
    )["segments"]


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
            "sequence between two frames. Do not infer identity, age, gender, "
            "or personal characteristics. Do not invent or substitute a different "
            "person. Describe clothing, hair, or appearance only when unmistakably "
            "visible; otherwise explicitly say 'not clear from the sampled frames'. "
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
        target_min = min(15.0, duration * 0.60) if duration >= 20 else duration * 0.60
        target_max = min(25.0, duration * 0.80) if duration >= 20 else duration * 0.70
        min_segment = 2.5 if duration >= 20 else 1.5
        required_segments = 5 if duration >= 20 else 2
        required_timeline_span = 0.55 if duration >= 20 else 0.35
        # For short sources, explicitly distribute the minimum coverage across
        # the required moments so a two-moment plan cannot pass the prompt with
        # two individually short clips whose combined duration is insufficient.
        short_source_min_segment = max(
            min_segment,
            (target_min + 0.20 * (required_segments - 1)) / required_segments,
        )
        plan_prompt = (
            "Create a conservative TikTok montage plan using ONLY the supplied "
            "sampled timestamps and visual report. "
            + FRAME_GROUNDING_GUIDANCE
            + SHOT_DIVERSITY_GUIDANCE
            + "Return valid JSON only with this shape: {\"segments\":[{\"start\":number,"
            "\"end\":number,\"caption\":string,\"visual_signature\":string}]}. For a source this long, "
            f"aim for a FINAL rendered duration of {target_min:.1f} to "
            f"{target_max:.1f} seconds. The selected source intervals must include "
            "an additional 0.20 seconds for each crossfade (number of moments minus one), "
            "because transitions shorten the final render. Choose 5 to 7 strong, visually distinct "
            "moments when the source is at least 20 seconds; otherwise choose "
            "at least 2 genuinely distinct moments and use 60 to 70 percent of "
            "the useful source footage when the visual evidence supports it. "
            f"For a short source, each of the required 2 moments must be at least "
            f"{short_source_min_segment:.2f} seconds. Treat {target_min:.2f}–"
            f"{target_max:.2f} seconds as the FINAL rendered range, not the raw "
            "sum of selected intervals: add 0.20 seconds of source footage for "
            "each crossfade (moments minus one). Keep the final render within "
            "the requested range after those overlaps are subtracted. "
            f"Each segment must be {max(min_segment, 3.0) if duration >= 20 else min_segment:.2f} "
            "to 5.0 seconds long, "
            "contain at least one supplied sampled timestamp, and stay within "
            "the source duration. Keep segments chronological, non-overlapping, "
            "and visually distinct; distribute selected moments across the full source "
            "timeline rather than clustering near the beginning. Compare each proposed "
            "moment with all sampled frames, not only its neighboring timestamp. A moment "
            "is distinct only when sampled evidence shows a meaningful change in pose, "
            "body position, camera framing, or setting. A different timestamp, lighting "
            "variation, or clothing detail alone does not make a new moment. Prefer a "
            "different shot scale or clearly different pose when the source supports it. "
            "The first and last "
            "selected moment midpoints must span at least 55% of the source duration. "
            "Use at least five different sampled time regions for a source of 20 seconds "
            "or longer. Prefer changes "
            "in body position, camera framing, or scene only when clearly "
            "visible in the sampled frames. Do not select multiple timestamps "
            "from what appears to be the same unchanged pose, shot framing, or scene. "
            "A new timestamp alone is not visual diversity. Compare candidates against "
            "all 24 sampled frames. Do not invent "
            "movement between still frames. "
            "Include a visual_signature for each segment: a concise description of visible pose, framing, or object detail at the sampled timestamp. "
            "Write one natural, concise, complete standalone on-screen phrase per "
            "distinct scene, based only on visible details nearest its midpoint. "
            "Use natural English and correct grammar; 2 to 5 words, maximum 30 "
            "characters. Never end a caption with a dangling conjunction or "
            "preposition (for example: 'and', 'with', 'from', or 'while'). "
            "Avoid sentence fragments, awkward gerunds, and unfinished clauses. "
            "Give every caption a different semantic focus: do not reuse "
            "the same action, pose, body-position, or scene concept with "
            "different wording. Do not repeat, lightly reword, or paraphrase "
            "another caption. If two selected moments look similar, use an "
            "empty caption for the later one rather than renaming the same idea. "
            "Avoid literal frame narration, awkward gerunds, generic praise, "
            "and unsupported dialogue, emotions, relationships, or actions. "
            "If no accurate caption is possible, use an empty string. Prefer "
            "fewer accurate captions over repetitive ones. If evidence is "
            "insufficient, return {\"segments\":[]} . "
            f"Source duration: {duration:.2f} seconds. "
            f"Observed frame timestamps: {sampled_times}. Visual report: {report}"
        )
        plan_response = client.responses.create(
            model=MODEL,
            input=_build_frame_grounded_input(plan_prompt, frames),
        )
        plan_text = (plan_response.output_text or "").strip()
        required_minimum = target_min
        plan_result = _validate_edit_plan(
            plan_text, sampled_times, duration,
            target_min_duration=required_minimum,
            maximum_duration=target_max if duration < 20 else None,
            minimum_segments=required_segments,
            minimum_timeline_span=required_timeline_span,
            require_visual_signatures=duration >= 20,
            transition_duration=0.20 if duration < 20 else 0.0,
        )

        edit_segments = plan_result["segments"]

        # One constrained retry if the first plan is rejected. Never pad the montage.
        if not edit_segments:
            if duration >= 20:
                retry_prompt = (
                    "The previous plan did not meet the minimum montage length. "
                    "Return corrected JSON with at least five and at most seven "
                    "non-overlapping, chronological, visually distinct segments "
                    "spread across at least 55% of the source timeline. Each segment "
                    "must be 3.0 to 5.0 seconds and selected source duration MUST be "
                    f"at least {required_minimum:.1f} seconds and no more than "
                    f"{target_max + 1.2:.1f} seconds. "
                )
            else:
                retry_prompt = (
                    "The previous plan did not use enough distinct useful footage. "
                    "Return corrected JSON with at least two and at most seven "
                    "non-overlapping, chronological, genuinely different moments. "
                    "FINAL rendered duration MUST be between "
                    f"{required_minimum:.2f} and {target_max:.2f} seconds. Add "
                    "0.20 seconds of selected source footage per crossfade (moments minus one). "
                    "The final output must cover "
                    "at least 35% of the source timeline. When using exactly two "
                    f"moments, EACH must be at least {short_source_min_segment:.2f} "
                    "seconds so the combined duration reaches the minimum. Each "
                    "segment must be at most 5.0 seconds and contain an actual "
                    "sampled timestamp. "
                )
            retry_prompt += (
                SHOT_DIVERSITY_GUIDANCE
                + "For every selected segment, include a distinct visual_signature grounded in a sampled frame. " +
                "Do not repeat footage to reach the duration target. Do not select "
                "the same unchanged pose or scene more than once. Do not invent "
                "movement between still frames. Use different captions only when "
                "the visual subject/action really differs; otherwise leave the "
                "caption empty. If the target cannot be met with genuinely distinct "
                "visible moments, return {\"segments\":[]} . Return JSON only.\n"
                f"Observed timestamps: {sampled_times}. Visual report: {report}"
            )
            retry_prompt = _append_edit_plan_json_contract(retry_prompt)
            retry_response = client.responses.create(model=MODEL, input=_build_frame_grounded_input(retry_prompt, frames))
            retry_text = (retry_response.output_text or "").strip()
            plan_result = _validate_edit_plan(
                retry_text, sampled_times, duration,
                target_min_duration=required_minimum,
                maximum_duration=target_max if duration < 20 else None,
                minimum_segments=required_segments,
                minimum_timeline_span=required_timeline_span,
                require_visual_signatures=duration >= 20,
            transition_duration=0.20 if duration < 20 else 0.0,
            )
            edit_segments = plan_result["segments"]

            # If the retry found only one valid anchor, ask for exactly one
            # additional sampled-frame-anchored moment. Never invent a second
            # moment or reuse the first one to satisfy the two-moment gate.
            if (
                not edit_segments
                and duration < 20
                and plan_result["status"] == "too_few_moments"
                and len(plan_result.get("validated_segments", [])) == 1
            ):
                anchor = plan_result["segments"][0]
                completion_prompt = (
                    "Return JSON only with exactly ONE additional montage segment. "
                    "Use only a supplied sampled timestamp that is outside the existing "
                    "selected interval and visually distinct from it. Do not repeat the "
                    "existing moment, invent motion, or choose an unsampled time. "
                    + SHOT_DIVERSITY_GUIDANCE
                    + "The new segment must be 1.5 to 5.0 seconds, chronological relative "
                    "to the existing segment, non-overlapping, and include a concise "
                    "visual_signature grounded in its sampled frame. Caption may be empty. "
                    "If no genuinely distinct moment is visible, return "
                    '{"segments":[]} . '
                    f"Existing validated moment: {json.dumps(anchor)}. "
                    f"Source duration: {duration:.2f}s. Sampled timestamps: {sampled_times}. "
                    f"Visual report: {report}"
                )
                completion_prompt = _append_edit_plan_json_contract(completion_prompt)
                completion_response = client.responses.create(
                    model=MODEL, input=_build_frame_grounded_input(completion_prompt, frames)
                )
                completion_text = (completion_response.output_text or "").strip()
                combined_plan = _combine_short_source_anchor(
                    anchor, completion_text, sampled_times, duration
                )
                if combined_plan:
                    repaired_plan = _expand_short_source_segments(
                        combined_plan, sampled_times, duration,
                        target_min, target_max,
                    )
                    if repaired_plan:
                        repaired_result = _validate_edit_plan(
                            repaired_plan, sampled_times, duration,
                            target_min_duration=required_minimum,
                            maximum_duration=target_max,
                            minimum_segments=required_segments,
                            minimum_timeline_span=required_timeline_span,
                            require_visual_signatures=duration >= 20,
            transition_duration=0.20 if duration < 20 else 0.0,
                        )
                        if repaired_result["status"] == "ready":
                            plan_result = repaired_result
                            edit_segments = repaired_result["segments"]

            # If two distinct anchors already exist but are under-allocated,
            # expand only into adjacent, unused source footage.
            if (
                not edit_segments
                and duration < 20
                and plan_result["status"] == "insufficient_duration"
            ):
                repaired_plan = _expand_short_source_segments(
                    retry_text, sampled_times, duration,
                    target_min, target_max,
                )
                if repaired_plan:
                    repaired_result = _validate_edit_plan(
                        repaired_plan, sampled_times, duration,
                        target_min_duration=required_minimum,
                        maximum_duration=target_max,
                        minimum_segments=required_segments,
                        minimum_timeline_span=required_timeline_span,
                        require_visual_signatures=duration >= 20,
            transition_duration=0.20 if duration < 20 else 0.0,
                    )
                    if repaired_result["status"] == "ready":
                        plan_result = repaired_result
                        edit_segments = repaired_result["segments"]


            # Long sources require five distinct moments. Keep every validated
            # anchor and retry rejected candidates before declaring the source
            # insufficient. The retry budget is bounded to avoid runaway API use.
            if (
                not edit_segments
                and duration >= 20
                and plan_result["status"] == "too_few_moments"
                and 1 <= len(plan_result.get("validated_segments", [])) < required_segments
            ):
                supplemental_frame_times = []

                def request_completion_candidate(current_anchors, rejected_candidates, next_slot):
                    selected_duration = sum(
                        item["end"] - item["start"] for item in current_anchors
                    )
                    missing_count = required_segments - len(current_anchors)
                    minimum_completion_length = min(
                        5.0,
                        max(3.0, (required_minimum - selected_duration) / missing_count),
                    )
                    rejected_context = (
                        "Previously rejected proposals (do not repeat their timestamps, "
                        "intervals, or visual signatures): "
                        + json.dumps(rejected_candidates[-3:])
                        if rejected_candidates else
                        "No candidate has been rejected for this slot yet."
                    )
                    completion_prompt = (
                        "Return JSON only with exactly ONE additional montage segment. "
                        f"This is missing slot {next_slot} of {required_segments}. "
                        "It must be grounded in one supplied sampled timestamp outside all "
                        "existing intervals and show a clearly different visible pose, "
                        "body position, action, or framing. Do not repeat an existing moment, "
                        "invent movement, or use an unsampled time. The segment must be "
                        f"{minimum_completion_length:.2f} to 5.0 seconds, non-overlapping, "
                        "and include a concise visual_signature based on visible evidence. "
                        "Caption may be empty. If no genuinely distinct moment is visible, "
                        '{"segments":[]} . '
                        + SHOT_DIVERSITY_GUIDANCE
                        + f"Existing validated moments: {json.dumps(current_anchors)}. "
                        + rejected_context + " "
                        + f"Source duration: {duration:.2f}s. "
                        + f"Sampled timestamps: {sampled_times}. "
                        + (
                            f"Supplemental source-frame timestamps to inspect first: {supplemental_frame_times}. "
                            "The new segment MUST contain one of these supplemental timestamps. "
                            if supplemental_frame_times else ""
                        )
                        + f"Visual report: {report}"
                    )
                    completion_response = client.responses.create(
                        model=MODEL, input=_build_frame_grounded_input(completion_prompt, frames)
                    )
                    return (completion_response.output_text or "").strip()

                anchors, completion_attempts = _complete_long_source_moment_anchors(
                    plan_result["validated_segments"],
                    request_completion_candidate,
                    sampled_times,
                    duration,
                    required_segments=required_segments,
                    attempts_per_moment=3,
                )

                # A 4-of-5 result gets one supplemental evidence pass. New frames
                # are sampled only between previously inspected timestamps and
                # are attached to the same source-grounded completion request.
                supplemental_frames_count = 0
                supplemental_attempts = 0
                if len(anchors) == required_segments - 1:
                    additional_frames = extract_additional_frames(
                        video_path, temp_dir, sampled_times, duration,
                        max_frames=12,
                        excluded_intervals=[
                            (item["start"], item["end"]) for item in anchors
                        ],
                    )
                    if additional_frames:
                        frames.extend(additional_frames)
                        supplemental_frames_count = len(additional_frames)
                        supplemental_frame_times = sorted({
                            round(timestamp, 2)
                            for _, timestamp in additional_frames
                        })
                        sampled_times = sorted(set(sampled_times + supplemental_frame_times))
                        anchors, supplemental_attempts = _complete_long_source_moment_anchors(
                            anchors,
                            request_completion_candidate,
                            sampled_times,
                            duration,
                            required_segments=required_segments,
                            attempts_per_moment=3,
                            preferred_sampled_times=supplemental_frame_times,
                        )
                        completion_attempts += supplemental_attempts

                completed_plan = json.dumps({"segments": anchors})
                completed_result = _validate_edit_plan(
                    completed_plan, sampled_times, duration,
                    target_min_duration=required_minimum,
                    maximum_duration=None,
                    minimum_segments=required_segments,
                    minimum_timeline_span=required_timeline_span,
                    require_visual_signatures=True,
                )
                plan_result = completed_result
                edit_segments = completed_result["segments"]
                if not edit_segments and plan_result["status"] == "too_few_moments":
                    plan_result["diagnostics"]["completion_attempts"] = completion_attempts
                    plan_result["diagnostics"]["supplemental_frames_analyzed"] = supplemental_frames_count
                    plan_result["diagnostics"]["completion_failure_reason"] = (
                        f"Only {len(anchors)} of {required_segments} distinct, "
                        "frame-verified moments passed validation after bounded retries. "
                        f"Additional candidate attempts: {completion_attempts}; "
                        f"supplemental source frames inspected: {supplemental_frames_count}. "
                        "No unverified or repeated footage was added."
                    )

        # Final short-source repair pass: the first AI plan can contain two
        # valid, distinct anchors but still miss the rendered duration target.
        # Repair from the validator's accepted anchors (not raw AI proposals),
        # even when the bounded AI retry did not improve the plan. Expand only
        # into adjacent unused source footage; never duplicate or loop clips.
        if (
            not edit_segments
            and duration < 20
            and plan_result.get("status") == "insufficient_duration"
            and len(plan_result.get("validated_segments", [])) >= 2
        ):
            accepted_anchor_plan = json.dumps({
                "segments": plan_result["validated_segments"]
            })
            repaired_plan = _expand_short_source_segments(
                accepted_anchor_plan,
                sampled_times,
                duration,
                target_min,
                target_max,
            )
            if repaired_plan:
                repaired_result = _validate_edit_plan(
                    repaired_plan,
                    sampled_times,
                    duration,
                    target_min_duration=required_minimum,
                    maximum_duration=target_max,
                    minimum_segments=required_segments,
                    minimum_timeline_span=required_timeline_span,
                    require_visual_signatures=duration >= 20,
                    transition_duration=0.20 if duration < 20 else 0.0,
                )
                if repaired_result["status"] == "ready":
                    plan_result = repaired_result
                    edit_segments = repaired_result["segments"]

        if edit_segments:
            # Replace draft plan captions with independently generated captions.
            # The renderer receives only these frame-grounded, unique captions.
            edit_segments = _generate_distinct_montage_captions(
                edit_segments, frames, client
            )
            edit_segments = _validate_final_montage_captions(edit_segments)

        return {
            "filename": filename,
            "duration_seconds": round(duration, 1),
            "frames_analyzed": len(frames),
            "model": MODEL,
            "analysis": report,
            "edit_segments": edit_segments,
            "edit_plan_status": "ready" if edit_segments else plan_result["status"],
            "edit_plan_diagnostics": plan_result.get("diagnostics", {}),
        }
