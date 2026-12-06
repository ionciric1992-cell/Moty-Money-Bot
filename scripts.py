
import re
import random


CONTENT_PROFILES = {
    "money": {
        "keywords": [
            "money", "finance", "budget", "saving", "wealth",
            "income", "rich", "financial", "expense"
        ],
        "hook": "If you want to improve your financial situation, stop doing this.",
        "problem": "Many people earn money but never build a plan for it.",
        "steps": [
            "Track every expense for seven days.",
            "Separate needs from unnecessary spending.",
            "Save a fixed amount before spending the rest."
        ],
        "cta": "Follow for practical money habits."
    },
    "motivation": {
        "keywords": [
            "motivation", "discipline", "success", "mindset",
            "habits", "self growth", "self improvement", "confidence"
        ],
        "hook": "Your future can change when you change what you do every day.",
        "problem": "Most people wait until they feel motivated before taking action.",
        "steps": [
            "Choose one clear goal.",
            "Work on it for at least 20 minutes every day.",
            "Measure your progress instead of waiting for perfection."
        ],
        "cta": "Follow for daily motivation and personal growth."
    },
    "productivity": {
        "keywords": [
            "productivity", "time", "focus", "work",
            "routine", "planning", "procrastination"
        ],
        "hook": "Feeling busy all day but getting nothing important done?",
        "problem": "The problem may not be a lack of time. It may be a lack of priorities.",
        "steps": [
            "Write down your three most important tasks.",
            "Finish the hardest task before checking social media.",
            "Work in focused blocks and take short breaks."
        ],
        "cta": "Follow for smarter daily routines."
    },
    "business": {
        "keywords": [
            "business", "entrepreneur", "marketing", "customers",
            "sales", "startup", "online business"
        ],
        "hook": "Want to start a business? Do not make this mistake.",
        "problem": "Many beginners build a product before understanding what customers need.",
        "steps": [
            "Identify one real problem people have.",
            "Ask potential customers what they need.",
            "Test a simple solution before investing heavily."
        ],
        "cta": "Follow for practical business lessons."
    },
    "general": {
        "keywords": [],
        "hook": "Here are three practical ways to improve your daily life.",
        "problem": "Small problems become bigger when we ignore them.",
        "steps": [
            "Identify one thing you want to improve.",
            "Choose one simple action you can take today.",
            "Repeat it consistently and review your progress."
        ],
        "cta": "Follow for more practical daily advice."
    }
}


def detect_profile(topic):
    text = topic.lower()

    for profile_name, profile in CONTENT_PROFILES.items():
        if profile_name == "general":
            continue

        if any(keyword in text for keyword in profile["keywords"]):
            return profile

    return CONTENT_PROFILES["general"]


def make_hashtags(topic, profile):
    words = re.findall(r"[a-zA-Z0-9]+", topic.lower())

    topic_tags = [
        word for word in words
        if len(word) > 2
    ]

    tags = []

    for word in topic_tags[:3]:
        tags.append("#" + word)

    profile_tags = {
        "money": ["#moneytips", "#financialfreedom"],
        "motivation": ["#motivation", "#selfgrowth"],
        "productivity": ["#productivity", "#timemanagement"],
        "business": ["#business", "#entrepreneurship"],
        "general": ["#dailytips", "#personalgrowth"]
    }

    profile_name = next(
        (
            name for name, data in CONTENT_PROFILES.items()
            if data is profile
        ),
        "general"
    )

    tags.extend(profile_tags[profile_name])
    tags.append("#motymoney")

    return list(dict.fromkeys(tags))[:5]


def generate_script(topic="Motivation"):
    topic = str(topic).strip()

    if not topic:
        topic = "Motivation"

    profile = detect_profile(topic)

    hook = profile["hook"]
    problem = profile["problem"]
    steps = profile["steps"]
    cta = profile["cta"]

    body = (
        f"Let's talk about {topic}. "
        f"{problem}\n\n"
        f"Here are three steps you can start using today:\n"
        f"1. {steps[0]}\n"
        f"2. {steps[1]}\n"
        f"3. {steps[2]}\n\n"
        f"Start small, stay consistent, and track your progress."
    )

    return {
        "topic": topic,
        "duration_seconds": 35,
        "hook": hook,
        "body": body,
        "cta": cta,
        "hashtags": make_hashtags(topic, profile)
    }


def print_script(script):
    print("\n--- MOTY VIDEO SCRIPT ---")
    print(f"Topic: {script['topic']}")
    print(f"Duration: {script['duration_seconds']} seconds")
    print(f"\nHOOK:\n{script['hook']}")
    print(f"\nBODY:\n{script['body']}")
    print(f"\nCTA:\n{script['cta']}")
    print(f"\nHASHTAGS:\n{' '.join(script['hashtags'])}")


if __name__ == "__main__":
    topics = [
        "How to save money",
        "Discipline beats motivation",
        "How to manage your time"
    ]

    for topic in topics:
        print_script(generate_script(topic))
