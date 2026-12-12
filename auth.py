
import hmac
import os
import secrets

from flask import (
    request,
    session,
    redirect,
    url_for,
    render_template_string,
    flash,
    abort,
)


def register_auth(app):

    # CSRF protection is mandatory for every state-changing POST request.
    # All application forms, including the login form, include this token.
    csrf_enabled = True

    def get_csrf_token():
        token = session.get("csrf_token")

        if not token:
            token = secrets.token_urlsafe(32)
            session["csrf_token"] = token

        return token

    @app.context_processor
    def inject_csrf_token():
        return {"csrf_token": get_csrf_token}

    @app.before_request
    def require_login():

        allowed_routes = {
            "app_login",
            "app_logout",
            "callback",
        }

        if request.endpoint not in allowed_routes:
            if not session.get("app_authenticated"):
                return redirect(url_for("app_login"))

        if request.method == "POST" and csrf_enabled:
            submitted_token = request.form.get("csrf_token", "")
            saved_token = session.get("csrf_token", "")

            if (
                not saved_token
                or not submitted_token
                or not hmac.compare_digest(
                    submitted_token,
                    saved_token
                )
            ):
                abort(400, description="Invalid CSRF token.")

        if request.method == "GET":
            get_csrf_token()

        return None

    @app.route("/app-login", methods=["GET", "POST"])
    def app_login():
        username = os.getenv("APP_USERNAME", "")
        password = os.getenv("APP_PASSWORD", "")

        if not username or not password:
            return "App login is not configured.", 500

        if request.method == "POST":
            entered_username = request.form.get("username", "")
            entered_password = request.form.get("password", "")

            username_ok = hmac.compare_digest(
                entered_username,
                username
            )

            password_ok = hmac.compare_digest(
                entered_password,
                password
            )

            if username_ok and password_ok:
                session.clear()
                session["app_authenticated"] = True
                return redirect(url_for("home"))

            flash("Incorrect username or password.")

        return render_template_string("""
        <!DOCTYPE html>
        <html lang="en">
        <head>
            <meta charset="UTF-8">
            <meta name="viewport"
                  content="width=device-width, initial-scale=1">
            <title>Moty Login</title>
            <style>
                body {
                    font-family: Arial, sans-serif;
                    background: #111827;
                    color: white;
                    padding: 30px;
                }
                .card {
                    max-width: 400px;
                    margin: 50px auto;
                    background: #1f2937;
                    padding: 25px;
                    border-radius: 12px;
                }
                input, button {
                    box-sizing: border-box;
                    width: 100%;
                    padding: 12px;
                    margin: 10px 0;
                    border-radius: 7px;
                }
                input {
                    background: #111827;
                    color: white;
                    border: 1px solid #4b5563;
                }
                button {
                    background: #6d28d9;
                    color: white;
                    border: 0;
                }
            </style>
        </head>
        <body>
            <div class="card">
                <h2>Moty Money Bot</h2>
                <h3>Sign in</h3>

                {% for message in get_flashed_messages() %}
                    <p>{{ message }}</p>
                {% endfor %}

                <form method="POST">
                    <input type="hidden"
                           name="csrf_token"
                           value="{{ csrf_token() }}">

                    <input name="username"
                           placeholder="Username"
                           required>

                    <input name="password"
                           type="password"
                           placeholder="Password"
                           required>

                    <button type="submit">Log in</button>
                </form>
            </div>
        </body>
        </html>
        """)

    @app.route("/app-logout", methods=["POST"])
    def app_logout():
        session.clear()
        return redirect(url_for("app_login"))
