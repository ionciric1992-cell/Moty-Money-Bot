
import hmac
import os

from flask import (
    request,
    session,
    redirect,
    url_for,
    render_template_string,
    flash,
)


def register_auth(app):

    @app.before_request
    def require_login():
        allowed_routes = {
            "app_login",
            "app_logout",
            "callback",
        }

        if request.endpoint in allowed_routes:
            return None

        if not session.get("app_authenticated"):
            return redirect(url_for("app_login"))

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

    @app.route("/app-logout")
    def app_logout():
        session.clear()
        return redirect(url_for("app_login"))
