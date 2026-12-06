
import random

CONTENT_CATEGORIES = [
    "Fashion",
    "Outfit Inspiration",
    "Casual Style",
    "Street Style",
    "Daily Looks",
    "Beauty and Style",
    "Lifestyle",
    "Fashion Trends",
    "Elegant Style",
    "Accessories",
]

IDEAS = {
    "Fashion": [
        "Simple outfits that look elegant",
        "How to create a stylish everyday look",
        "Fashion details that make an outfit stand out",
        "How to combine basic clothing pieces",
        "Timeless fashion ideas",
    ],
    "Outfit Inspiration": [
        "One outfit for a casual day",
        "How to style jeans in different ways",
        "A simple outfit with a stylish touch",
        "Everyday outfit inspiration",
        "How to create a balanced look",
    ],
    "Casual Style": [
        "Comfortable clothes that look stylish",
        "Casual outfits for everyday life",
        "How to make simple clothes look fashionable",
        "Relaxed style inspiration",
        "Everyday looks with jeans",
    ],
    "Street Style": [
        "Street style outfit inspiration",
        "Simple urban fashion looks",
        "How to create a modern streetwear look",
        "Everyday street fashion",
        "Casual street style ideas",
    ],
    "Daily Looks": [
        "A look for today",
        "Simple daily outfit inspiration",
        "What makes an everyday outfit attractive",
        "A comfortable look for a busy day",
        "Everyday fashion details",
    ],
    "Beauty and Style": [
        "Small details that complete an outfit",
        "How accessories change a look",
        "Simple ways to look polished",
        "Style and confidence",
        "The beauty of a simple look",
    ],
    "Lifestyle": [
        "Little moments of everyday life",
        "Simple lifestyle inspiration",
        "Everyday elegance",
        "A beautiful and relaxed day",
        "Finding your personal style",
    ],
    "Fashion Trends": [
        "Fashion trends worth exploring",
        "Modern outfit inspiration",
        "How to adapt trends to your style",
        "Fashion details to notice",
        "Current casual style ideas",
    ],
    "Elegant Style": [
        "Simple elegance in everyday outfits",
        "How to create an elegant look",
        "Less is more in fashion",
        "Classic pieces for a polished outfit",
        "Elegant details that matter",
    ],
    "Accessories": [
        "Accessories that transform an outfit",
        "How to choose accessories",
        "Simple details that make a difference",
        "Matching accessories with everyday clothes",
        "Finishing touches for a stylish look",
    ],
}


def generate_ideas(count=5, category=None):
    if count <= 0:
        return []

    if category and category in IDEAS:
        pool = IDEAS[category]
    else:
        pool = [
            idea
            for category_ideas in IDEAS.values()
            for idea in category_ideas
        ]

    if count <= len(pool):
        return random.sample(pool, count)

    result = []

    while len(result) < count:
        result.extend(random.sample(pool, len(pool)))

    return result[:count]


def get_categories():
    return CONTENT_CATEGORIES.copy()


if __name__ == "__main__":
    for index, idea in enumerate(generate_ideas(10), 1):
        print(f"{index}. {idea}")
