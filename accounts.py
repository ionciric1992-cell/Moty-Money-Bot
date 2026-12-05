import json
from pathlib import Path

ACCOUNTS_FILE = Path("/data/accounts.json")


def load_accounts():
    ACCOUNTS_FILE.parent.mkdir(parents=True, exist_ok=True)

    if not ACCOUNTS_FILE.exists():
        return []

    try:
        with open(ACCOUNTS_FILE, "r", encoding="utf-8") as file:
            data = json.load(file)

        return data if isinstance(data, list) else []

    except (OSError, json.JSONDecodeError):
        return []


def save_accounts(accounts):
    ACCOUNTS_FILE.parent.mkdir(parents=True, exist_ok=True)

    temporary_file = ACCOUNTS_FILE.with_suffix(".tmp")

    with open(temporary_file, "w", encoding="utf-8") as file:
        json.dump(accounts, file, indent=2, ensure_ascii=False)

    temporary_file.replace(ACCOUNTS_FILE)


def add_account(username, niche, goal):
    accounts = load_accounts()

    if any(
        a.get("username", "").lower() == username.lower()
        for a in accounts
    ):
        print(f"Account already exists: {username}")
        return

    accounts.append({
        "username": username,
        "niche": niche,
        "goal": goal,
        "active": True
    })

    save_accounts(accounts)
    print(f"Account added: {username}")


def list_accounts():
    accounts = load_accounts()

    if not accounts:
        print("No TikTok accounts configured.")
        return

    print("\n--- Moty Accounts ---")

    for account in accounts:
        print(
            f"Username: {account['username']} | "
            f"Niche: {account['niche']} | "
            f"Goal: {account['goal']} | "
            f"Active: {account['active']}"
        )


if __name__ == "__main__":
    list_accounts()
