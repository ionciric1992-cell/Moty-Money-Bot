import os
import json
import time
import secrets
import subprocess
from pathlib import Path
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
    send_file,
)
from markupsafe import Markup

import config
import ideas
import scripts
import analytics
import accounts
import video_upload
import ai_video
import ai_creative
import ai_scene_render
import ai_scene_assembly
import video_editor
from auth import register_auth


# ==================================================
# APPLICATION CONFIGURATION
# ==================================================

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "")

app.config.update(
    SESSION_COOKIE_SECURE=True,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    MAX_CONTENT_LENGTH=450 * 1024 * 1024,
)

register_auth(app)

CLIENT_KEY = os.getenv("TIKTOK_CLIENT_KEY", "")
CLIENT_SECRET = os.getenv("TIKTOK_CLIENT_SECRET", "")
REDIRECT_URI = os.getenv("TIKTOK_REDIRECT_URI", "")

DATA_DIR = Path(os.getenv("APP_DATA_DIR", "/data"))
TOKEN_FILE = DATA_DIR / "tiktok_tokens.json"

TOKEN_URL = "https://open.tiktokapis.com/v2/oauth/token/"
AUTHORIZE_URL = "https://www.tiktok.com/v2/auth/authorize/"
PROFILE_URL = "https://open.tiktokapis.com/v2/user/info/"



# ==================================================
# TOKEN STORAGE
# ==================================================

def load_tokens():
    if not TOKEN_FILE.exists():
        return {}

    try:
        with open(TOKEN_FILE, "r", encoding="utf-8") as file:
            data = json.load(file)
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        app.logger.exception("Could not read token file")
        return {}


def save_tokens(token_data):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    existing = load_tokens()

    saved = {
        "access_token": token_data.get(
            "access_token", existing.get("access_token")
        ),
        "refresh_token": token_data.get(
            "refresh_token", existing.get("refresh_token")
        ),
        "open_id": token_data.get("open_id", existing.get("open_id")),
        "scope": token_data.get("scope", existing.get("scope", "")),
        "expires_at": (
            int(time.time()) + int(token_data["expires_in"])
            if token_data.get("expires_in")
            else existing.get("expires_at", 0)
        ),
        "refresh_expires_at": (
            int(time.time()) + int(token_data["refresh_expires_in"])
            if token_data.get("refresh_expires_in")
            else existing.get("refresh_expires_at", 0)
        ),
        "saved_at": int(time.time()),
    }

    temporary_file = DATA_DIR / "tiktok_tokens.tmp"
    with open(temporary_file, "w", encoding="utf-8") as file:
        json.dump(saved, file, indent=2)

    os.chmod(temporary_file, 0o600)
    os.replace(temporary_file, TOKEN_FILE)
    return saved


def token_is_valid():
    tokens = load_tokens()
    if not tokens.get("access_token"):
        return False
    return int(tokens.get("expires_at", 0)) > int(time.time()) + 60


# ==================================================
# REFRESH TIKTOK TOKEN
# ==================================================

def refresh_tiktok_token():
    tokens = load_tokens()
    refresh_token = tokens.get("refresh_token")

    if not refresh_token:
        return False, "No refresh token is saved."

    if not CLIENT_KEY or not CLIENT_SECRET:
        return False, "TikTok credentials are missing."

    refresh_expiry = tokens.get("refresh_expires_at", 0)
    if refresh_expiry and int(refresh_expiry) <= int(time.time()):
        return False, "Refresh token has expired. Please log in again."

    data = {
        "client_key": CLIENT_KEY,
        "client_secret": CLIENT_SECRET,
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
    }

    try:
        response = requests.post(
            TOKEN_URL,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            data=data,
            timeout=30,
        )
        result = response.json()

        if not response.ok or not result.get("access_token"):
            app.logger.error(
                "TikTok token refresh failed. HTTP status: %s",
                response.status_code,
            )
            return False, "TikTok token refresh failed."

        save_tokens(result)
        return True, "TikTok token refreshed and saved."

    except (requests.RequestException, ValueError, OSError):
        app.logger.exception("TikTok token refresh error")
        return False, "Connection or storage error during token refresh."


# ==================================================
# HTML LAYOUT
# ==================================================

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
.container { max-width: 850px; margin: auto; }
h1 { color: #a78bfa; }
nav { display: flex; flex-wrap: wrap; gap: 10px; margin: 20px 0; }
nav a, .button {
    background: #6d28d9;
    color: white;
    padding: 11px 15px;
    border-radius: 8px;
    text-decoration: none;
    border: 0;
    cursor: pointer;
    display: inline-block;
}
.card {
    background: #1f2937;
    padding: 18px;
    border-radius: 12px;
    margin: 14px 0;
    overflow-wrap: anywhere;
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
button { font-size: 15px; }
table { width: 100%; border-collapse: collapse; }
td, th { padding: 9px; border-bottom: 1px solid #4b5563; text-align: left; }
.small { color: #9ca3af; }
.avatar { width: 110px; height: 110px; object-fit: cover; border-radius: 50%; }
.file-item { background: #111827; padding: 14px; border-radius: 9px; margin: 12px 0; }
.message { padding: 10px; border-radius: 8px; background: #374151; margin: 10px 0; }
.analysis { white-space: pre-wrap; line-height: 1.6; overflow-wrap: anywhere; }
</style>
</head>
<body>
<div class="container">
<h1>Moty Money Bot</h1>
<nav>
<a href="/">Home</a>
<a href="/ideas">Ideas</a>
<a href="/scripts">Scripts</a>
<a href="/video-studio">Video Studio</a>
<a href="/video-studio/creative-brief">AI Creative Studio</a>
<a href="/accounts">Accounts</a>
<a href="/analytics">Analytics</a>
<a href="/login">TikTok Login</a>
<a href="/token-status">Token Status</a>
<a href="/tiktok-profile">TikTok Profile</a>
<form method="POST" action="/app-logout" style="display:inline; margin:0;">
    <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
    <button class="button" type="submit">Log out</button>
</form>
</nav>
{{ content|safe }}
</div>
</body>
</html>
"""


def page(title, template, **context):
    content = render_template_string(template, **context)
    return render_template_string(
        BASE, title=title, content=Markup(content)
    )


# ==================================================
# HOME
# ==================================================

@app.route("/")
def home():
    connected = bool(load_tokens().get("access_token"))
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
            <p>TikTok connection:
                <strong>{{ "TOKEN SAVED" if connected else "NOT CONNECTED" }}</strong>
            </p>
        </div>
        <div class="card">
            <h3>Choose a function</h3>
            <p>Generate content ideas, prepare video scripts, upload media,
            manage accounts and record statistics.</p>
        </div>
        """,
        username=config.TIKTOK_USERNAME,
        ideas_count=config.IDEAS_PER_DAY,
        scripts_count=config.SCRIPTS_PER_DAY,
        connected=connected,
    )


# ==================================================
# CONTENT IDEAS
# ==================================================

@app.route("/ideas", methods=["GET", "POST"])
def ideas_page():
    result = []
    selected_category = ""

    if request.method == "POST":
        selected_category = request.form.get("category", "")
        try:
            count = int(request.form.get("count", "5"))
            count = max(1, min(count, 50))
            result = ideas.generate_ideas(count, selected_category or None)
        except (ValueError, TypeError):
            result = []

    return page(
        "Content Ideas",
        """
        <div class="card">
            <h2>Content Ideas</h2>
            <form method="POST">
                <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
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
                <input type="number" name="count" value="5" min="1" max="50">
                <button class="button">Generate Ideas</button>
            </form>
        </div>
        {% if result %}
        <div class="card">
            <h3>Your ideas</h3>
            <ol>{% for idea in result %}<li>{{ idea }}</li>{% endfor %}</ol>
        </div>
        {% endif %}
        """,
        categories=ideas.get_categories(),
        result=result,
        selected=selected_category,
    )


# ==================================================
# VIDEO SCRIPTS
# ==================================================


@app.route("/scripts", methods=["GET", "POST"])
def scripts_page():
    result = None
    selected_duration = 30
    selected_style = "combined"

    if request.method == "POST":
        topic = request.form.get("topic", "").strip()

        try:
            selected_duration = int(request.form.get("duration", "30"))
            if selected_duration not in (30, 45, 60):
                selected_duration = 30

            selected_style = request.form.get("style", "combined")
            if selected_style not in (
                "practical", "motivational", "intriguing", "combined"
            ):
                selected_style = "combined"

            if topic:
                result = scripts.generate_script(
                    topic, selected_duration, selected_style
                )

        except (ValueError, TypeError):
            selected_duration = 30
            selected_style = "combined"

    return page(
        "Video Scripts",
        """
        <div class="card">
            <h2>Video Script Generator</h2>

            <form method="POST">
                <input type="hidden" name="csrf_token"
                       value="{{ csrf_token() }}">

                <label>Video topic</label>
                <input name="topic"
                       placeholder="Enter video topic"
                       value="{{ request.form.get('topic', '') }}"
                       required>

                <label>Video duration</label>
                <select name="duration">
                    <option value="30" {% if selected_duration == 30 %}selected{% endif %}>30 seconds</option>
                    <option value="45" {% if selected_duration == 45 %}selected{% endif %}>45 seconds</option>
                    <option value="60" {% if selected_duration == 60 %}selected{% endif %}>60 seconds</option>
                </select>

                <label>Script style</label>
                <select name="style">
                    <option value="practical" {% if selected_style == "practical" %}selected{% endif %}>Practical — useful tips</option>
                    <option value="motivational" {% if selected_style == "motivational" %}selected{% endif %}>Motivational — inspiration</option>
                    <option value="intriguing" {% if selected_style == "intriguing" %}selected{% endif %}>Intriguing — curiosity</option>
                    <option value="combined" {% if selected_style == "combined" %}selected{% endif %}>Combined — mixed style</option>
                </select>

                <button class="button">Generate Script</button>
            </form>
        </div>

        {% if result %}
        <div class="card">
            <h2>Generated Video Script</h2>
            <h3>{{ result.topic }}</h3>
            <p><strong>Duration:</strong> {{ result.duration_seconds }} seconds</p>
            <p><strong>Style:</strong> {{ result.style_name }}</p>

            <p><strong>HOOK:</strong></p>
            <p>{{ result.hook }}</p>

            <p><strong>BODY:</strong></p>
            <div style="white-space: pre-line;">{{ result.body }}</div>

            <p><strong>CALL TO ACTION:</strong></p>
            <p>{{ result.cta }}</p>

            <p><strong>HASHTAGS:</strong></p>
            <p>{{ result.hashtags }}</p>
        </div>

        <div class="card">
            <h2>Video Storyboard</h2>

            {% if result.storyboard %}
                {% for scene in result.storyboard %}
                <div class="file-item">
                    <h3>Scene {{ scene.scene }}: {{ scene.title }}</h3>

                    <p><strong>Time:</strong>
                    {{ scene.time }}</p>

                    <p><strong>Voiceover:</strong><br>
                    {{ scene.voiceover }}</p>

                    <p><strong>Visual direction:</strong><br>
                    {{ scene.visual_direction }}</p>

                    <p><strong>On-screen text:</strong><br>
                    {{ scene.on_screen_text }}</p>

                    <p><strong>Transition:</strong><br>
                    {{ scene.transition }}</p>
                </div>
                {% endfor %}
            {% else %}
                <p>Storyboard is not available.</p>
            {% endif %}
        </div>
        {% endif %}
        """,
        result=result,
        selected_duration=selected_duration,
        selected_style=selected_style,
    )


# ==================================================
# AI CREATIVE STUDIO — CONCEPT AND SCENE PROMPTS
# ==================================================

@app.route("/video-studio/creative-brief", methods=["GET", "POST"])
def creative_brief_page():
    result = None
    style = "cinematic fashion editorial"
    audience = "TikTok fashion and lifestyle viewers"
    source_description = ""
    duration_seconds = 15

    if request.method == "POST":
        style = request.form.get("style", "").strip()[:120]
        audience = request.form.get("audience", "").strip()[:120]
        source_description = request.form.get("source_description", "").strip()[:500]
        try:
            duration_seconds = int(request.form.get("duration_seconds", "15"))
            result = ai_creative.generate_creative_brief(
                style, audience, source_description, duration_seconds
            )
        except (ValueError, RuntimeError) as error:
            flash(str(error), "error")
        except Exception:
            app.logger.exception("AI Creative Studio brief generation failed")
            flash("Creative brief generation failed. Check application logs.", "error")

    if result:
        pending = session.get("pending_runway_confirmations", {})
        for scene in result.get("scenes", []):
            cost = ai_scene_render.runway_video.estimate_job_cost([{"duration_seconds": scene.get("duration_seconds", 5)}])
            token = secrets.token_urlsafe(32)
            pending[token] = {
                "prompt": scene.get("prompt", ""),
                "duration_seconds": scene.get("duration_seconds", 5),
                "estimated_cost_usd": cost,
                "created_at": int(time.time()),
            }
            scene["confirmation_token"] = token
            scene["estimated_cost_usd"] = f"{cost:.2f}"
        session["pending_runway_confirmations"] = pending

    return page(
        "AI Creative Studio",
        """
        <div class="card">
            <h2>AI Creative Studio — Scene Planner</h2>
            <p>Generate a concept and scene-by-scene prompts for a new TikTok fashion/lifestyle video.
            This stage creates a storyboard, not a rendered video. Existing AI Montage remains unchanged.</p>
            <form method="POST">
                <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
                <label>Video style / concept</label>
                <input name="style" maxlength="120" value="{{ style }}" required
                       placeholder="e.g. luxury street style, summer lookbook">
                <label>Target audience</label>
                <input name="audience" maxlength="120" value="{{ audience }}">
                <label>Notes about your source (optional; AI uses this note only)</label>
                <input name="source_description" maxlength="500" value="{{ source_description }}">
                <label>Storyboard length</label>
                <select name="duration_seconds">
                    <option value="10" {% if duration_seconds == 10 %}selected{% endif %}>10 seconds / 2 scenes</option>
                    <option value="15" {% if duration_seconds == 15 %}selected{% endif %}>15 seconds / 3 scenes</option>
                </select>
                <button class="button" type="submit">Generate Creative Brief</button>
            </form>
            {% for category, message in get_flashed_messages(with_categories=True) %}
            <p class="message">{{ message }}</p>
            {% endfor %}
        </div>
        {% if result %}
        <div class="card">
            <h2>{{ result.title }}</h2>
            <p>{{ result.concept }}</p>
            <p><strong>Storyboard:</strong> {{ result.scenes|length }} scenes</p>
            {% for scene in result.scenes %}
            <div class="file-item">
                <h3>Scene {{ scene.scene }} · {{ scene.duration_seconds }} sec</h3>
                <p><strong>Generation prompt:</strong></p>
                <p>{{ scene.prompt }}</p>
                <p><strong>On-screen text:</strong> {{ scene.on_screen_text or "None planned" }}</p>
                <p><strong>Transition:</strong> {{ scene.transition }}</p>
                <form method="POST" action="/video-studio/generate-scene"
                      onsubmit="return confirm('Paid Runway generation: cost {{ scene.estimated_cost_usd }} USD for this scene. Confirm paid request.');">
                    <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
                    <input type="hidden" name="confirmation_token" value="{{ scene.confirmation_token }}">
                    <button class="button" type="submit">Confirm and generate scene MP4 (paid)</button>
                </form>
            </div>
            {% endfor %}
        </div>
        {% endif %}
        <div class="card"><a class="button" href="/video-studio">Back to Video Studio</a></div>
        """,
        result=result,
        style=style,
        audience=audience,
        source_description=source_description,
        duration_seconds=duration_seconds,
    )




# ==================================================
# AI SCENE GENERATION — ONE PAID RUNWAY TASK PER CLICK
# ==================================================

@app.route("/video-studio/generate-scene", methods=["POST"])
def generate_ai_scene_page():
    try:
        token = request.form.get("confirmation_token", "").strip()
        pending = session.get("pending_runway_confirmations", {})
        confirmation = pending.pop(token, None) if token else None
        session["pending_runway_confirmations"] = pending
        if not confirmation:
            raise ValueError("Paid generation requires a valid, unused server confirmation. Recreate the brief to confirm again.")
        if int(time.time()) - int(confirmation.get("created_at", 0)) > 900:
            raise ValueError("Paid generation confirmation expired after 15 minutes. Recreate the brief.")
        prompt = str(confirmation.get("prompt", "")).strip()
        duration_seconds = confirmation.get("duration_seconds")
        if not prompt:
            raise ValueError("No scene prompt was provided.")
        estimated_cost = ai_scene_render.runway_video.estimate_job_cost([{"duration_seconds": duration_seconds}])
        if estimated_cost > ai_scene_render.runway_video.DEFAULT_COST_CAP_USD:
            raise ValueError("Runway cost cap exceeded. Paid generation was blocked.")
        result = ai_scene_render.generate_vertical_scene(prompt, duration_seconds)
        flash(
            "Generated AI scene MP4: " + result["filename"] +
            " (estimated provider cost: $" +
            f"{result['estimated_cost_usd']:.2f}). Download it below; no automatic retry.",
            "success",
        )
    except (ValueError, RuntimeError, TimeoutError) as error:
        app.logger.warning("AI scene generation stopped: %s", error)
        flash(str(error), "error")
    except Exception:
        app.logger.exception("Paid AI scene generation failed")
        flash("AI scene generation failed. Check logs and provider task status; do not retry automatically.", "error")
    return redirect("/video-studio")



# ==================================================
# VIDEO STUDIO — UPLOAD, ANALYSIS, VERTICAL EDITING
# ==================================================

@app.route("/video-studio/assemble-ai-scenes", methods=["POST"])
def assemble_ai_scenes_page():
    filenames = request.form.getlist("scene_filenames")
    try:
        result = ai_scene_assembly.assemble_ai_scenes(filenames)
        flash(
            "AI scenes assembled into final vertical MP4: " + result["filename"] +
            f" ({result['duration_seconds']} sec, {result['scenes_used']} scenes).",
            "success",
        )
    except ValueError as error:
        flash(str(error), "error")
    except Exception:
        app.logger.exception("AI scene assembly failed")
        flash("AI scene assembly failed. Check application logs.", "error")
    return redirect("/video-studio")


@app.route("/video-studio", methods=["GET", "POST"])
def video_studio():
    if request.method == "POST":
        uploaded_files = request.files.getlist("media_files")

        if len(uploaded_files) > 5:
            flash("Maximum 5 files per upload batch.", "error")
            return redirect("/video-studio")

        saved_count = 0
        errors = []

        for file in uploaded_files:
            if not file or not file.filename:
                continue
            try:
                video_upload.save_upload(file)
                saved_count += 1
            except ValueError as error:
                errors.append(str(error))
            except OSError:
                app.logger.exception("Media upload storage error")
                errors.append("Storage error. Please try again.")

        if saved_count:
            flash(f"Successfully uploaded {saved_count} file(s).", "success")
        for error in errors:
            flash(error, "error")
        if not saved_count and not errors:
            flash("Please select at least one file.", "error")

        return redirect("/video-studio")

    files = video_upload.list_uploads()
    edited_files = video_editor.list_edited_videos()
    ai_scene_files = ai_scene_render.list_ai_scenes()
    messages = get_flashed_messages(with_categories=True)

    return page(
        "Video Studio",
        """
        <div class="card">
            <h2>Video Studio</h2>
            <p>Upload ready-made videos and photos. Files are stored in
            Railway persistent storage.</p>
            <p>AI analysis supports MP4, MOV and WEBM files.</p>
            <p>AI montage selects moments from the original footage, joins them with short crossfade transitions and overlays short captions. Processing may take time for longer videos. TikTok publishing remains manual.</p>
            <form method="POST" enctype="multipart/form-data">
                <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
                <label>Select videos or photos</label>
                <input type="file" name="media_files"
                       accept=".jpg,.jpeg,.png,.webp,.mp4,.mov,.webm"
                       multiple required>
                <p class="small">Maximum 5 files per batch. Maximum 200 MB per file.</p>
                <button class="button" type="submit">Upload Files</button>
            </form>
            {% for category, message in messages %}
            <p class="message">{{ message }}</p>
            {% endfor %}
        </div>

        <div class="card">
            <h2>Uploaded Media</h2>
            {% if files %}
                {% for file in files %}
                <div class="file-item">
                    <p><strong>{{ file.filename }}</strong></p>
                    <p class="small">Format: {{ file.extension }} |
                    Size: {{ (file.size / 1024 / 1024)|round(2) }} MB</p>

                    {% if file.extension in [".mp4", ".mov", ".webm"] %}
                    <form method="POST" action="/video-studio/analyze">
                        <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
                        <input type="hidden" name="filename" value="{{ file.filename }}">
                        <button class="button" type="submit">Analyze with AI</button>
                    </form>

                    <form method="POST" action="/video-studio/ai-edit">
                        <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
                        <input type="hidden" name="filename" value="{{ file.filename }}">
                        <button class="button" type="submit">Create AI montage (best moments)</button>
                    </form>
                    <form method="POST" action="/video-studio/local-test-montage">
                        <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
                        <input type="hidden" name="filename" value="{{ file.filename }}">
                        <button class="button" type="submit">Create local test montage (no OpenAI API)</button>
                    </form>
                    <p class="small">Uses evenly spaced real source clips to test FFmpeg rendering. It does not rank best moments or generate captions.</p>
                    <form method="POST" action="/video-studio/edit">
                        <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
                        <input type="hidden" name="filename" value="{{ file.filename }}">
                        <button class="button" type="submit">Create full vertical video 9:16</button>
                    </form>
                    {% endif %}

                    <form method="POST" action="/video-studio/delete">
                        <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
                        <input type="hidden" name="filename" value="{{ file.filename }}">
                        <button class="button" type="submit">Delete</button>
                    </form>
                </div>
                {% endfor %}
            {% else %}
                <p>No videos or photos uploaded yet.</p>
            {% endif %}
        </div>

        <div class="card">
            <h2>Assemble AI scenes into one TikTok video</h2>
            <p>Select 2–3 generated scene MP4s. The assembler creates a single 1080×1920, 30 FPS MP4 and checks output dimensions and duration. Assembly uses FFmpeg and does not call an AI API. Choose AI scene clips only, not unrelated edits.</p>
            {% if ai_scene_files %}
            <form id="ai-scene-assembly-form" method="POST" action="/video-studio/assemble-ai-scenes"
                  onsubmit="const n=this.querySelectorAll('input[name=scene_filenames]:checked').length; if(n<2||n>3){alert('Select 2 or 3 AI scene clips.');return false;} return confirm('Assemble selected clips into one final MP4? No AI generation or extra provider cost will occur.');">
                <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
                {% for file in ai_scene_files %}
                <label style="display:block; margin:10px 0;">
                    <input type="checkbox" name="scene_filenames" value="{{ file.filename }}"
                           style="display:inline; width:auto; margin-right:8px;"
                           onchange="const checked=this.form.querySelectorAll('input[name=scene_filenames]:checked'); if(checked.length>3){this.checked=false;alert('Maximum 3 scenes per assembly.');}">
                    {{ file.filename }} ({{ (file.size / 1024 / 1024)|round(2) }} MB)
                </label>
                {% endfor %}
                <button class="button" type="submit">Assemble selected scenes</button>
            </form>
            {% else %}
            <p>Generate scene MP4s first.</p>
            {% endif %}
        </div>

        <div class="card">
            <h2>Edited Vertical Videos</h2>
            {% if edited_files %}
                <form method="POST"
                      action="/video-studio/delete-edited-all"
                      onsubmit="return confirm('Are you sure you want to delete ALL edited videos? This action cannot be undone.');">
                    <input type="hidden" name="csrf_token"
                           value="{{ csrf_token() }}">
                    <button class="button" type="submit">
                        Delete all edited videos
                    </button>
                </form>

                {% for file in edited_files %}
                <div class="file-item">
                    <p><strong>{{ file.filename }}</strong></p>
                    <p class="small">MP4 | {{ (file.size / 1024 / 1024)|round(2) }} MB</p>
                    <a class="button"
                       href="{{ url_for('download_edited_video', filename=file.filename) }}">
                       Download edited video
                    </a>
                </div>
                {% endfor %}
            {% else %}
                <p>No edited videos yet.</p>
            {% endif %}
        </div>
        """,
        files=files,
        edited_files=edited_files,
        ai_scene_files=ai_scene_files,
        messages=messages,
    )


@app.route("/video-studio/analyze", methods=["POST"])
def analyze_video_page():
    filename = request.form.get("filename", "").strip()
    if not filename:
        flash("No video was selected.", "error")
        return redirect("/video-studio")

    try:
        result = ai_video.analyze_video(filename)
        return page(
            "AI Video Analysis",
            """
            <div class="card">
                <h2>AI Video Analysis</h2>
                <p><strong>File:</strong> {{ result.filename }}</p>
                <p><strong>Duration:</strong> {{ result.duration_seconds }} seconds</p>
                <p><strong>Frames analyzed:</strong> {{ result.frames_analyzed }}</p>
                <p><strong>AI model:</strong> {{ result.model }}</p>
            </div>
            <div class="card">
                <h2>Analysis Report</h2>
                <div class="analysis">{{ result.analysis }}</div>
            </div>
            <div class="card">
                <a class="button" href="/video-studio">Back to Video Studio</a>
            </div>
            """,
            result=result,
        )
    except ValueError as error:
        app.logger.warning("AI video analysis validation error: %s", error)
        flash(str(error), "error")
        return redirect("/video-studio")
    except Exception as error:
        app.logger.exception("AI video analysis failed")
        message = ai_video.openai_credit_error_message(error) or (
            "AI analysis failed. Check Railway deployment logs and OpenAI API configuration."
        )
        flash(message, "error")
        return redirect("/video-studio")


@app.route("/video-studio/local-test-montage", methods=["POST"])
def local_test_montage_page():
    filename = request.form.get("filename", "").strip()
    if not filename:
        flash("No video was selected for local montage testing.", "error")
        return redirect("/video-studio")

    try:
        result = video_editor.create_local_test_montage(filename)
        flash(
            "Local test montage created without OpenAI API: "
            f"{result['edited_filename']} ({result['segments_used']} real source clips, "
            f"{result['duration_seconds']} seconds). This smoke test uses evenly spaced "
            "clips; it does not select best moments or generate captions.",
            "success",
        )
    except ValueError as error:
        app.logger.warning("Local montage validation error: %s", error)
        flash(str(error), "error")
    except Exception:
        app.logger.exception("Local montage rendering failed")
        flash("Local montage rendering failed. Check Railway deployment logs.", "error")

    return redirect("/video-studio")


@app.route("/video-studio/ai-edit", methods=["POST"])
def ai_edit_video_page():
    filename = request.form.get("filename", "").strip()
    if not filename:
        flash("No video was selected for AI editing.", "error")
        return redirect("/video-studio")

    try:
        analysis = ai_video.analyze_video(filename)
        segments = analysis.get("edit_segments", [])
        if not segments:
            status = analysis.get("edit_plan_status", "no_reliable_segments")
            messages = {
                "insufficient_duration": (
                    "The selected moments do not cover enough of the source video. "
                    "No footage was repeated to make the montage longer."
                ),
                "too_few_moments": (
                    "The source does not contain enough distinct moments for a reliable montage."
                ),
                "repetitive_visual_moments": (
                    "The selected moments look too similar. Try a source with more varied poses, "
                    "actions, or camera angles."
                ),
                "insufficient_timeline_span": (
                    "The selected moments are too close together on the source timeline."
                ),
                "invalid_ai_response": (
                    "The AI returned an invalid or incomplete edit plan. Please try again."
                ),
                "duration_out_of_range": (
                    "The selected moments are too long for the allowed montage range."
                ),
            }
            message = messages.get(
                status,
                "AI could not identify reliable moments for an automatic montage. "
                "Use Analyze with AI to review the report, or try another source video.",
            )
            diagnostics = analysis.get("edit_plan_diagnostics", {})
            if diagnostics:
                message += (
                    f" Source: {diagnostics.get('source_duration_seconds', '?')} s; "
                    f"selected: {diagnostics.get('selected_duration_seconds', '?')} s "
                    f"({diagnostics.get('coverage_percent', '?')}%); "
                    f"allowed duration: {diagnostics.get('required_duration_seconds', '?')}–"
                    f"{diagnostics.get('maximum_duration_seconds', '?')} s; "
                    f"moments: {diagnostics.get('accepted_moments', '?')}/"
                    f"{diagnostics.get('required_moments', '?')}; "
                    f"timeline span: {diagnostics.get('timeline_span_seconds', '?')} s "
                    f"(required {diagnostics.get('required_timeline_span_seconds', '?')} s)."
                )
                failure_reason = diagnostics.get("completion_failure_reason") or diagnostics.get("failure_reason")
                if failure_reason:
                    message += " Reason: " + failure_reason
                rejected_details = diagnostics.get("rejected_candidate_details", {})
                if isinstance(rejected_details, dict) and rejected_details:
                    detail_labels = {
                        "source_bounds_violation": "outside source bounds",
                        "invalid_timestamp_order": "invalid start/end timestamps",
                        "segment_too_short": "segments shorter than the minimum",
                        "segment_too_long": "segments longer than 5 seconds",
                    }
                    detail_summary = ", ".join(
                        f"{detail_labels.get(reason, reason)}: {count}"
                        for reason, count in sorted(rejected_details.items())
                    )
                    message += " Candidate validation details: " + detail_summary + "."
                if diagnostics.get("completion_attempts") is not None:
                    message += (
                        f" Attempts: {diagnostics['completion_attempts']}; "
                        f"additional frames: {diagnostics.get('supplemental_frames_analyzed', 0)}."
                    )
            flash(message, "error")
            return redirect("/video-studio")

        result = video_editor.create_ai_edited_video(filename, segments)
        flash(
            f"AI montage created: {result['edited_filename']} "
            f"({result['segments_used']} selected moments, "
            f"{result['duration_seconds']} seconds).",
            "success",
        )
    except ValueError as error:
        app.logger.warning("AI montage validation error: %s", error)
        flash(str(error), "error")
    except Exception as error:
        app.logger.exception("AI montage creation failed")
        message = ai_video.openai_credit_error_message(error) or (
            "AI montage creation failed. Check Railway deployment logs."
        )
        flash(message, "error")

    return redirect("/video-studio")


@app.route("/video-studio/edit", methods=["POST"])
def edit_video_page():
    filename = request.form.get("filename", "").strip()
    if not filename:
        flash("No video was selected for editing.", "error")
        return redirect("/video-studio")

    try:
        result = video_editor.create_vertical_video(filename)
        flash(
            f"Vertical video created: {result['edited_filename']}",
            "success",
        )
    except ValueError as error:
        app.logger.warning("Video editing validation error: %s", error)
        flash(str(error), "error")
    except subprocess.TimeoutExpired:
        app.logger.warning("Video editing timed out: %s", filename)
        flash("Video processing timed out. Try a shorter or smaller video.", "error")
    except subprocess.CalledProcessError:
        app.logger.exception("FFmpeg video processing failed")
        flash("FFmpeg could not process this video. Check Railway logs.", "error")
    except Exception:
        app.logger.exception("Video editing failed")
        flash("Video editing failed. Check Railway deployment logs.", "error")

    return redirect("/video-studio")


@app.route("/video-studio/download/<filename>", methods=["GET"])
def download_edited_video(filename):
    try:
        output_path = video_editor.get_edited_video(filename)
        return send_file(
            output_path,
            as_attachment=True,
            download_name=filename,
            mimetype="video/mp4",
        )
    except ValueError:
        return "Edited video was not found.", 404
    except OSError:
        app.logger.exception("Could not send edited video")
        return "Could not download the edited video.", 500


@app.route("/video-studio/delete-edited-all", methods=["POST"])
def delete_all_edited_videos_page():
    try:
        result = video_editor.delete_all_edited_videos()
        deleted_count = result.get("deleted_count", 0)
        errors = result.get("errors", [])

        if errors:
            flash(
                f"Deleted {deleted_count} edited video(s). "
                f"Failed to delete {len(errors)} file(s).",
                "error",
            )
        else:
            flash(
                f"Successfully deleted {deleted_count} edited video(s).",
                "success",
            )

    except Exception:
        app.logger.exception(
            "Bulk deletion of edited videos failed"
        )
        flash(
            "Could not delete edited videos. Check Railway logs.",
            "error",
        )

    return redirect("/video-studio")


@app.route("/video-studio/delete", methods=["POST"])
def delete_video_upload():
    filename = request.form.get("filename", "")
    if video_upload.delete_upload(filename):
        flash("File deleted successfully.", "success")
    else:
        flash("Could not delete this file.", "error")
    return redirect("/video-studio")


# ==================================================
# TIKTOK ACCOUNTS
# ==================================================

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
                    "active": True,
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
                <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
                <label>Username</label>
                <input name="username" placeholder="@username" required>
                <label>Niche</label>
                <input name="niche" placeholder="Fashion / Lifestyle" required>
                <label>Goal</label>
                <input name="goal" placeholder="Grow audience" required>
                <button class="button">Add Account</button>
            </form>
            <p>{{ message }}</p>
        </div>
        <div class="card">
            <h2>Saved Accounts</h2>
            {% if account_list %}
                {% for account in account_list %}
                <p><strong>{{ account.username }}</strong><br>
                Niche: {{ account.niche }}<br>
                Goal: {{ account.goal }}<br>
                Active: {{ account.active }}</p>
                {% endfor %}
            {% else %}
                <p>No accounts configured yet.</p>
            {% endif %}
        </div>
        """,
        message=message,
        account_list=account_list,
    )


# ==================================================
# ANALYTICS
# ==================================================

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

            if min(views, likes, comments, shares) < 0:
                raise ValueError("Statistics cannot be negative.")
            if not username or not topic:
                raise ValueError("Username and topic are required.")

            analytics.record_video(
                username, topic, views, likes, comments, shares
            )
            flash("Statistics saved successfully.", "success")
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
                <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
                <label>TikTok username</label>
                <input name="username" placeholder="@username" required>
                <label>Video topic</label>
                <input name="topic" placeholder="Video topic" required>
                <label>Views</label>
                <input type="number" name="views" min="0" required>
                <label>Likes</label>
                <input type="number" name="likes" min="0" required>
                <label>Comments</label>
                <input type="number" name="comments" min="0" required>
                <label>Shares</label>
                <input type="number" name="shares" min="0" required>
                <button class="button">Save Statistics</button>
            </form>
            {% for category, message in messages %}
            <p class="message">{{ message }}</p>
            {% endfor %}
        </div>
        <div class="card">
            <h2>Performance History</h2>
            {% if rows %}
            <table>
                <tr><th>Username</th><th>Topic</th><th>Views</th><th>Engagement</th></tr>
                {% for row in rows %}
                <tr><td>{{ row.username }}</td><td>{{ row.topic }}</td>
                <td>{{ row.views }}</td><td>{{ row.engagement }}%</td></tr>
                {% endfor %}
            </table>
            {% else %}
            <p>No performance data yet.</p>
            {% endif %}
        </div>
        """,
        messages=messages,
        rows=rows,
    )


# ==================================================
# TIKTOK LOGIN
# ==================================================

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
    url = AUTHORIZE_URL + "?" + urlencode(params)
    return redirect(url)


# ==================================================
# TIKTOK CALLBACK AND TOKEN SAVE
# ==================================================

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
            TOKEN_URL,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            data=data,
            timeout=30,
        )
        token_data = response.json()

        if not response.ok or not token_data.get("access_token"):
            app.logger.error(
                "TikTok token exchange failed. HTTP status: %s",
                response.status_code,
            )
            return "Token exchange failed.", 400

        saved = save_tokens(token_data)
        if not saved.get("access_token"):
            return "Token was not saved.", 500

        return """
        <h2>TikTok authorization completed.</h2>
        <p>Token received and saved to persistent storage.</p>
        <p><a href="/token-status">View token status</a></p>
        <p><a href="/tiktok-profile">View TikTok profile</a></p>
        <p><a href="/">Return to Moty Money Bot</a></p>
        """
    except (requests.RequestException, ValueError, OSError):
        app.logger.exception("TikTok callback error")
        return "Connection or token storage error.", 502


# ==================================================
# TIKTOK PROFILE API
# ==================================================

@app.route("/tiktok-profile")
def tiktok_profile():
    tokens = load_tokens()
    access_token = tokens.get("access_token")

    if not access_token:
        return page(
            "TikTok Profile",
            """
            <div class="card">
                <h2>TikTok Profile</h2>
                <p>Account is not connected.</p>
                <a class="button" href="/login">Connect TikTok</a>
            </div>
            """,
        )

    if not token_is_valid():
        return page(
            "TikTok Profile",
            """
            <div class="card">
                <h2>Access token expired</h2>
                <p>Please refresh your TikTok token first.</p>
                <a class="button" href="/token-status">Token Status</a>
            </div>
            """,
        )

    try:
        response = requests.get(
            PROFILE_URL,
            params={"fields": "open_id,display_name,avatar_url"},
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=30,
        )
        result = response.json()

        if not response.ok:
            app.logger.error(
                "TikTok profile request failed. HTTP status: %s",
                response.status_code,
            )
            return page(
                "TikTok Profile",
                """
                <div class="card">
                    <h2>Profile request failed</h2>
                    <p>TikTok API returned HTTP {{ status_code }}.</p>
                    <a href="/token-status">Token Status</a>
                </div>
                """,
                status_code=response.status_code,
            )

        error = result.get("error", {})
        if error.get("code") not in (None, "ok"):
            app.logger.error(
                "TikTok profile API error: %s", error.get("code")
            )
            return page(
                "TikTok Profile",
                """
                <div class="card">
                    <h2>TikTok API Error</h2>
                    <p>{{ error_message }}</p>
                    <p>Please check the TikTok app permissions.</p>
                </div>
                """,
                error_message=error.get("message", "Unknown API error"),
            )

        profile = result.get("data", {}).get("user", {})
        if not profile:
            return page(
                "TikTok Profile",
                """
                <div class="card">
                    <h2>No profile data returned</h2>
                    <p>TikTok did not return user information.</p>
                </div>
                """,
            )

        return page(
            "TikTok Profile",
            """
            <div class="card">
                <h2>Connected TikTok Profile</h2>
                {% if profile.avatar_url %}
                <img class="avatar" src="{{ profile.avatar_url }}" alt="TikTok avatar">
                {% endif %}
                <p><strong>Name:</strong> {{ profile.display_name or "Not available" }}</p>
                <p><strong>Open ID:</strong> {{ profile.open_id or "Not available" }}</p>
                <p><strong>API status:</strong> SUCCESS</p>
                <p class="small">Automatic video publishing is disabled.</p>
            </div>
            """,
            profile=profile,
        )
    except (requests.RequestException, ValueError):
        app.logger.exception("TikTok profile request error")
        return "Could not connect to TikTok API.", 502


# ==================================================
# TOKEN STATUS
# ==================================================

@app.route("/token-status")
def token_status():
    tokens = load_tokens()
    connected = bool(tokens.get("access_token"))
    expires_at = tokens.get("expires_at", 0)
    refresh_expires_at = tokens.get("refresh_expires_at", 0)

    expires_text = (
        time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(expires_at))
        if expires_at else "Unknown"
    )
    refresh_text = (
        time.strftime(
            "%Y-%m-%d %H:%M:%S UTC", time.gmtime(refresh_expires_at)
        )
        if refresh_expires_at else "Unknown"
    )

    return page(
        "TikTok Token Status",
        """
        <div class="card">
            <h2>TikTok Connection Status</h2>
            <p>Connection: <strong>{{ "TOKEN SAVED" if connected else "NOT CONNECTED" }}</strong></p>
            <p>Open ID: {{ open_id or "Not available" }}</p>
            <p>Scopes: {{ scope or "Not available" }}</p>
            <p>Access token expires: {{ expires_text }}</p>
            <p>Refresh token expires: {{ refresh_text }}</p>
            <p class="small">The actual access and refresh tokens are not displayed.</p>
            {% if connected %}
            <form method="POST" action="/refresh-token">
                <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">
                <button class="button">Refresh TikTok Token</button>
            </form>
            <p><a class="button" href="/tiktok-profile">Get TikTok Profile</a></p>
            {% else %}
            <a class="button" href="/login">Connect TikTok</a>
            {% endif %}
        </div>
        """,
        connected=connected,
        open_id=tokens.get("open_id"),
        scope=tokens.get("scope"),
        expires_text=expires_text,
        refresh_text=refresh_text,
    )


# ==================================================
# MANUAL TOKEN REFRESH
# ==================================================

@app.route("/refresh-token", methods=["POST"])
def refresh_token_page():
    success, message = refresh_tiktok_token()
    flash(message, "success" if success else "error")
    return redirect("/token-status")


# ==================================================
# FILE SIZE ERROR
# ==================================================

@app.errorhandler(413)
def file_too_large(error):
    return (
        "Upload is too large. Please use files within the allowed size.",
        413,
    )


# ==================================================
# START APPLICATION
# ==================================================

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", "5000")),
    )
