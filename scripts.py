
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


SCRIPT_STYLES = {
    "practical": "Practical",
    "motivational": "Motivational",
    "intriguing": "Intriguing",
    "combined": "Combined",
}


def build_storyboard(topic, duration, hook, problem, steps, cta):
    scenes = [
        {
            "title": "HOOK",
            "voiceover": hook,
            "visual": f"Show an attention-grabbing shot related to {topic}.",
            "screen_text": "STOP SCROLLING",
            "transition": "Quick cut"
        },
        {
            "title": "THE PROBLEM",
            "voiceover": problem,
            "visual": f"Show a person experiencing a problem related to {topic}.",
            "screen_text": "THE PROBLEM",
            "transition": "Smooth cut"
        },
        {
            "title": "STEP 1",
            "voiceover": steps[0],
            "visual": f"Show a practical demonstration of: {steps[0]}",
            "screen_text": "STEP 1",
            "transition": "Quick cut"
        },
        {
            "title": "STEP 2",
            "voiceover": steps[1],
            "visual": f"Show a practical demonstration of: {steps[1]}",
            "screen_text": "STEP 2",
            "transition": "Quick cut"
        },
        {
            "title": "STEP 3",
            "voiceover": steps[2],
            "visual": f"Show a practical demonstration of: {steps[2]}",
            "screen_text": "STEP 3",
            "transition": "Smooth cut"
        },
        {
            "title": "CALL TO ACTION",
            "voiceover": cta,
            "visual": "Show the creator speaking directly to the camera.",
            "screen_text": "FOLLOW FOR MORE",
            "transition": "End screen"
        }
    ]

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
            "transition": scene["transition"]
        })

    return storyboard


def generate_script(topic="Motivation", duration=30, style="combined"):
    topic = str(topic).strip()

    if not topic:
        topic = "Motivation"

    try:
        duration = int(duration)
    except (ValueError, TypeError):
        duration = 30

    if duration not in (30, 45, 60):
        duration = 30

    if style not in SCRIPT_STYLES:
        style = "combined"

    profile_name, profile = detect_profile(topic)

    problem = random.choice(profile["problems"])
    steps = random.choice(profile["advice"])
    cta = random.choice(profile["ctas"])

    if style == "practical":
        hook = random.choice([
            f"Here are three practical ways to improve: {topic}.",
            f"Want better results with {topic}? Start with these steps.",
            f"Try these three simple actions for {topic}."
        ])

        explanations = [
            "Start with this action today.",
            "Make this a regular part of your routine.",
            "Review your progress and adjust when needed."
        ]

        ending = "Choose one step and put it into practice today."

    elif style == "motivational":
        hook = random.choice([
            f"Your progress with {topic} starts with one decision.",
            f"Do not wait for the perfect moment to improve {topic}.",
            "Small actions today can change your future."
        ])

        explanations = [
            "Believe that small progress is still progress.",
            "Stay consistent even when results take time.",
            "Keep going and learn from every experience."
        ]

        ending = "Your future is built by the actions you take today."

    elif style == "intriguing":
        hook = random.choice([
            f"Most people overlook this important detail about {topic}.",
            f"What if one small change could improve {topic}?",
            f"There is one mistake that can make {topic} much harder."
        ])

        explanations = [
            "This is where many people miss an opportunity.",
            "The result may be better than you expect.",
            "Pay attention to this step before moving forward."
        ]

        ending = "Try it and see what changes."

    else:
        hook = random.choice([
            f"Want to improve {topic}? Start with these three steps.",
            "One overlooked mistake could be holding you back.",
            f"Here is a simple way to make progress with {topic}."
        ])

        explanations = [
            "Start small and apply this in everyday life.",
            "Build a routine you can realistically maintain.",
            "Track your progress and keep improving."
        ]

        ending = "Take action today and keep moving forward."

    if duration == 30:
        body = (
            f"THE TOPIC:\n{topic}\n\n"
            f"THE PROBLEM:\n{problem}\n\n"
            f"THREE STEPS:\n\n"
            f"1. {steps[0]}\n\n"
            f"2. {steps[1]}\n\n"
            f"3. {steps[2]}\n\n"
            f"{ending}"
        )

    elif duration == 45:
        body = (
            f"THE TOPIC:\n{topic}\n\n"
            f"THE PROBLEM:\n{problem}\n\n"
            f"THREE PRACTICAL STEPS:\n\n"
            f"1. {steps[0]}\n"
            f"{explanations[0]}\n\n"
            f"2. {steps[1]}\n"
            f"{explanations[1]}\n\n"
            f"3. {steps[2]}\n"
            f"{explanations[2]}\n\n"
            f"{ending}"
        )

    else:
        body = (
            f"THE TOPIC:\n{topic}\n\n"
            f"THE PROBLEM:\n{problem}\n\n"
            f"WHY IT MATTERS:\n"
            f"Your daily decisions and habits can influence "
            f"the results you achieve over time.\n\n"
            f"THREE PRACTICAL STEPS:\n\n"
            f"1. {steps[0]}\n"
            f"{explanations[0]} "
            f"Think about how you can use this in your daily life.\n\n"
            f"2. {steps[1]}\n"
            f"{explanations[1]} "
            f"Give yourself time to build this habit.\n\n"
            f"3. {steps[2]}\n"
            f"{explanations[2]} "
            f"Learn from mistakes and adjust your approach.\n\n"
            f"{ending}"
        )

    storyboard = build_storyboard(
        topic,
        duration,
        hook,
        problem,
        steps,
        cta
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


def print_script(script):
    print("\n--- MOTY VIDEO SCRIPT ---")
    print(f"Topic: {script['topic']}")
    print(f"Duration: {script['duration_seconds']} seconds")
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
    print_script(generate_script("How to save money"))
