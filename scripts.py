
import re
import random


# ============================================================
# CONTENT PROFILES
# ============================================================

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
            "Want to look more stylish every day? Try these outfit ideas.",
            "Five easy outfit combinations worth saving.",
            "Not sure what to wear? Here are five everyday looks.",
            "Small styling changes can make a big difference."
        ],
        "problems": [
            "Having a full wardrobe does not always make choosing an outfit easier.",
            "Simple clothes can look repetitive without thoughtful combinations.",
            "Finding an outfit that feels stylish and comfortable can be challenging."
        ],
        "advice": [
            [
                "Pair a white shirt with well-fitted jeans for a clean everyday look.",
                "Add a blazer or structured jacket for a more polished outfit.",
                "Finish with comfortable shoes and minimal accessories."
            ],
            [
                "Start with neutral colors that are easy to combine.",
                "Add one statement piece to give the outfit personality.",
                "Keep accessories balanced so the look feels coordinated."
            ],
            [
                "Try layering a basic top with a cardigan or jacket.",
                "Combine different textures to add visual interest.",
                "Choose a comfortable fit that suits the occasion."
            ],
            [
                "Build an outfit around one favorite clothing piece.",
                "Use matching colors to create a coordinated appearance.",
                "Change shoes or accessories to create a different look."
            ],
            [
                "Try a simple monochrome outfit.",
                "Add a contrasting bag, belt, or accessory.",
                "Keep the overall look balanced and comfortable."
            ]
        ],
        "visuals": [
            "Show a full-body outfit shot in natural light.",
            "Show the clothing combination from front and side angles.",
            "Show a close-up of the fabric, shoes, or accessories.",
            "Show the finished outfit with a slow camera movement."
        ],
        "ctas": [
            "Save this video for your next outfit inspiration.",
            "Follow for more everyday outfit ideas and styling tips.",
            "Which look is your favorite? Comment below.",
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
            "Three simple ways to become more organized with money.",
            "Small spending habits can make a big difference."
        ],
        "problems": [
            "Small daily expenses can make it difficult to follow a budget.",
            "Saving becomes harder when spending is not planned.",
            "Without tracking expenses, it is easy to lose control of a budget."
        ],
        "advice": [
            [
                "Track your expenses for seven days.",
                "Separate essential spending from unnecessary purchases.",
                "Set a realistic savings goal."
            ],
            [
                "Create a weekly spending limit.",
                "Compare prices before buying.",
                "Review your spending at the end of each week."
            ],
            [
                "Review subscriptions you rarely use.",
                "Wait before making unnecessary purchases.",
                "Save a fixed amount whenever possible."
            ]
        ],
        "visuals": [
            "Show a person reviewing a simple budget.",
            "Show a close-up of a notebook or expense tracker.",
            "Show an example of comparing prices.",
            "Show a simple savings goal on screen."
        ],
        "ctas": [
            "Follow for practical money habits.",
            "Save this video and review your budget.",
            "Follow for more simple financial tips."
        ],
        "hashtags": [
            "#moneytips", "#savingmoney", "#budgeting",
            "#finance", "#motymoney"
        ]
    },

    "motivation": {
        "keywords": [
            "motivation", "discipline", "success", "mindset",
            "habits", "self growth", "self improvement", "confidence"
        ],
        "hooks": [
            "Small actions repeated consistently can change your routine.",
            "Stop waiting for the perfect moment. Start with one step.",
            "Three habits that can help you move forward."
        ],
        "problems": [
            "Waiting for the perfect moment can prevent people from starting.",
            "Large goals can feel difficult without a clear first step.",
            "Comparing progress with others can reduce confidence."
        ],
        "advice": [
            [
                "Choose one clear and realistic goal.",
                "Work on it for a short time every day.",
                "Review your progress instead of chasing perfection."
            ],
            [
                "Create a simple daily routine.",
                "Complete one important task before distractions.",
                "Keep realistic promises to yourself."
            ],
            [
                "Break a large goal into smaller tasks.",
                "Focus on your own progress.",
                "Review what you have achieved each week."
            ]
        ],
        "visuals": [
            "Show someone preparing for the day.",
            "Show a close-up of a written goal.",
            "Show a person completing a small task.",
            "Show a positive final moment."
        ],
        "ctas": [
            "Follow for daily motivation.",
            "Save this reminder and take one step today.",
            "Follow for more personal growth ideas."
        ],
        "hashtags": [
            "#motivation", "#selfgrowth", "#mindset",
            "#discipline", "#motymoney"
        ]
    },

    "productivity": {
        "keywords": [
            "productivity", "time management", "focus", "work",
            "routine", "planning", "procrastination", "organization"
        ],
        "hooks": [
            "Busy all day but still not finishing important tasks?",
            "Try these three ways to organize your day.",
            "Being productive is not about doing everything at once."
        ],
        "problems": [
            "Constant distractions make it difficult to finish important work.",
            "A long task list can hide the most important priorities.",
            "Switching between tasks can waste time and attention."
        ],
        "advice": [
            [
                "Write down your three most important tasks.",
                "Start with the task that matters most.",
                "Work in focused blocks and take short breaks."
            ],
            [
                "Plan tomorrow's tasks the evening before.",
                "Turn off unnecessary notifications.",
                "Group similar tasks together."
            ],
            [
                "Set a realistic time limit for each task.",
                "Keep your workspace organized.",
                "Review your progress at the end of the day."
            ]
        ],
        "visuals": [
            "Show a daily planner or calendar.",
            "Show someone organizing a workspace.",
            "Show a focused work session.",
            "Show completed tasks on a checklist."
        ],
        "ctas": [
            "Follow for smarter daily routines.",
            "Save these tips and try them tomorrow.",
            "Follow for practical productivity advice."
        ],
        "hashtags": [
            "#productivity", "#timemanagement", "#focus",
            "#dailyhabits", "#motymoney"
        ]
    },

    "business": {
        "keywords": [
            "business", "entrepreneur", "marketing", "customers",
            "sales", "startup", "online business"
        ],
        "hooks": [
            "Starting a business? Avoid this common beginner mistake.",
            "A good business starts with understanding customers.",
            "Three ways to test a business idea."
        ],
        "problems": [
            "Creating a product without understanding customer needs can be risky.",
            "A business can struggle without a clear target audience.",
            "Spending too much before testing an idea increases risk."
        ],
        "advice": [
            [
                "Identify one real problem customers have.",
                "Ask potential customers what they need.",
                "Test a simple solution before investing heavily."
            ],
            [
                "Choose a specific target audience.",
                "Research the problems they want to solve.",
                "Improve your offer using feedback."
            ],
            [
                "Start with a small test.",
                "Calculate your costs before setting prices.",
                "Review sales and customer feedback."
            ]
        ],
        "visuals": [
            "Show a person planning a business idea.",
            "Show a simple product or service demonstration.",
            "Show a customer feedback example.",
            "Show a completed planning checklist."
        ],
        "ctas": [
            "Follow for practical business lessons.",
            "Save this video if you are building a business.",
            "Follow for beginner-friendly business tips."
        ],
        "hashtags": [
            "#business", "#entrepreneurship", "#smallbusiness",
            "#businessideas", "#motymoney"
        ]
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
        "advice": [
            [
                "Identify one thing you want to improve.",
                "Choose one useful action you can take today.",
                "Review your progress regularly."
            ],
            [
                "Set one realistic goal for this week.",
                "Remove one distraction from your routine.",
                "Check your progress at the end of the day."
            ],
            [
                "Write down a problem you want to solve.",
                "Choose the smallest useful first step.",
                "Take action instead of postponing it."
            ]
        ],
        "visuals": [
            "Show the topic in a clear everyday setting.",
            "Show a close-up demonstrating the main point.",
            "Show the action being performed.",
            "Show the completed result."
        ],
        "ctas": [
            "Follow for more practical ideas.",
            "Save this video and try these steps.",
            "Follow for useful everyday tips."
        ],
        "hashtags": [
            "#dailytips", "#ideas", "#motymoney"
        ]
    }
}


# ============================================================
# PROFILE DETECTION
# ============================================================

def detect_profile(topic):
    text = str(topic).lower()
    scores = {}

    for profile_name, profile in CONTENT_PROFILES.items():
        if profile_name == "general":
            continue

        score = 0

        for keyword in profile["keywords"]:
            pattern = r"(?<!\w)" + re.escape(keyword) + r"(?!\w)"
            if re.search(pattern, text):
                score += 1

        scores[profile_name] = score

    if not scores or max(scores.values()) == 0:
        return "general", CONTENT_PROFILES["general"]

    best_profile = max(scores, key=scores.get)
    return best_profile, CONTENT_PROFILES[best_profile]


# ============================================================
# HASHTAGS
# ============================================================

def make_hashtags(topic, profile):
    tags = list(profile["hashtags"])

    topic_words = re.findall(r"[a-zA-Z0-9]+", str(topic).lower())

    for word in topic_words:
        if len(word) > 3:
            tag = "#" + word
            if tag not in tags:
                tags.append(tag)

    if "#motymoney" not in tags:
        tags.append("#motymoney")

    return list(dict.fromkeys(tags))[:5]


# ============================================================
# SCRIPT STYLES
# ============================================================

SCRIPT_STYLES = {
    "practical": "Practical",
    "motivational": "Motivational",
    "intriguing": "Intriguing",
    "combined": "Combined"
}


def choose_hook(profile, topic, style):
    if style == "practical":
        candidates = profile["hooks"]
    elif style == "motivational":
        candidates = [
            "Small changes can make your everyday style feel more confident.",
            "You do not need a completely new wardrobe to create a fresh look.",
            "Wear what makes you feel comfortable and confident."
        ] if profile is CONTENT_PROFILES["fashion"] else profile["hooks"]
    elif style == "intriguing":
        candidates = [
            "There is a simple detail that can change the whole look.",
            "Most people overlook this small styling detail.",
            "What happens when you combine simple pieces differently?"
        ] if profile is CONTENT_PROFILES["fashion"] else profile["hooks"]
    else:
        candidates = profile["hooks"]

    return random.choice(candidates)


# ============================================================
# STORYBOARD
# ============================================================

def build_storyboard(topic, duration, hook, problem, steps, cta, profile):
    if profile is CONTENT_PROFILES["fashion"]:
        visual_steps = [
            "Show the first outfit combination. Use a full-body shot and a close-up of the key clothing pieces.",
            "Show the second styling idea. Include a clear view of colors, fit, and accessories.",
            "Show the third look or a before-and-after outfit change."
        ]
        screen_steps = [
            "LOOK 1: EVERYDAY STYLE",
            "LOOK 2: ADD A LAYER",
            "LOOK 3: FINISH THE LOOK"
        ]
    else:
        visual_steps = profile["visuals"][:3]
        screen_steps = ["STEP 1", "STEP 2", "STEP 3"]

    scenes = [
        {
            "title": "HOOK",
            "voiceover": hook,
            "visual": profile["visuals"][0],
            "screen_text": "WATCH THESE IDEAS"
        },
        {
            "title": "INTRODUCTION",
            "voiceover": problem,
            "visual": profile["visuals"][1],
            "screen_text": "HERE IS THE IDEA"
        }
    ]

    for index in range(3):
        scenes.append({
            "title": f"STEP {index + 1}",
            "voiceover": steps[index],
            "visual": visual_steps[index],
            "screen_text": screen_steps[index]
        })

    scenes.append({
        "title": "CALL TO ACTION",
        "voiceover": cta,
        "visual": profile["visuals"][3],
        "screen_text": "FOLLOW FOR MORE"
    })

    scene_duration = duration / len(scenes)
    storyboard = []

    for index, scene in enumerate(scenes):
        start_time = round(index * scene_duration)
        end_time = round((index + 1) * scene_duration)

        storyboard.append({
            "scene": index + 1,
            "title": scene["title"],
            "start_time": start_time,
            "end_time": end_time,
            "voiceover": scene["voiceover"],
            "visual": scene["visual"],
            "screen_text": scene["screen_text"],
            "transition": (
                "End screen" if index == 5
                else "Quick cut" if index in (0, 2, 3)
                else "Smooth cut"
            )
        })

    return storyboard


# ============================================================
# SCRIPT GENERATION
# ============================================================

def generate_script(topic="Motivation", duration=30, style="combined"):
    topic = str(topic or "").strip()

    if not topic:
        topic = "Motivation"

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

    hook = choose_hook(profile, topic, style)
    problem = random.choice(profile["problems"])
    steps = random.choice(profile["advice"])
    cta = random.choice(profile["ctas"])

    if profile_name == "fashion":
        body_intro = (
            f"Looking for inspiration for {topic.lower()}? "
            "You can create fresh everyday looks by combining "
            "simple clothing pieces thoughtfully."
        )
        ending = (
            "Choose the look you like most, adapt it to your own style, "
            "and save this video for inspiration."
        )
    else:
        body_intro = (
            f"Let's look at {topic.lower()} and three practical ideas "
            "you can try."
        )
        ending = (
            "Choose one idea and put it into practice today."
        )

    body_parts = [
        body_intro,
        "Here are three ideas:"
    ]

    for index, step in enumerate(steps, start=1):
        body_parts.append(f"{index}. {step}")

    if duration >= 45:
        body_parts.append(
            "Take inspiration from these ideas and adapt them "
            "to your own needs and preferences."
        )

    if duration >= 60:
        body_parts.append(
            "Remember that small, thoughtful changes can make "
            "your everyday routine more enjoyable."
        )

    body_parts.append(ending)

    body = "\n\n".join(body_parts)

    storyboard = build_storyboard(
        topic,
        duration,
        hook,
        problem,
        steps,
        cta,
        profile
    )

    return {
        "topic": topic,
        "duration_seconds": duration,
        "style": style,
        "style_name": SCRIPT_STYLES[style],
        "hook": hook,
        "body": body,
        "cta": cta,
        "hashtags": make_hashtags(topic, profile),
        "storyboard": storyboard
    }


# ============================================================
# CONSOLE OUTPUT
# ============================================================

def print_script(script):
    print("\n--- MOTY VIDEO SCRIPT ---")
    print(f"Topic: {script['topic']}")
    print(f"Duration: {script['duration_seconds']} seconds")
    print(f"Style: {script['style_name']}")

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
