import os
import secrets
from urllib.parse import urlencode

import requests
from flask import Flask, redirect, request

app = Flask(__name__)

CLIENT_KEY = os.getenv("TIKTOK_CLIENT_KEY", "")
CLIENT_SECRET = os.getenv("TIKTOK_CLIENT_SECRET", "")
REDIRECT_URI = os.getenv("TIKTOK_REDIRECT_URI", "")

STATE = secrets.token_urlsafe(16)


@app.route("/")
def home():
    return "Moty Money Bot OAuth server is running."


@app.route("/login")
def login():
    if not CLIENT_KEY or not REDIRECT_URI:
        return "Missing TikTok configuration.", 500

    params = {
        "client_key": CLIENT_KEY,
        "response_type": "code",
        "scope": "user.info.basic",
        "redirect_uri": REDIRECT_URI,
        "state": STATE,
    }

    url = "https://www.tiktok.com/v2/auth/authorize/?" + urlencode(params)
    return redirect(url)


@app.route("/callback")
def callback():
    code = request.args.get("code")
    returned_state = request.args.get("state")

    if returned_state != STATE:
        return "Invalid state.", 400

    if not code:
        return "Authorization code missing.", 400

    data = {
        "client_key": CLIENT_KEY,
        "client_secret": CLIENT_SECRET,
        "code": code,
        "grant_type": "authorization_code",
        "redirect_uri": REDIRECT_URI,
    }

    response = requests.post(
        "https://open.tiktokapis.com/v2/oauth/token/",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data=data,
        timeout=30,
    )

    return response.text, response.status_code


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")))
