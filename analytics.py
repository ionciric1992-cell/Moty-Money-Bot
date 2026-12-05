
import csv
import shutil
from pathlib import Path
from datetime import datetime, timezone

DATA_FILE = Path("/data/performance.csv")
LEGACY_DATA_FILE = Path("performance.csv")

HEADERS = [
    "date",
    "username",
    "topic",
    "views",
    "likes",
    "comments",
    "shares",
    "engagement",
]


def prepare_data_file():
    DATA_FILE.parent.mkdir(parents=True, exist_ok=True)

    # Preserve old statistics if the previous file still exists.
    if not DATA_FILE.exists() and LEGACY_DATA_FILE.exists():
        shutil.copy2(LEGACY_DATA_FILE, DATA_FILE)


def record_video(username, topic, views, likes, comments, shares):
    metrics = (views, likes, comments, shares)

    if any(
        not isinstance(value, int)
        or isinstance(value, bool)
        or value < 0
        for value in metrics
    ):
        raise ValueError("Metrics must be non-negative integers")

    if not username.strip() or not topic.strip():
        raise ValueError("Username and topic are required")

    prepare_data_file()

    file_needs_header = (
        not DATA_FILE.exists() or DATA_FILE.stat().st_size == 0
    )

    engagement = 0.0
    if views > 0:
        engagement = (likes + comments + shares) / views * 100

    with open(DATA_FILE, "a", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)

        if file_needs_header:
            writer.writerow(HEADERS)

        writer.writerow([
            datetime.now(timezone.utc).isoformat(),
            username,
            topic,
            views,
            likes,
            comments,
            shares,
            round(engagement, 2),
        ])


def load_performance():
    prepare_data_file()

    if not DATA_FILE.exists() or DATA_FILE.stat().st_size == 0:
        return []

    with open(DATA_FILE, newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        return list(reader)


def analyze_performance():
    rows = load_performance()

    if not rows:
        print("No performance data yet.")
        return []

    print("\n--- Moty Analytics ---")

    for row in rows:
        print(
            f"{row.get('username', 'Unknown')} | "
            f"{row.get('topic', 'Unknown')} | "
            f"{row.get('views', '0')} views | "
            f"{row.get('engagement', '0')}% engagement"
        )

    return rows


if __name__ == "__main__":
    analyze_performance()
