import os
import secrets
from urllib.parse import urlencode

import requests
from flask import Flask, redirect, request, session

app = Flask(__name__)
app.secret_key = os.environ["FLASK_SECRET_KEY"]

CLIENT_KEY = os.environ["TIKTOK_CLIENT_KEY"]
CLIENT_SECRET = os.environ["TIKTOK_CLIENT_SECRET"]
REDIRECT_URI = os.environ["TIKTOK_REDIRECT_URI"]

@app.route("/")
def home():
    return '<a href="/oauth">Connect TikTok</a>'

@app.route("/oauth")
def oauth():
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
        return "Invalid state. Authorization rejected.", 400

    if request.args.get("error"):
        return "TikTok authorization failed: " + request.args.get(
            "error_description", request.args.get("error")
        )

    code = request.args.get("code")
    if not code:
        return "Authorization code missing.", 400

    response = requests.post(
        "https://open.tiktokapis.com/v2/oauth/token/",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data={
            "client_key": CLIENT_KEY,
            "client_secret": CLIENT_SECRET,
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": REDIRECT_URI,
        },
        timeout=30,
    )

    if response.status_code != 200:
        return "Token exchange failed: " + response.text, 400

    token_data = response.json()

    # Do not expose access tokens in the webpage.
    return (
        "TikTok authorization completed successfully. "
        "Token received by the server."
    )

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))
