
import json
import os
from pathlib import Path

DATA_DIR = Path("/data")
ACCOUNTS_FILE = DATA_DIR / "accounts.json"
OLD_ACCOUNTS_FILE = Path("accounts.json")


def load_accounts():
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    # Однократный перенос старого файла, если он ещё существует
    if not ACCOUNTS_FILE.exists() and OLD_ACCOUNTS_FILE.exists():
        try:
            with open(OLD_ACCOUNTS_FILE, "r", encoding="utf-8") as file:
                old_data = json.load(file)

            if isinstance(old_data, list):
                save_accounts(old_data)
        except (OSError, json.JSONDecodeError):
            return []

    if not ACCOUNTS_FILE.exists():
        return []

    try:
        with open(ACCOUNTS_FILE, "r", encoding="utf-8") as file:
            data = json.load(file)

        return data if isinstance(data, list) else []

    except (OSError, json.JSONDecodeError):
        return []


def save_accounts(accounts):
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    temporary_file = DATA_DIR / "accounts.tmp"

    with open(temporary_file, "w", encoding="utf-8") as file:
        json.dump(accounts, file, indent=2, ensure_ascii=False)

    os.replace(temporary_file, ACCOUNTS_FILE)


def add_account(username, niche, goal):
    accounts = load_accounts()

    username = username.strip()

    if any(
        item.get("username", "").lower() == username.lower()
        for item in accounts
    ):
        print(f"Account already exists: {username}")
        return

    accounts.append({
        "username": username,
        "niche": niche.strip(),
        "goal": goal.strip(),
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
            f"Username: {account.get('username', '')} | "
            f"Niche: {account.get('niche', '')} | "
            f"Goal: {account.get('goal', '')} | "
            f"Active: {account.get('active', True)}"
        )


if __name__ == "__main__":
    list_accounts()
