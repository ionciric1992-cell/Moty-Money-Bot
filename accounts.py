
import json
import os
from pathlib import Path


# ==================================================
# STORAGE CONFIGURATION
# ==================================================

DATA_DIR = Path(os.getenv("DATA_DIR", "/data"))
ACCOUNTS_FILE = DATA_DIR / "accounts.json"

# Previous location, used only to migrate existing accounts.
LEGACY_ACCOUNTS_FILE = Path(__file__).resolve().parent / "accounts.json"


# ==================================================
# INTERNAL HELPERS
# ==================================================

def _validate_account(account):
    """Return a normalized account dictionary."""

    if not isinstance(account, dict):
        return None

    username = str(account.get("username", "")).strip()
    niche = str(account.get("niche", "")).strip()
    goal = str(account.get("goal", "")).strip()

    if not username or not niche or not goal:
        return None

    return {
        "username": username,
        "niche": niche,
        "goal": goal,
        "active": bool(account.get("active", True)),
    }


def _read_accounts(path):
    """Read and validate accounts from a JSON file."""

    with open(path, "r", encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, list):
        raise ValueError("Accounts file must contain a JSON list.")

    result = []

    for item in data:
        account = _validate_account(item)

        if account is not None:
            result.append(account)

    return result


# ==================================================
# LOAD ACCOUNTS
# ==================================================

def load_accounts():
    """Load accounts from Railway persistent storage."""

    if ACCOUNTS_FILE.exists():
        try:
            return _read_accounts(ACCOUNTS_FILE)
        except (OSError, json.JSONDecodeError, ValueError) as error:
            raise RuntimeError(
                "Could not read saved accounts. "
                "The original file has not been overwritten."
            ) from error

    # Migrate accounts from the old location if present.
    if LEGACY_ACCOUNTS_FILE.exists():
        try:
            old_accounts = _read_accounts(LEGACY_ACCOUNTS_FILE)
            save_accounts(old_accounts)
            return old_accounts
        except (OSError, json.JSONDecodeError, ValueError) as error:
            raise RuntimeError(
                "Could not migrate the previous accounts file."
            ) from error

    return []


# ==================================================
# SAVE ACCOUNTS
# ==================================================

def save_accounts(accounts):
    """Save accounts safely to Railway persistent storage."""

    if not isinstance(accounts, list):
        raise ValueError("Accounts must be provided as a list.")

    normalized = []

    for item in accounts:
        account = _validate_account(item)

        if account is None:
            raise ValueError("An account contains missing or invalid fields.")

        normalized.append(account)

    # Prevent duplicate usernames.
    usernames = [item["username"].casefold() for item in normalized]

    if len(usernames) != len(set(usernames)):
        raise ValueError("Duplicate TikTok usernames are not allowed.")

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    temporary_file = DATA_DIR / "accounts.tmp"

    try:
        with open(temporary_file, "w", encoding="utf-8") as file:
            json.dump(
                normalized,
                file,
                indent=2,
                ensure_ascii=False
            )
            file.flush()
            os.fsync(file.fileno())

        os.chmod(temporary_file, 0o600)
        os.replace(temporary_file, ACCOUNTS_FILE)

    except OSError:
        if temporary_file.exists():
            temporary_file.unlink()
        raise


# ==================================================
# ADD ACCOUNT
# ==================================================

def add_account(username, niche, goal):
    """Add a new TikTok account."""

    username = str(username or "").strip()
    niche = str(niche or "").strip()
    goal = str(goal or "").strip()

    if not username or not niche or not goal:
        raise ValueError("Username, niche and goal are required.")

    current_accounts = load_accounts()

    if any(
        item["username"].casefold() == username.casefold()
        for item in current_accounts
    ):
        print(f"Account already exists: {username}")
        return False

    current_accounts.append({
        "username": username,
        "niche": niche,
        "goal": goal,
        "active": True,
    })

    save_accounts(current_accounts)

    print(f"Account added: {username}")
    return True


# ==================================================
# LIST ACCOUNTS
# ==================================================

def list_accounts():
    """Print all saved TikTok accounts."""

    current_accounts = load_accounts()

    if not current_accounts:
        print("No TikTok accounts configured.")
        return

    print("\n--- Moty Accounts ---")

    for account in current_accounts:
        print(
            f"Username: {account['username']} | "
            f"Niche: {account['niche']} | "
            f"Goal: {account['goal']} | "
            f"Active: {account['active']}"
        )


# ==================================================
# RUN DIRECTLY
# ==================================================

if __name__ == "__main__":
    list_accounts()
