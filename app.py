import os
import secrets
from urllib.parse import urlencode

import requests
from flask import Flask, redirect, request, session

app = Flask(__name__)

app.secret_key = os.getenv("FLASK_SECRET_KEY", "")

CLIENT_KEY = os.getenv("TIKTOK_CLIENT_KEY", "")
CLIENT_SECRET = os.getenv("TIKTOK_CLIENT_SECRET", "")
REDIRECT_URI = os.getenv("TIKTOK_REDIRECT_URI", "")


@app.route("/")
def home():
    return "Moty Money Bot OAuth server is running."


@app.route("/login")
def login():
    if not CLIENT_KEY or not REDIRECT_URI or not app.secret_key:
        return "Server configuration missing.", 500

    state = secrets.token_urlsafe(32)
    session["oauth_state"] = state

    params = {
        "client_key": CLIENT_KEY,
        "response_type": "code",
        "scope": "user.info.basic",
        "redirect_uri": REDIRECT_URI,
        "state": state,
    }

    url = "https://www.tiktok.com/v2/auth/authorize/?" + urlencode(params)
    return redirect(url)


@app.route("/callback")
def callback():
    returned_state = request.args.get("state")
    saved_state = session.pop("oauth_state", None)

    if not saved_state or returned_state != saved_state:
        return "Invalid state.", 400

    if request.args.get("error"):
        return "TikTok authorization was cancelled or denied.", 400

    code = request.args.get("code")

    if not code:
        return "Authorization code missing.", 400

    if not CLIENT_KEY or not CLIENT_SECRET or not REDIRECT_URI:
        return "Server configuration missing.", 500

    data = {
        "client_key": CLIENT_KEY,
        "client_secret": CLIENT_SECRET,
        "code": code,
        "grant_type": "authorization_code",
        "redirect_uri": REDIRECT_URI,
    }

    try:
        response = requests.post(
            "https://open.tiktokapis.com/v2/oauth/token/",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            data=data,
            timeout=30,
        )

        if response.status_code != 200:
            return "Token exchange failed.", 400

        return "TikTok authorization completed. Token received securely by server."

    except requests.RequestException:
        return "Connection error with TikTok.", 502


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", "5000")),
    )
