
import re
import random


CONTENT_PROFILES = {
    "money": {
        "keywords": [
            "money", "finance", "budget", "saving", "wealth",
            "income", "rich", "financial", "expense"
        ],
        "hooks": [
            "Want to save more money? Start by avoiding this mistake.",
            "Your salary is not the only thing that determines your wealth.",
            "Three money habits that can improve your financial future."
        ],
        "problems": [
            "Many people earn money but never create a clear spending plan.",
            "Small daily expenses can quietly destroy your budget.",
            "Saving money becomes difficult when you spend first and plan later."
        ],
        "advice": [
            [
                "Track every expense for seven days.",
                "Separate needs from unnecessary spending.",
                "Save a fixed amount before spending the rest."
            ],
            [
                "Set a realistic weekly spending limit.",
                "Compare prices before making purchases.",
                "Transfer part of your income into savings."
            ],
            [
                "Cancel subscriptions you rarely use.",
                "Wait 24 hours before buying something unnecessary.",
                "Set a specific savings goal and monitor it."
            ]
        ],
        "ctas": [
            "Follow for practical money habits.",
            "Save this video and start improving your finances today.",
            "Follow for more simple ways to manage money."
        ],
        "hashtags": ["#moneytips", "#savingmoney", "#financialfreedom"]
    },

    "motivation": {
        "keywords": [
            "motivation", "discipline", "success", "mindset",
            "habits", "self growth", "self improvement", "confidence"
        ],
        "hooks": [
            "Your future depends on what you do consistently.",
            "Stop waiting for motivation. Start taking action.",
            "Three habits that can change the way you approach success."
        ],
        "problems": [
            "Many people wait for the perfect moment instead of starting.",
            "Without consistency, even the best goals remain dreams.",
            "Doubting yourself can stop you before you make progress."
        ],
        "advice": [
            [
                "Choose one clear goal.",
                "Work on it for at least 20 minutes every day.",
                "Measure your progress instead of waiting for perfection."
            ],
            [
                "Create a simple morning routine.",
                "Complete one difficult task before distractions.",
                "Keep promises you make to yourself."
            ],
            [
                "Break a big goal into smaller tasks.",
                "Focus on progress instead of comparing yourself to others.",
                "Review your achievements every week."
            ]
        ],
        "ctas": [
            "Follow for daily motivation and personal growth.",
            "Save this reminder and take action today.",
            "Follow if you are serious about improving yourself."
        ],
        "hashtags": ["#motivation", "#selfgrowth", "#mindset"]
    },

    "productivity": {
        "keywords": [
            "productivity", "time", "focus", "work",
            "routine", "planning", "procrastination"
        ],
        "hooks": [
            "Busy all day but still not finishing important tasks?",
            "Try these three habits to make better use of your time.",
            "The secret to productivity is not doing everything at once."
        ],
        "problems": [
            "Constant distractions make it difficult to finish important work.",
            "A long task list can hide the few things that really matter.",
            "Switching between tasks wastes attention and energy."
        ],
        "advice": [
            [
                "Write down your three most important tasks.",
                "Finish the hardest task before checking social media.",
                "Work in focused blocks and take short breaks."
            ],
            [
                "Plan tomorrow's tasks the evening before.",
                "Turn off notifications while working.",
                "Group similar tasks together."
            ],
            [
                "Set a time limit for each important task.",
                "Keep your workspace free of distractions.",
                "Take short breaks to maintain concentration."
            ]
        ],
        "ctas": [
            "Follow for smarter daily routines.",
            "Save these tips and try them tomorrow.",
            "Follow for more practical productivity advice."
        ],
        "hashtags": ["#productivity", "#timemanagement", "#focus"]
    },

    "business": {
        "keywords": [
            "business", "entrepreneur", "marketing", "customers",
            "sales", "startup", "online business"
        ],
        "hooks": [
            "Want to start a business? Avoid this beginner mistake.",
            "A good business starts with understanding your customer.",
            "Three steps to test a business idea before spending money."
        ],
        "problems": [
            "Many beginners create products before checking whether people need them.",
            "A business can struggle when it does not understand its customers.",
            "Spending too much before testing an idea increases risk."
        ],
        "advice": [
            [
                "Identify one real problem people have.",
                "Ask potential customers what they need.",
                "Test a simple solution before investing heavily."
            ],
            [
                "Choose a specific group of customers.",
                "Study what problems they are willing to pay to solve.",
                "Improve your offer using customer feedback."
            ],
            [
                "Start with a small test instead of a large launch.",
                "Calculate your costs before setting prices.",
                "Track sales and customer feedback."
            ]
        ],
        "ctas": [
            "Follow for practical business lessons.",
            "Save this video if you are building a business.",
            "Follow for more beginner-friendly business tips."
        ],
        "hashtags": ["#business", "#entrepreneurship", "#smallbusiness"]
    },

    "general": {
        "keywords": [],
        "hooks": [
            "Here are three practical ways to improve your daily life.",
            "One small change can make your daily routine better.",
            "Try these three simple steps to make progress."
        ],
        "problems": [
            "Small problems become bigger when we ignore them.",
            "Progress is difficult when we do not have a clear plan.",
            "Many people want change but do not know where to start."
        ],
        "advice": [
            [
                "Identify one thing you want to improve.",
                "Choose one simple action you can take today.",
                "Repeat it consistently and review your progress."
            ],
            [
                "Set one realistic goal for this week.",
                "Remove one distraction from your routine.",
                "Check your progress at the end of each day."
            ],
            [
                "Write down a problem you want to solve.",
                "Choose the smallest useful first step.",
                "Take action today instead of postponing it."
            ]
        ],
        "ctas": [
            "Follow for more practical daily advice.",
            "Save this video and try these steps.",
            "Follow for useful ideas and simple life lessons."
        ],
        "hashtags": ["#dailytips", "#personalgrowth", "#motymoney"]
    }
}


def detect_profile(topic):
    text = topic.lower()

    for profile_name, profile in CONTENT_PROFILES.items():
        if profile_name == "general":
            continue

        if any(keyword in text for keyword in profile["keywords"]):
            return profile_name, profile

    return "general", CONTENT_PROFILES["general"]


def make_hashtags(topic, profile):
    words = re.findall(r"[a-zA-Z0-9]+", topic.lower())

    topic_tags = [
        "#" + word for word in words if len(word) > 2
    ]

    tags = topic_tags[:3] + profile["hashtags"] + ["#motymoney"]

    return list(dict.fromkeys(tags))[:5]


def generate_script(topic="Motivation", duration=30):
    topic = str(topic).strip()

    if not topic:
        topic = "Motivation"

    if duration not in (30, 45, 60):
        duration = 30

    profile_name, profile = detect_profile(topic)

    hook = random.choice(profile["hooks"])
    problem = random.choice(profile["problems"])
    steps = random.choice(profile["advice"])
    cta = random.choice(profile["ctas"])

    if duration == 30:
        body = (
            f"Let's talk about: {topic}\n\n"
            f"THE PROBLEM:\n{problem}\n\n"
            f"THREE PRACTICAL STEPS:\n\n"
            f"1. {steps[0]}\n\n"
            f"2. {steps[1]}\n\n"
            f"3. {steps[2]}\n\n"
            f"Start today and stay consistent."
        )

    elif duration == 45:
        body = (
            f"Let's talk about: {topic}\n\n"
            f"THE PROBLEM:\n{problem}\n\n"
            f"THREE PRACTICAL STEPS:\n\n"
            f"1. {steps[0]}\n"
            f"This helps you understand where to begin.\n\n"
            f"2. {steps[1]}\n"
            f"Make this a regular part of your routine.\n\n"
            f"3. {steps[2]}\n"
            f"Small improvements can make a difference over time.\n\n"
            f"Start with one step today and keep going."
        )

    else:
        body = (
            f"Let's talk about: {topic}\n\n"
            f"THE PROBLEM:\n{problem}\n\n"
            f"THREE PRACTICAL STEPS:\n\n"
            f"1. {steps[0]}\n"
            f"Think about how you can apply this in your daily life. "
            f"Choose one small action and begin today.\n\n"
            f"2. {steps[1]}\n"
            f"Do not try to change everything at once. "
            f"Build a routine that you can realistically maintain.\n\n"
            f"3. {steps[2]}\n"
            f"Check your progress regularly. Learn from mistakes "
            f"and adjust your approach when necessary.\n\n"
            f"The important thing is to take action, remain patient "
            f"and keep improving one step at a time."
        )

    return {
        "topic": topic,
        "duration_seconds": duration,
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
    print_script(generate_script("How to save money"))
