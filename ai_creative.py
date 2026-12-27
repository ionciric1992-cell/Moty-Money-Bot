"""AI Creative Studio planning utilities.

This module creates a validated creative brief for a separate generative-video workflow.
It does not claim to render footage; the existing source-only AI montage remains unchanged.
"""
import json
import os
import re
from openai import OpenAI

MODEL = os.getenv("OPENAI_CREATIVE_MODEL", "gpt-4.1-mini")
MAX_SCENES = 3
MAX_PROMPT_CHARS = 1200


def estimate_runway_cost(scene_seconds=5, scene_count=3, price_per_second=0.20):
    """Estimate Seedance 2.5 Flash 720p cost; this is an estimate, not a provider quote."""
    if not isinstance(scene_seconds, int) or scene_seconds < 1 or scene_seconds > 10:
        raise ValueError("Scene duration must be an integer from 1 to 10 seconds.")
    if not isinstance(scene_count, int) or scene_count < 1 or scene_count > MAX_SCENES:
        raise ValueError(f"Scene count must be between 1 and {MAX_SCENES}.")
    if not isinstance(price_per_second, (int, float)) or price_per_second <= 0:
        raise ValueError("Price per second must be positive.")
    return round(scene_seconds * scene_count * float(price_per_second), 2)


def _clean_prompt(value):
    prompt = re.sub(r"\s+", " ", str(value or "")).strip()
    if not prompt:
        raise ValueError("Scene prompt cannot be empty.")
    if len(prompt) > MAX_PROMPT_CHARS:
        raise ValueError(f"Scene prompt exceeds {MAX_PROMPT_CHARS} characters.")
    return prompt


def validate_creative_brief(data):
    """Validate and normalize model output before showing it to a user/provider."""
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except json.JSONDecodeError as exc:
            raise ValueError("AI returned invalid JSON for the creative brief.") from exc
    if not isinstance(data, dict):
        raise ValueError("Creative brief must be a JSON object.")

    title = re.sub(r"\s+", " ", str(data.get("title", "")).strip())
    concept = re.sub(r"\s+", " ", str(data.get("concept", "")).strip())
    scenes = data.get("scenes")
    if not title or len(title) > 100:
        raise ValueError("Creative brief title is missing or too long.")
    if not concept or len(concept) > 500:
        raise ValueError("Creative concept is missing or too long.")
    if not isinstance(scenes, list) or not 1 <= len(scenes) <= MAX_SCENES:
        raise ValueError(f"Creative brief must contain 1–{MAX_SCENES} scenes.")

    normalized = []
    for index, scene in enumerate(scenes, start=1):
        if not isinstance(scene, dict):
            raise ValueError(f"Scene {index} must be an object.")
        duration = scene.get("duration_seconds", 5)
        if not isinstance(duration, int) or duration < 1 or duration > 10:
            raise ValueError(f"Scene {index} duration must be 1–10 seconds.")
        normalized.append({
            "scene": index,
            "duration_seconds": duration,
            "prompt": _clean_prompt(scene.get("prompt")),
            "on_screen_text": re.sub(
                r"\s+", " ", str(scene.get("on_screen_text", "") or "")
            ).strip()[:100],
            "transition": str(scene.get("transition", "cut")).strip()[:40],
        })
    return {"title": title, "concept": concept, "scenes": normalized}


def generate_creative_brief(style, audience, source_description, duration_seconds=15):
    """Use OpenAI to draft up to three distinct generative scene prompts."""
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise ValueError("OPENAI_API_KEY is not configured.")

    style = re.sub(r"\s+", " ", str(style or "")).strip()[:120]
    audience = re.sub(r"\s+", " ", str(audience or "")).strip()[:120]
    source_description = re.sub(
        r"\s+", " ", str(source_description or "")
    ).strip()[:500]
    if not style:
        raise ValueError("Please enter a video style or theme.")
    if not isinstance(duration_seconds, int) or duration_seconds not in (10, 15, 20):
        raise ValueError("Video duration must be 10, 15, or 20 seconds.")

    scene_count = min(MAX_SCENES, max(1, duration_seconds // 5))
    prompt = (
        "Create a concise creative brief for a vertical TikTok fashion/lifestyle video. "
        "Return ONLY JSON with keys title, concept, scenes. Each scene has duration_seconds, "
        "prompt, on_screen_text, transition. Produce exactly "
        f"{scene_count} distinct scenes, each 5 seconds, total about {duration_seconds}s. "
        "Prompts must be visually concrete, suitable for text-to-video generation, "
        "9:16 framing, tasteful and commercially usable. Do not claim that a real person "
        "or uploaded media was analyzed. Avoid logos, readable brand names, unsafe actions, "
        "and impossible camera movements. Make each scene visually distinct but coherent. "
        f"Style/theme: {style}. Target audience: {audience or 'TikTok fashion/lifestyle viewers'}. "
        f"User source note (unverified): {source_description or 'none'}."
    )
    try:
        response = OpenAI(api_key=api_key, timeout=45.0, max_retries=0).chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": "You are a concise creative director. Output valid JSON only."},
                {"role": "user", "content": prompt},
            ],
            response_format={"type": "json_object"},
            temperature=0.8,
        )
        content = response.choices[0].message.content
    except Exception as exc:
        raise RuntimeError("Creative brief generation failed. Check OpenAI API status and billing.") from exc
    return validate_creative_brief(content)
