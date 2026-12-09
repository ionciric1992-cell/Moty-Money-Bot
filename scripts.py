
import re
import random


CONTENT_PROFILES = {
    "fashion": {
        "keywords": [
            "fashion", "outfit", "outfits", "clothing", "style",
            "stylish", "wardrobe", "dress", "dresses", "shoes",
            "accessories", "look", "looks", "streetwear",
            "casual wear", "fashion tips", "beauty", "lifestyle",
            "everyday wear", "styling", "makeup", "skincare"
        ],
        "hooks": [
            "Not sure what to wear? These outfit ideas make styling easier.",
            "You do not need a new wardrobe to create a fresh look.",
            "Here are five simple outfit ideas worth saving.",
            "Small styling details can completely change an outfit."
        ],
        "problems": [
            "Choosing an outfit can be difficult when your wardrobe has many pieces but no clear combinations.",
            "Basic clothes can feel repetitive when you wear them the same way every time.",
            "A stylish outfit does not need to be complicated or uncomfortable."
        ],
        "ideas": [
            {
                "title": "CASUAL EVERYDAY LOOK",
                "voiceover": "Start with a clean white shirt, well-fitted jeans and comfortable shoes. This simple combination works for many everyday occasions.",
                "visual": "Show a full-body view of a white shirt, fitted jeans and clean everyday shoes."
            },
            {
                "title": "SMART LAYERING",
                "voiceover": "Add a blazer or structured jacket over basic clothing. One extra layer can make a simple outfit look more polished.",
                "visual": "Show the outfit before and after adding a blazer or structured jacket."
            },
            {
                "title": "NEUTRAL COLORS",
                "voiceover": "Combine beige, white, grey or black pieces for an easy coordinated look. Add one contrasting accessory to make it stand out.",
                "visual": "Show a neutral outfit followed by a close-up of a contrasting accessory."
            },
            {
                "title": "WEEKEND OUTFIT",
                "voiceover": "Choose comfortable jeans, a relaxed top and versatile shoes. The result is an easy outfit for a casual weekend.",
                "visual": "Show a relaxed weekend outfit in a natural outdoor setting."
            },
            {
                "title": "ACCESSORY UPDATE",
                "voiceover": "Try changing your bag, belt or sunglasses. A small accessory update can give familiar clothes a fresh appearance.",
                "visual": "Show the same outfit with different bags, belts or sunglasses."
            },
            {
                "title": "MONOCHROME STYLE",
                "voiceover": "Wear different pieces in the same color family. Then add a contrasting bag or belt for a balanced finishing touch.",
                "visual": "Show a monochrome outfit and a close-up of a contrasting accessory."
            },
            {
                "title": "DAY TO EVENING",
                "voiceover": "Change your shoes and add a smart jacket to take a simple daytime outfit into the evening.",
                "visual": "Show a daytime outfit changing into a more polished evening look."
            },
            {
                "title": "TEXTURE AND DETAILS",
                "voiceover": "Mix different fabrics and textures to make simple clothing more interesting. Keep the accessories balanced.",
                "visual": "Show close-ups of fabric textures, shoes and accessories."
            }
        ],
        "ctas": [
            "Save this video for your next outfit inspiration.",
            "Follow for more everyday outfit ideas and styling tips.",
            "Which look is your favorite? Tell us in the comments.",
            "Follow for simple Fashion and Lifestyle inspiration."
        ],
        "hashtags": [
            "#fashion", "#outfitideas", "#styleinspiration",
            "#everydaystyle", "#lifestyle"
        ]
    },

    "money": {
        "keywords": [
            "money", "finance", "budget", "saving", "wealth",
            "income", "rich", "financial", "expense", "savings"
        ],
        "hooks": [
            "Want to manage your money better? Start with these habits.",
            "Small spending habits can make a big difference.",
            "Here are practical ways to organize your money."
        ],
        "problems": [
            "Small daily expenses can make it difficult to follow a budget.",
            "Saving becomes harder when spending is not planned.",
            "Without tracking expenses, it is easy to lose control of a budget."
        ],
        "ideas": [
            "Track your expenses for seven days and identify unnecessary spending.",
            "Set a weekly spending limit and review it at the end of the week.",
            "Compare prices before buying and avoid unnecessary purchases.",
            "Review subscriptions you rarely use and cancel what you do not need.",
            "Set a realistic savings goal and make regular contributions."
        ],
        "ctas": [
            "Follow for practical money habits.",
            "Save this video and review your budget.",
            "Follow for more simple financial tips."
        ],
        "hashtags": ["#moneytips", "#savingmoney", "#budgeting", "#finance", "#motymoney"]
    },

    "motivation": {
        "keywords": [
            "motivation", "discipline", "success", "mindset",
            "habits", "self growth", "self improvement", "confidence"
        ],
        "hooks": [
            "Small actions repeated consistently can change your routine.",
            "Stop waiting for the perfect moment. Start with one step.",
            "Here are habits that can help you move forward."
        ],
        "problems": [
            "Waiting for the perfect moment can prevent people from starting.",
            "Large goals can feel difficult without a clear first step.",
            "Comparing progress with others can reduce confidence."
        ],
        "ideas": [
            "Choose one clear and realistic goal for this week.",
            "Create a simple daily routine and follow it consistently.",
            "Break a large goal into smaller tasks you can complete.",
            "Focus on your own progress instead of comparing yourself with others.",
            "Review what you have achieved and decide on your next step."
        ],
        "ctas": [
            "Follow for daily motivation.",
            "Save this reminder and take one step today.",
            "Follow for more personal growth ideas."
        ],
        "hashtags": ["#motivation", "#selfgrowth", "#mindset", "#discipline", "#motymoney"]
    },

    "productivity": {
        "keywords": [
            "productivity", "time management", "focus", "work",
            "routine", "planning", "procrastination", "organization"
        ],
        "hooks": [
            "Busy all day but still not finishing important tasks?",
            "Try these ways to organize your day.",
            "Being productive is not about doing everything at once."
        ],
        "problems": [
            "Constant distractions make it difficult to finish important work.",
            "A long task list can hide the most important priorities.",
            "Switching between tasks can waste time and attention."
        ],
        "ideas": [
            "Write down your three most important tasks before starting work.",
            "Start with the task that matters most instead of checking every notification.",
            "Work in focused blocks and take short breaks.",
            "Plan tomorrow's tasks the evening before.",
            "Review your progress at the end of the day."
        ],
        "ctas": [
            "Follow for smarter daily routines.",
            "Save these tips and try them tomorrow.",
            "Follow for practical productivity advice."
        ],
        "hashtags": ["#productivity", "#timemanagement", "#focus", "#dailyhabits", "#motymoney"]
    },

    "business": {
        "keywords": [
            "business", "entrepreneur", "marketing", "customers",
            "sales", "startup", "online business"
        ],
        "hooks": [
            "Starting a business? Avoid this common beginner mistake.",
            "A good business starts with understanding customers.",
            "Here are simple ways to test a business idea."
        ],
        "problems": [
            "Creating a product without understanding customer needs can be risky.",
            "A business can struggle without a clear target audience.",
            "Spending too much before testing an idea increases risk."
        ],
        "ideas": [
            "Identify one real problem that potential customers want to solve.",
            "Ask potential customers what they need before building an offer.",
            "Test a simple version of your idea before investing heavily.",
            "Choose a specific target audience and understand its needs.",
            "Review customer feedback and improve your offer."
        ],
        "ctas": [
            "Follow for practical business lessons.",
            "Save this video if you are building a business.",
            "Follow for beginner-friendly business tips."
        ],
        "hashtags": ["#business", "#entrepreneurship", "#smallbusiness", "#businessideas", "#motymoney"]
    },

    "general": {
        "keywords": [],
        "hooks": [
            "Here are three practical ways to improve your daily life.",
            "One small change can make your routine better.",
            "Try these simple steps to make progress."
        ],
        "problems": [
            "Progress can be difficult without a clear plan.",
            "Small problems can become bigger when ignored.",
            "Many people want change but do not know where to start."
        ],
        "ideas": [
            "Identify one thing you want to improve.",
            "Choose one useful action you can take today.",
            "Set one realistic goal for this week.",
            "Remove one distraction from your routine.",
            "Review your progress at the end of the day."
        ],
        "ctas": [
            "Follow for more practical ideas.",
            "Save this video and try these steps.",
            "Follow for useful everyday tips."
        ],
        "hashtags": ["#dailytips", "#ideas", "#motymoney"]
    }
}


SCRIPT_STYLES = {
    "practical": "Practical",
    "motivational": "Motivational",
    "intriguing": "Intriguing",
    "combined": "Combined"
}


NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4,
    "five": 5, "six": 6, "seven": 7, "eight": 8
}


def detect_profile(topic):
    text = str(topic).lower()
    scores = {}

    for name, profile in CONTENT_PROFILES.items():
        if name == "general":
            continue

        score = 0
        for keyword in profile["keywords"]:
            pattern = r"(?<!\w)" + re.escape(keyword) + r"(?!\w)"
            if re.search(pattern, text):
                score += 1

        scores[name] = score

    if not scores or max(scores.values()) == 0:
        return "general", CONTENT_PROFILES["general"]

    best = max(scores, key=scores.get)
    return best, CONTENT_PROFILES[best]


def detect_idea_count(topic):
    text = str(topic).lower()

    match = re.search(
        r"\b(1|2|3|4|5|6|7|8|one|two|three|four|five|six|seven|eight)\b",
        text
    )

    if not match:
        return 3

    value = match.group(1)
    count = int(value) if value.isdigit() else NUMBER_WORDS[value]
    return max(1, min(count, 8))


def make_hashtags(topic, profile):
    tags = list(profile["hashtags"])
    words = re.findall(r"[a-zA-Z0-9]+", str(topic).lower())

    for word in words:
        if len(word) > 3:
            tag = "#" + word
            if tag not in tags:
                tags.append(tag)

    if "#motymoney" not in tags:
        tags.append("#motymoney")

    return list(dict.fromkeys(tags))[:5]


def choose_hook(profile, style):
    hooks = list(profile["hooks"])

    if profile is CONTENT_PROFILES["fashion"]:
        extra = {
            "motivational": [
                "Wear what makes you feel comfortable and confident.",
                "You can create a fresh look with clothes you already own."
            ],
            "intriguing": [
                "A small styling detail can change the whole outfit.",
                "What happens when you combine simple pieces differently?"
            ]
        }
        hooks.extend(extra.get(style, []))

    return random.choice(hooks)


def build_ideas(profile_name, profile, count):
    if profile_name == "fashion":
        pool = list(profile["ideas"])
        random.shuffle(pool)
        selected = pool[:count]

        return [
            {
                "title": item["title"],
                "voiceover": item["voiceover"],
                "visual": item["visual"]
            }
            for item in selected
        ]

    selected = random.sample(
        profile["ideas"],
        k=min(count, len(profile["ideas"]))
    )

    return [
        {
            "title": f"IDEA {index + 1}",
            "voiceover": text,
            "visual": (
                "Show the main action clearly, followed by a close-up "
                "and the finished result."
            )
        }
        for index, text in enumerate(selected)
    ]


def build_storyboard(topic, duration, hook, problem, ideas, cta, profile):
    scenes = [
        {
            "title": "HOOK",
            "voiceover": hook,
            "visual": (
                "Open with the strongest relevant visual. "
                "Show the main subject immediately."
            ),
            "screen_text": "WATCH THESE IDEAS"
        },
        {
            "title": "INTRODUCTION",
            "voiceover": problem,
            "visual": (
                "Show the problem or situation described in the voiceover."
            ),
            "screen_text": "THE STYLE CHALLENGE"
        }
    ]

    for idea in ideas:
        scenes.append({
            "title": idea["title"],
            "voiceover": idea["voiceover"],
            "visual": idea["visual"],
            "screen_text": idea["title"]
        })

    scenes.append({
        "title": "CALL TO ACTION",
        "voiceover": cta,
        "visual": (
            "Show the strongest final shot and leave space "
            "for the end-screen text."
        ),
        "screen_text": "FOLLOW FOR MORE"
    })

    total_scenes = len(scenes)

    # Give the opening and ending enough time.
    weights = [1.2, 1.0] + [1.0] * len(ideas) + [1.0]
    total_weight = sum(weights)

    raw_lengths = [
        duration * weight / total_weight
        for weight in weights
    ]

    lengths = [int(value) for value in raw_lengths]
    remainder = duration - sum(lengths)

    fractions = sorted(
        range(total_scenes),
        key=lambda index: raw_lengths[index] - lengths[index],
        reverse=True
    )

    for index in fractions[:remainder]:
        lengths[index] += 1

    storyboard = []
    current_time = 0

    for index, scene in enumerate(scenes):
        start_time = current_time
        end_time = start_time + lengths[index]
        current_time = end_time

        storyboard.append({
            "scene": index + 1,
            "title": scene["title"],
            "start_time": start_time,
            "end_time": end_time,
            "voiceover": scene["voiceover"],
            "visual": scene["visual"],
            "screen_text": scene["screen_text"],
            "transition": (
                "End screen" if index == total_scenes - 1
                else "Quick cut" if index == 0
                else "Smooth cut"
            )
        })

    return storyboard


def generate_script(topic="Motivation", duration=30, style="combined"):
    topic = str(topic or "").strip()
    if not topic:
        topic = "Motivation"

    clean_topic = topic.rstrip(" .,!?:;")

    try:
        duration = int(duration)
    except (ValueError, TypeError):
        duration = 30

    if duration not in (30, 45, 60):
        duration = 30

    style = str(style or "combined").lower()
    if style not in SCRIPT_STYLES:
        style = "combined"

    profile_name, profile = detect_profile(topic)
    count = detect_idea_count(topic)

    hook = choose_hook(profile, style)
    problem = random.choice(profile["problems"])
    cta = random.choice(profile["ctas"])

    ideas = build_ideas(profile_name, profile, count)

    if profile_name == "fashion":
        body_intro = (
            f"Looking for inspiration for {clean_topic}? "
            "These outfit combinations are easy to adapt to your own style."
        )
        ending = (
            "Choose the look that suits you best. "
            "Save this video so you can use these ideas later."
        )
    else:
        body_intro = (
            f"Let's look at {clean_topic}. "
            f"Here are {len(ideas)} practical ideas you can try."
        )
        ending = "Choose one idea and put it into practice today."

    body_parts = [body_intro, "Here are the ideas:"]

    for index, idea in enumerate(ideas, start=1):
        body_parts.append(
            f"{index}. {idea['voiceover']}"
        )

    body_parts.append(ending)
    body = "\n\n".join(body_parts)

    storyboard = build_storyboard(
        topic,
        duration,
        hook,
        problem,
        ideas,
        cta,
        profile
    )

    word_count = len(re.findall(r"\b[\w'-]+\b", body))
    estimated_voiceover_seconds = round(word_count / 2.5)

    return {
        "topic": clean_topic,
        "duration_seconds": duration,
        "style": style,
        "style_name": SCRIPT_STYLES[style],
        "hook": hook,
        "body": body,
        "cta": cta,
        "hashtags": make_hashtags(topic, profile),
        "idea_count": len(ideas),
        "storyboard": storyboard,
        "word_count": word_count,
        "estimated_voiceover_seconds": estimated_voiceover_seconds
    }


def print_script(script):
    print("\n--- MOTY VIDEO SCRIPT ---")
    print(f"Topic: {script['topic']}")
    print(f"Duration: {script['duration_seconds']} seconds")
    print(f"Style: {script['style_name']}")
    print(f"Ideas: {script['idea_count']}")
    print(f"Word count: {script['word_count']}")
    print(
        "Estimated voiceover: "
        f"{script['estimated_voiceover_seconds']} seconds"
    )

    print(f"\nHOOK:\n{script['hook']}")
    print(f"\nBODY:\n{script['body']}")
    print(f"\nCTA:\n{script['cta']}")
    print(f"\nHASHTAGS:\n{' '.join(script['hashtags'])}")

    print("\n--- VIDEO STORYBOARD ---")

    for scene in script["storyboard"]:
        print(
            f"\nScene {scene['scene']}: {scene['title']} "
            f"({scene['start_time']}-{scene['end_time']} sec)"
        )
        print(f"Voiceover: {scene['voiceover']}")
        print(f"Visual: {scene['visual']}")
        print(f"Screen text: {scene['screen_text']}")
        print(f"Transition: {scene['transition']}")


if __name__ == "__main__":
    example = generate_script(
        "5 stylish outfit ideas for everyday life",
        duration=30,
        style="combined"
    )
    print_script(example)
