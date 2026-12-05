
import os
import secrets
from urllib.parse import urlencode

import requests
from flask import (
    Flask,
    redirect,
    request,
    session,
    render_template_string,
    flash,
    get_flashed_messages,
)
from markupsafe import Markup

import config
import ideas
import scripts
import analytics
import accounts


app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "")

CLIENT_KEY = os.getenv("TIKTOK_CLIENT_KEY", "")
CLIENT_SECRET = os.getenv("TIKTOK_CLIENT_SECRET", "")
REDIRECT_URI = os.getenv("TIKTOK_REDIRECT_URI", "")


BASE = """
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{ title }} - Moty Money Bot</title>
<style>
body {
    font-family: Arial, sans-serif;
    background: #111827;
    color: #f9fafb;
    margin: 0;
    padding: 20px;
}
.container {
    max-width: 850px;
    margin: auto;
}
h1 {
    color: #a78bfa;
}
nav {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    margin: 20px 0;
}
nav a, .button {
    background: #6d28d9;
    color: white;
    padding: 11px 15px;
    border-radius: 8px;
    text-decoration: none;
    border: 0;
    cursor: pointer;
}
.card {
    background: #1f2937;
    padding: 18px;
    border-radius: 12px;
    margin: 14px 0;
}
input, select {
    display: block;
    width: 100%;
    box-sizing: border-box;
    padding: 12px;
    margin: 9px 0 15px;
    border-radius: 7px;
    border: 1px solid #4b5563;
    background: #111827;
    color: white;
}
button {
    font-size: 15px;
}
table {
    width: 100%;
    border-collapse: collapse;
}
td, th {
    padding: 9px;
    border-bottom: 1px solid #4b5563;
}
.small {
    color: #9ca3af;
}
</style>
</head>
<body>
<div class="container">
<h1>Moty Money Bot</h1>
<nav>
<a href="/">Home</a>
<a href="/ideas">Ideas</a>
<a href="/scripts">Scripts</a>
<a href="/accounts">Accounts</a>
<a href="/analytics">Analytics</a>
<a href="/login">TikTok Login</a>
</nav>
{{ content|safe }}
</div>
</body>
</html>
"""


def page(title, template, **context):
    content = render_template_string(template, **context)
    return render_template_string(
        BASE,
        title=title,
        content=Markup(content)
    )


@app.route("/")
def home():
    return page(
        "Dashboard",
        """
        <div class="card">
            <h2>Welcome to Moty Money Bot</h2>
            <p>Content planning and TikTok account management.</p>
            <p>Account: {{ username }}</p>
            <p>Ideas per day: {{ ideas_count }}</p>
            <p>Scripts per day: {{ scripts_count }}</p>
            <p>Automatic posting: <strong>DISABLED</strong></p>
        </div>

        <div class="card">
            <h3>Choose a function</h3>
            <p>
                Generate content ideas, prepare video scripts,
                manage accounts and record video statistics.
            </p>
        </div>
        """,
        username=config.TIKTOK_USERNAME,
        ideas_count=config.IDEAS_PER_DAY,
        scripts_count=config.SCRIPTS_PER_DAY
    )


@app.route("/ideas", methods=["GET", "POST"])
def ideas_page():
    result = []
    selected_category = ""

    if request.method == "POST":
        selected_category = request.form.get("category", "")

        try:
            count = int(request.form.get("count", "5"))
            count = max(1, min(count, 50))

            result = ideas.generate_ideas(
                count,
                selected_category or None
            )
        except ValueError:
            result = []

    return page(
        "Content Ideas",
        """
        <div class="card">
            <h2>Content Ideas</h2>

            <form method="POST">
                <label>Category</label>

                <select name="category">
                    <option value="">All categories</option>

                    {% for category in categories %}
                    <option value="{{ category }}"
                    {% if category == selected %}selected{% endif %}>
                        {{ category }}
                    </option>
                    {% endfor %}
                </select>

                <label>Number of ideas</label>
                <input
                    type="number"
                    name="count"
                    value="5"
                    min="1"
                    max="50"
                >

                <button class="button">Generate Ideas</button>
            </form>
        </div>

        {% if result %}
        <div class="card">
            <h3>Your ideas</h3>
            <ol>
                {% for idea in result %}
                <li>{{ idea }}</li>
                {% endfor %}
            </ol>
        </div>
        {% endif %}
        """,
        categories=ideas.get_categories(),
        result=result,
        selected=selected_category
    )


@app.route("/scripts", methods=["GET", "POST"])
def scripts_page():
    result = None

    if request.method == "POST":
        topic = request.form.get("topic", "").strip()
        result = scripts.generate_script(
            topic or "Motivation"
        )

    return page(
        "Video Scripts",
        """
        <div class="card">
            <h2>Video Script Generator</h2>

            <form method="POST">
                <label>Video topic</label>

                <input
                    name="topic"
                    placeholder="Enter video topic"
                    required
                >

                <button class="button">Generate Script</button>
            </form>
        </div>

        {% if result %}
        <div class="card">
            <h3>{{ result.topic }}</h3>

            <p>
                <strong>Duration:</strong>
                {{ result.duration_seconds }} seconds
            </p>

            <p>
                <strong>HOOK:</strong><br>
                {{ result.hook }}
            </p>

            <p>
                <strong>BODY:</strong><br>
                {{ result.body }}
            </p>

            <p>
                <strong>CTA:</strong><br>
                {{ result.cta }}
            </p>

            <p>
                <strong>HASHTAGS:</strong><br>
                {{ result.hashtags|join(" ") }}
            </p>
        </div>
        {% endif %}
        """,
        result=result
    )


@app.route("/accounts", methods=["GET", "POST"])
def accounts_page():
    message = ""

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        niche = request.form.get("niche", "").strip()
        goal = request.form.get("goal", "").strip()

        if not username or not niche or not goal:
            message = "Please complete all fields."
        else:
            current = accounts.load_accounts()

            if any(
                item.get("username", "").lower() == username.lower()
                for item in current
            ):
                message = "This account already exists."
            else:
                current.append({
                    "username": username,
                    "niche": niche,
                    "goal": goal,
                    "active": True
                })

                accounts.save_accounts(current)
                message = "Account added successfully."

    account_list = accounts.load_accounts()

    return page(
        "Accounts",
        """
        <div class="card">
            <h2>Add TikTok Account</h2>

            <form method="POST">
                <label>Username</label>
                <input
                    name="username"
                    placeholder="@username"
                    required
                >

                <label>Niche</label>
                <input
                    name="niche"
                    placeholder="Motivation"
                    required
                >

                <label>Goal</label>
                <input
                    name="goal"
                    placeholder="Grow audience"
                    required
                >

                <button class="button">Add Account</button>
            </form>

            <p>{{ message }}</p>
        </div>

        <div class="card">
            <h2>Saved Accounts</h2>

            {% if account_list %}
                {% for account in account_list %}
                <p>
                    <strong>{{ account.username }}</strong><br>
                    Niche: {{ account.niche }}<br>
                    Goal: {{ account.goal }}<br>
                    Active: {{ account.active }}
                </p>
                {% endfor %}
            {% else %}
                <p>No accounts configured yet.</p>
            {% endif %}
        </div>
        """,
        message=message,
        account_list=account_list
    )


@app.route("/analytics", methods=["GET", "POST"])
def analytics_page():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        topic = request.form.get("topic", "").strip()

        try:
            views = int(request.form.get("views", "0"))
            likes = int(request.form.get("likes", "0"))
            comments = int(request.form.get("comments", "0"))
            shares = int(request.form.get("shares", "0"))

            if not username or not topic:
                raise ValueError(
                    "Username and topic are required."
                )

            analytics.record_video(
                username,
                topic,
                views,
                likes,
                comments,
                shares
            )

            flash(
                "Statistics saved successfully.",
                "success"
            )

        except ValueError as error:
            flash(str(error), "error")

        return redirect("/analytics")

    rows = analytics.load_performance()
    messages = get_flashed_messages(with_categories=True)

    return page(
        "Analytics",
        """
        <div class="card">
            <h2>Record Video Statistics</h2>

            <form method="POST">
                <label>TikTok username</label>
                <input
                    name="username"
                    placeholder="@username"
                    required
                >

                <label>Video topic</label>
                <input
                    name="topic"
                    placeholder="Video topic"
                    required
                >

                <label>Views</label>
                <input
                    type="number"
                    name="views"
                    min="0"
                    required
                >

                <label>Likes</label>
                <input
                    type="number"
                    name="likes"
                    min="0"
                    required
                >

                <label>Comments</label>
                <input
                    type="number"
                    name="comments"
                    min="0"
                    required
                >

                <label>Shares</label>
                <input
                    type="number"
                    name="shares"
                    min="0"
                    required
                >

                <button class="button">Save Statistics</button>
            </form>

            {% for category, message in messages %}
            <p>{{ message }}</p>
            {% endfor %}
        </div>

        <div class="card">
            <h2>Performance History</h2>

            {% if rows %}
            <table>
                <tr>
                    <th>Username</th>
                    <th>Topic</th>
                    <th>Views</th>
                    <th>Engagement</th>
                </tr>

                {% for row in rows %}
                <tr>
                    <td>{{ row.username }}</td>
                    <td>{{ row.topic }}</td>
                    <td>{{ row.views }}</td>
                    <td>{{ row.engagement }}%</td>
                </tr>
                {% endfor %}
            </table>
            {% else %}
            <p>No performance data yet.</p>
            {% endif %}
        </div>
        """,
        messages=messages,
        rows=rows
    )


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

    url = (
        "https://www.tiktok.com/v2/auth/authorize/?"
        + urlencode(params)
    )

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
            headers={
                "Content-Type": "application/x-www-form-urlencoded"
            },
            data=data,
            timeout=30,
        )

        if response.status_code != 200:
            return "Token exchange failed.", 400

        token_data = response.json()

        if not token_data.get("access_token"):
            return "TikTok did not return an access token.", 400

        return """
        <h2>TikTok authorization completed.</h2>
        <p>Token received by server.</p>
        <p><a href="/">Return to Moty Money Bot</a></p>
        """

    except (requests.RequestException, ValueError):
        return "Connection or response error with TikTok.", 502


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", "5000")),
    )
