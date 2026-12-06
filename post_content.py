
import random
import re


BRAND_HASHTAGS = [
    "#fashion",
    "#lifestyle",
    "#styleinspiration",
    "#ootd",
    "#moty"
]

STYLE_CONTENT = {
    "elegant": {
        "captions": [
            "Elegance is in the details. A simple look can make a lasting impression.",
            "Timeless style never needs to be complicated.",
            "Confidence and elegance make every outfit special."
        ],
        "hooks": [
            "Simple details. Beautiful style.",
            "A timeless look never goes out of fashion.",
            "Elegance starts with confidence."
        ]
    },
    "casual": {
        "captions": [
            "Everyday style can be simple, comfortable and beautiful.",
            "A relaxed look with its own personality.",
            "Simple outfits, effortless style and everyday inspiration."
        ],
        "hooks": [
            "Your everyday style inspiration.",
            "Simple outfit, beautiful details.",
            "Comfort meets personal style."
        ]
    },
    "confident": {
        "captions": [
            "Wear what makes you feel confident. Your style is your expression.",
            "Confidence is the best part of any outfit.",
            "Own your style and let your personality shine."
        ],
        "hooks": [
            "Confidence makes every look stronger.",
            "Your style. Your personality. Your rules.",
            "The best accessory is confidence."
        ]
    },
    "general": {
        "captions": [
            "A little style inspiration for your day.",
            "Fashion, confidence and everyday inspiration.",
            "Discover the beauty of simple personal style."
        ],
        "hooks": [
            "A little inspiration for your feed.",
            "Sometimes the details make the look.",
            "A moment of everyday style."
        ]
    }
}


def clean_description(description):
    if not isinstance(description, str):
        return ""

    return " ".join(description.strip().split())[:500]


def choose_style(style):
    allowed = ("elegant", "casual", "confident", "general")

    if style not in allowed:
        return "general"

    return style


def make_hashtags(description, style):
    words = re.findall(r"[a-zA-Z0-9]+", description.lower())

    topic_tags = [
        "#" + word for word in words
        if len(word) >= 4
    ]

    style_tags = {
        "elegant": ["#elegantstyle", "#timelessfashion"],
        "casual": ["#casualstyle", "#everydayfashion"],
        "confident": ["#confidence", "#personalstyle"],
        "general": ["#styleinspiration", "#fashiondaily"]
    }

    combined = (
        style_tags[style]
        + topic_tags[:2]
        + BRAND_HASHTAGS
    )

    result = []

    for tag in combined:
        if tag not in result:
            result.append(tag)

    return result[:8]


def generate_post_content(description, style="general"):
    description = clean_description(description)

    if not description:
        raise ValueError(
            "Please describe what happens in the video."
        )

    style = choose_style(style)
    profile = STYLE_CONTENT[style]

    caption = random.choice(profile["captions"])
    hook = random.choice(profile["hooks"])
    hashtags = make_hashtags(description, style)

    screen_text = hook

    cta = random.choice([
        "Follow for more fashion and lifestyle inspiration.",
        "Follow and join us for more style inspiration.",
        "Save this look and follow for more."
    ])

    full_caption = (
        f"{caption}\n\n"
        f"{cta}\n\n"
        f"{' '.join(hashtags)}"
    )

    return {
        "description": description,
        "style": style,
        "caption": caption,
        "hook": hook,
        "screen_text": screen_text,
        "cta": cta,
        "hashtags": hashtags,
        "full_caption": full_caption,
        "posting_note": (
            "Choose a time when your followers are active. "
            "Use TikTok Analytics to compare results."
        )
    }


if __name__ == "__main__":
    result = generate_post_content(
        "A woman showing an elegant everyday outfit",
        "elegant"
    )

    print("MOTY — TIKTOK POST")
    print("------------------")
    print("Caption:", result["caption"])
    print("On-screen text:", result["screen_text"])
    print("CTA:", result["cta"])
    print("Hashtags:", " ".join(result["hashtags"]))
    print("\nFULL CAPTION:")
    print(result["full_caption"])
