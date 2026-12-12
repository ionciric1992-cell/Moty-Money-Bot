
import re
import random


CONTENT_PROFILES = {
    "fashion": {
        "name": "Fashion & Lifestyle",
        "hashtags": [
            "#fashion",
            "#style",
            "#outfitideas",
            "#everydaystyle",
            "#lifestyle",
        ],
    },
    "money": {
        "name": "Money",
        "hashtags": ["#money", "#finance", "#financialtips"],
    },
    "motivation": {
        "name": "Motivation",
        "hashtags": ["#motivation", "#mindset", "#success"],
    },
    "productivity": {
        "name": "Productivity",
        "hashtags": ["#productivity", "#timemanagement", "#focus"],
    },
    "business": {
        "name": "Business",
        "hashtags": ["#business", "#entrepreneur", "#businessgrowth"],
    },
    "general": {
        "name": "General",
        "hashtags": ["#tips", "#advice", "#dailyinspiration"],
    },
}


FASHION_MISTAKES = [
    {
        "title": "WRONG FIT",
        "mistake": (
            "Wearing clothes that are too tight or too loose "
            "can make an outfit look unbalanced."
        ),
        "fix": (
            "Choose clothes that fit your shoulders, waist "
            "and body shape comfortably."
        ),
        "visual": (
            "Show an outfit with an incorrect fit, then "
            "compare it with a well-fitted outfit."
        ),
    },
    {
        "title": "TOO MANY COLORS",
        "mistake": (
            "Combining too many competing colors can make "
            "an everyday outfit look messy."
        ),
        "fix": (
            "Start with two or three complementary colors "
            "and add one accent color."
        ),
        "visual": (
            "Compare an outfit with clashing colors and "
            "a coordinated color combination."
        ),
    },
    {
        "title": "WRONG SHOES",
        "mistake": (
            "Shoes that do not match the outfit can spoil "
            "the overall look."
        ),
        "fix": (
            "Choose footwear that suits the occasion, "
            "clothing style and color palette."
        ),
        "visual": (
            "Show the same outfit with unsuitable shoes "
            "and then with a better-matched pair."
        ),
    },
    {
        "title": "TOO MANY ACCESSORIES",
        "mistake": (
            "Wearing too many accessories at once can "
            "distract attention from the outfit."
        ),
        "fix": (
            "Choose one or two key accessories and keep "
            "the rest simple."
        ),
        "visual": (
            "Compare an overloaded outfit with a cleaner "
            "look using fewer accessories."
        ),
    },
    {
        "title": "MIXED STYLE",
        "mistake": (
            "Combining clothing pieces with very different "
            "styles can make an outfit feel inconsistent."
        ),
        "fix": (
            "Choose one main style and use one contrasting "
            "piece only when it works with the whole look."
        ),
        "visual": (
            "Show an outfit with conflicting styles, then "
            "a coordinated everyday look."
        ),
    },
]


FASHION_IDEAS = [
    {
        "title": "WHITE SHIRT AND JEANS",
        "voiceover": (
            "Combine a clean white shirt with well-fitted "
            "jeans for an easy everyday outfit."
        ),
        "visual": "Show a white shirt styled with fitted jeans.",
    },
    {
        "title": "MONOCHROME LOOK",
        "voiceover": (
            "Wear different pieces in the same color family "
            "to create a balanced monochrome outfit."
        ),
        "visual": "Show a coordinated outfit in one color family.",
    },
    {
        "title": "SMART LAYERING",
        "voiceover": (
            "Add a blazer or structured jacket over basic "
            "clothing to make the outfit look more polished."
        ),
        "visual": "Show a basic outfit before and after layering.",
    },
    {
        "title": "ACCESSORY UPDATE",
        "voiceover": (
            "Change your bag, belt or sunglasses to give "
            "familiar clothes a fresh appearance."
        ),
        "visual": "Show one outfit with different accessories.",
    },
    {
        "title": "WEEKEND OUTFIT",
        "voiceover": (
            "Choose comfortable jeans, a relaxed top and "
            "versatile shoes for a casual weekend."
        ),
        "visual": "Show a relaxed weekend outfit outdoors.",
    },
]


def detect_profile(topic):
    """Identify the content profile from the topic."""
    text = str(topic or "").lower()

    fashion_words = [
        "fashion", "style", "outfit", "clothes", "clothing",
        "dress", "shoes", "wardrobe", "beauty", "lifestyle",
        "accessories", "jeans", "shirt", "jacket",
        "одежд", "стил", "мод", "обув", "аксессуар",
    ]

    money_words = [
        "money", "finance", "saving", "investment", "budget",
        "деньги", "финанс", "эконом", "инвестиц",
    ]

    business_words = [
        "business", "startup", "marketing", "sales",
        "бизнес", "маркетинг", "продаж",
    ]

    productivity_words = [
        "productivity", "time management", "planning",
        "продуктив", "планирован",
    ]

    motivation_words = [
        "motivation", "mindset", "success", "confidence",
        "мотивац", "успех", "уверен",
    ]

    groups = [
        ("fashion", fashion_words),
        ("money", money_words),
        ("business", business_words),
        ("productivity", productivity_words),
        ("motivation", motivation_words),
    ]

    for profile, words in groups:
        if any(word in text for word in words):
            return CONTENT_PROFILES[profile]

    return CONTENT_PROFILES["general"]


def _fashion_topic_type(topic):
    """Determine whether the topic asks for mistakes, ideas or tips."""
    text = str(topic or "").lower()

    mistake_words = [
        "mistake", "mistakes", "error", "errors",
        "ошибк", "ошиб",
    ]

    idea_words = [
        "idea", "ideas", "outfit ideas", "looks",
        "идеи", "образ",
    ]

    if any(word in text for word in mistake_words):
        return "mistakes"

    if any(word in text for word in idea_words):
        return "ideas"

    return "tips"


def make_hashtags(topic, profile=None):
    """Return exactly five unique hashtags."""
    profile = profile or detect_profile(topic)

    tags = list(
        profile.get(
            "hashtags",
            CONTENT_PROFILES["general"]["hashtags"]
        )
    )

    words = re.findall(r"[a-zA-Z0-9]+", str(topic or "").lower())

    for word in words:
        if len(word) >= 4:
            tag = "#" + word
            if tag not in tags:
                tags.append(tag)

    fallback_tags = [
        "#fashion",
        "#lifestyle",
        "#style",
        "#dailyinspiration",
        "#contentideas",
        "#tips",
        "#inspiration",
    ]

    for tag in fallback_tags:
        if tag not in tags:
            tags.append(tag)

        if len(tags) >= 5:
            break

    return " ".join(tags[:5])


def _requested_item_count(topic, available):
    """Use an explicit number in the topic; otherwise use five items."""
    text = str(topic or "").lower()
    number_words = {
        "one": 1,
        "two": 2,
        "three": 3,
        "four": 4,
        "five": 5,
    }
    match = re.search(r"\b([1-5])\b", text)
    if match:
        requested = int(match.group(1))
    else:
        requested = next(
            (count for word, count in number_words.items()
             if re.search(r"\b" + word + r"\b", text)),
            5,
        )
    return max(1, min(requested, len(available)))


def _get_fashion_items(topic):
    topic_type = _fashion_topic_type(topic)

    if topic_type == "mistakes":
        return "mistakes", FASHION_MISTAKES

    if topic_type == "ideas":
        return "ideas", FASHION_IDEAS

    return "tips", FASHION_IDEAS


def _build_fashion_body(topic, items, content_type):
    lines = []

    if content_type == "mistakes":
        lines.append(
            f"Here are {len(items)} common everyday style mistakes "
            "and how to fix them:"
        )

        for index, item in enumerate(items, start=1):
            lines.append(
                f"{index}. {item['title'].replace('_', ' ').title()}. "
                f"{item['mistake']} "
                f"Fix: {item['fix']}"
            )

        lines.append(
            "Small changes can make your everyday outfits "
            "look more balanced."
        )

    elif content_type == "ideas":
        lines.append(f"Here are {len(items)} outfit ideas worth saving:")

        for index, item in enumerate(items, start=1):
            lines.append(
                f"{index}. {item['title'].title()}. "
                f"{item['voiceover']}"
            )

        lines.append("Choose the look that suits you best.")

    else:
        lines.append(f"Here are {len(items)} practical everyday style tips:")

        for index, item in enumerate(items, start=1):
            lines.append(
                f"{index}. {item['title'].title()}. "
                f"{item['voiceover']}"
            )

        lines.append("Save these tips for your next outfit.")

    return "\n\n".join(lines)


def _make_storyboard(topic, hook, items, content_type, duration, cta):
    scenes = []

    def add_scene(number, start, end, title, voiceover, visual, screen_text, transition):
        scenes.append({
            "scene": number,
            "start_time": start,
            "end_time": end,
            "time": f"{start}–{end} sec",
            "title": title,
            "voiceover": voiceover,
            "visual_direction": visual,
            "visual": visual,
            "on_screen_text": screen_text,
            "screen_text": screen_text,
            "transition": transition,
        })

    add_scene(
        1, 0, 3,
        "Hook",
        hook,
        "Show the main fashion problem or result immediately.",
        hook,
        "Quick opening"
    )

    add_scene(
        2, 3, 5,
        "Introduction",
        f"Today: {topic}.",
        "Show the creator on camera or a relevant outfit.",
        topic,
        "Cut"
    )

    point_start = 5
    point_end = max(point_start, duration - 5)
    total_points = len(items)
    boundaries = [
        round(point_start + (point_end - point_start) * i / total_points)
        for i in range(total_points + 1)
    ]

    for index, item in enumerate(items):
        start = boundaries[index]
        end = boundaries[index + 1]

        if content_type == "mistakes":
            title = item["title"]
            voiceover = (
                f"Mistake {index + 1}: {item['mistake']} "
                f"Fix: {item['fix']}"
            )
            visual = item["visual"]
        else:
            title = item["title"]
            voiceover = item["voiceover"]
            visual = item["visual"]

        add_scene(
            index + 3,
            start,
            end,
            title,
            voiceover,
            visual,
            title,
            "Smooth cut"
        )

    add_scene(
        total_points + 3,
        duration - 5,
        duration,
        "Call to action",
        cta,
        "Show the final outfit and invite viewers to follow.",
        cta,
        "Fade out"
    )

    return scenes


def build_storyboard(
    topic,
    hook="",
    body="",
    duration=30,
    profile=None,
    cta="Follow for more everyday fashion and styling tips.",
    style="combined",
):
    """Build a storyboard for the topic."""
    try:
        duration = int(duration)
    except (TypeError, ValueError):
        duration = 30

    if duration not in (30, 45, 60):
        duration = 30

    profile = profile or detect_profile(topic)

    if profile["name"] == "Fashion & Lifestyle":
        content_type, available_items = _get_fashion_items(topic)
        item_count = _requested_item_count(topic, available_items)
        items = available_items[:item_count]
        return _make_storyboard(
            topic, hook, items, content_type, duration, cta
        )

    # Generic storyboard for other content profiles.
    scenes = []
    scene_count = 5
    interval = duration / scene_count

    for index in range(scene_count):
        start = round(index * interval)
        end = round((index + 1) * interval)

        scenes.append({
            "scene": index + 1,
            "title": f"SCENE {index + 1}",
            "time": f"{start}–{end} sec",
            "voiceover": (
                hook if index == 0
                else body if index < scene_count - 1
                else cta
            ),
            "visual_direction": (
                "Show a clear visual that matches the narration."
            ),
            "on_screen_text": str(topic).upper()[:60],
            "transition": "Smooth cut",
        })

    return scenes


def generate_script(topic, duration=30, style="combined"):
    """Generate a complete video script and storyboard."""
    topic = str(topic or "").strip()

    if not topic:
        topic = "Everyday fashion tips"

    try:
        duration = int(duration)
    except (TypeError, ValueError):
        duration = 30

    if duration not in (30, 45, 60):
        duration = 30

    profile = detect_profile(topic)

    if style not in ("practical", "motivational", "intriguing", "combined"):
        style = "combined"

    style_names = {
        "practical": "Practical",
        "motivational": "Motivational",
        "intriguing": "Intriguing",
        "combined": "Combined",
    }

    if profile["name"] == "Fashion & Lifestyle":
        content_type, available_items = _get_fashion_items(topic)
        item_count = _requested_item_count(topic, available_items)
        items = available_items[:item_count]
        count_text = str(item_count)

        if content_type == "mistakes":
            hook = (
                "Are you making these everyday style mistakes? "
                f"Here are {count_text} ways to fix them."
            )
            cta = (
                "Which mistake have you noticed? "
                "Follow for more everyday styling tips."
            )

        elif content_type == "ideas":
            hook = f"Here are {count_text} simple outfit ideas worth saving."
            cta = (
                "Which outfit is your favorite? "
                "Follow for more everyday outfit ideas."
            )

        else:
            hook = (
                "Want to improve your everyday style? "
                f"Start with these {count_text} tips."
            )
            cta = (
                "Save these tips and follow for more "
                "everyday styling advice."
            )

        body = _build_fashion_body(topic, items, content_type)

    else:
        hook = f"Here are five practical points about {topic}."
        body = (
            f"Let's explore {topic} step by step. "
            "Focus on one useful improvement at a time, "
            "apply it consistently and review your progress."
        )
        cta = "Follow for more useful tips and ideas."

    storyboard = build_storyboard(
        topic=topic,
        hook=hook,
        body=body,
        duration=duration,
        profile=profile,
        cta=cta,
        style=style,
    )

    return {
        "topic": topic,
        "duration_seconds": duration,
        "style": style,
        "style_name": style_names[style],
        "hook": hook,
        "body": body,
        "cta": cta,
        "hashtags": make_hashtags(topic, profile),
        "storyboard": storyboard,
    }


def print_script(script):
    """Print a generated script."""
    if not isinstance(script, dict):
        print("Error: print_script expects a script dictionary.")
        return

    print("\nGENERATED VIDEO SCRIPT")
    print("=" * 40)
    print("Topic:", script.get("topic", ""))
    print("Duration:", script.get("duration_seconds", 30), "seconds")
    print("Style:", script.get("style_name", "Combined"))

    print("\nHOOK:")
    print(script.get("hook", ""))

    print("\nBODY:")
    print(script.get("body", ""))

    print("\nCALL TO ACTION:")
    print(script.get("cta", ""))

    print("\nHASHTAGS:")
    print(script.get("hashtags", ""))

    print("\nVIDEO STORYBOARD:")
    for scene in script.get("storyboard", []):
        print("\nScene", scene.get("scene"), ":", scene.get("title"))
        print("Time:", scene.get("time"))
        print("Voiceover:", scene.get("voiceover"))
        print("Visual direction:", scene.get("visual_direction"))
        print("On-screen text:", scene.get("on_screen_text"))
        print("Transition:", scene.get("transition"))
