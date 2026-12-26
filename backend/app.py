import logging
import os
import re
import secrets
import time
from datetime import datetime, timezone
from functools import wraps

import pymysql
from flask import (
    Flask,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash

from backend.ai.priority_ranking import rank_problems
from backend.ai.problem_detection import find_related_problems, recommend_action
from backend.ai.chat_assistant import answer_village_question as answer_chat_question
from backend.ai.voice_assistant import answer_village_question
from backend.database import DatabaseUnavailable, get_connection


ROLE_NAMES = {
    "admin": "Admin",
    "village_officer": "Village Officer",
    "resident": "Resident",
}
USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{3,80}$")
PROBLEM_CATEGORIES = {
    "water",
    "roads",
    "sanitation",
    "health",
    "electricity",
    "education",
    "other",
}


def _environment_bool(name, value):
    normalized = value.lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise RuntimeError(f"{name} must be set to true or false.")


def _proxy_hop_count(name, default):
    try:
        count = int(os.environ.get(name, str(default)))
    except ValueError:
        raise RuntimeError(f"{name} must be a non-negative integer.") from None
    if count < 0:
        raise RuntimeError(f"{name} must be a non-negative integer.")
    return count


app = Flask(
    __name__,
    template_folder="../website/templates",
    static_folder="../website/static",
)
is_production = (
    os.environ.get("APP_ENV", "").lower() == "production"
    or bool(os.environ.get("RENDER"))
    or bool(os.environ.get("RAILWAY_ENVIRONMENT"))
)
configured_secret = os.environ.get("SECRET_KEY") or os.environ.get("FLASK_SECRET_KEY")
if is_production and not configured_secret:
    raise RuntimeError("Set SECRET_KEY in the production environment.")

cookie_secure_value = os.environ.get("SESSION_COOKIE_SECURE")
if cookie_secure_value is None:
    cookie_secure_value = os.environ.get("COOKIE_SECURE")
cookie_secure = (
    is_production
    if cookie_secure_value is None
    else _environment_bool("SESSION_COOKIE_SECURE", cookie_secure_value)
)
same_site_value = os.environ.get("SESSION_COOKIE_SAMESITE", "Lax")
same_site = {"lax": "Lax", "strict": "Strict", "none": "None"}.get(
    same_site_value.lower()
)
if same_site_value.lower() not in {"lax", "strict", "none"}:
    raise RuntimeError("SESSION_COOKIE_SAMESITE must be Lax, Strict, or None.")
if same_site == "None" and not cookie_secure:
    raise RuntimeError(
        "SESSION_COOKIE_SECURE must be true when SESSION_COOKIE_SAMESITE=None."
    )

app.config.update(
    SECRET_KEY=configured_secret or secrets.token_hex(32),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE=same_site,
    SESSION_COOKIE_SECURE=cookie_secure,
    MAX_CONTENT_LENGTH=16 * 1024,
)
app.wsgi_app = ProxyFix(
    app.wsgi_app,
    x_for=_proxy_hop_count("PROXY_FIX_X_FOR", 1 if is_production else 0),
    x_proto=_proxy_hop_count("PROXY_FIX_X_PROTO", 1 if is_production else 0),
    x_host=_proxy_hop_count("PROXY_FIX_X_HOST", 1 if is_production else 0),
    x_port=_proxy_hop_count("PROXY_FIX_X_PORT", 1 if is_production else 0),
    x_prefix=_proxy_hop_count("PROXY_FIX_X_PREFIX", 0),
)
logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"))
logger = logging.getLogger(__name__)
SERVER_STARTED_AT = time.monotonic()


def require_login(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            if request.path.startswith("/api/"):
                return jsonify({"error": "Please sign in again."}), 401
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped


def valid_csrf():
    supplied = request.headers.get("X-CSRF-Token") or request.form.get("csrf_token")
    expected = session.get("csrf_token")
    return bool(expected and supplied and secrets.compare_digest(supplied, expected))


def database_error_response(error):
    if isinstance(error, pymysql.MySQLError):
        logger.exception("MySQL query failed")
        error = DatabaseUnavailable(
            "A MySQL query failed. Check that the schema is applied and the database account has permission."
        )
    else:
        logger.error("%s", error)
    if request.path.startswith("/api/"):
        return jsonify({"error": str(error)}), 503
    flash(str(error), "error")
    return redirect(url_for("login"))


def fetch_problems():
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, title, description, category, village, urgency,
                       public_impact, affected_residents, created_at
                FROM problems
                ORDER BY created_at DESC
                """
            )
            return cursor.fetchall()


def json_problem(problem):
    return {
        **problem,
        "created_at": problem["created_at"].isoformat(),
    }


@app.before_request
def establish_csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)


@app.get("/service-worker.js")
def service_worker():
    response = send_file(
        os.path.join(app.static_folder, "js", "service-worker.js"),
        mimetype="application/javascript",
        max_age=0,
    )
    response.headers["Service-Worker-Allowed"] = "/"
    response.headers["Cache-Control"] = "no-cache"
    return response


@app.get("/")
def login():
    if "user_id" in session:
        return redirect(url_for("village_app"))
    return render_template("login.html", csrf_token=session["csrf_token"])


@app.route("/register", methods=["GET", "POST"])
def register():
    if "user_id" in session:
        return redirect(url_for("village_app"))
    if request.method == "GET":
        return render_template("register.html", csrf_token=session["csrf_token"])
    if not valid_csrf():
        abort(
            400,
            description="Registration form expired. Reload the page and try again.",
        )

    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    password_confirmation = request.form.get("password_confirmation", "")
    if not USERNAME_PATTERN.fullmatch(username):
        flash(
            "Username must be 3–80 characters using letters, numbers, dots, underscores, or hyphens.",
            "error",
        )
        return redirect(url_for("register"))
    if len(password) < 12 or len(password) > 256:
        flash("Choose a password between 12 and 256 characters.", "error")
        return redirect(url_for("register"))
    if password != password_confirmation:
        flash("The password confirmation does not match.", "error")
        return redirect(url_for("register"))

    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT id FROM users WHERE username = %s LIMIT 1",
                    (username,),
                )
                if cursor.fetchone():
                    flash("That username is already taken.", "error")
                    return redirect(url_for("register"))
                cursor.execute(
                    """
                    INSERT INTO users (username, password_hash, role)
                    VALUES (%s, %s, 'resident')
                    """,
                    (username, generate_password_hash(password)),
                )
            connection.commit()
    except pymysql.err.IntegrityError as error:
        if error.args and error.args[0] == 1062:
            flash("That username is already taken.", "error")
            return redirect(url_for("register"))
        return database_error_response(error)
    except (DatabaseUnavailable, pymysql.MySQLError) as error:
        return database_error_response(error)

    flash("Resident account created. Sign in with your new account.", "success")
    return redirect(url_for("login"))


@app.post("/login")
def authenticate():
    if not valid_csrf():
        abort(400, description="Login form expired. Reload the page and try again.")

    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    selected_role = request.form.get("role", "")
    if not username or not password or selected_role not in ROLE_NAMES:
        flash("Enter your username, password, and role.", "error")
        return redirect(url_for("login"))

    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT id, username, password_hash, role FROM users WHERE username = %s",
                    (username,),
                )
                user = cursor.fetchone()
    except (DatabaseUnavailable, pymysql.MySQLError) as error:
        return database_error_response(error)

    if (
        not user
        or user["role"] != selected_role
        or not check_password_hash(user["password_hash"], password)
    ):
        flash("The username, password, or selected role is incorrect.", "error")
        return redirect(url_for("login"))

    session.clear()
    session["user_id"] = user["id"]
    session["username"] = user["username"]
    session["role"] = user["role"]
    session["csrf_token"] = secrets.token_urlsafe(32)
    return redirect(url_for("village_app"))


@app.post("/logout")
@require_login
def logout():
    if not valid_csrf():
        abort(400, description="Session expired. Reload the page and try again.")
    session.clear()
    return redirect(url_for("login"))


@app.get("/app")
@require_login
def village_app():
    return render_template(
        "app.html",
        csrf_token=session["csrf_token"],
        username=session["username"],
        role=ROLE_NAMES[session["role"]],
    )


@app.get("/api/status")
@require_login
def service_status():
    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
    except (DatabaseUnavailable, pymysql.MySQLError) as error:
        return database_error_response(error)

    return jsonify(
        {
            "application": "online",
            "uptime_seconds": int(time.monotonic() - SERVER_STARTED_AT),
            "database": "connected",
            "last_database_check": datetime.now(timezone.utc).isoformat(),
            "external_sync": "not_configured",
            "last_sync": None,
        }
    )


@app.post("/api/ai-chat")
@require_login
def ai_chat():
    if not valid_csrf():
        abort(400, description="Session expired. Reload the page and try again.")
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "A chat message is required."}), 400
    message = data.get("message")
    if not isinstance(message, str) or not message.strip() or len(message) > 1500:
        return jsonify({"error": "Enter a message of 1–1500 characters."}), 400

    try:
        reports = fetch_problems()
    except (DatabaseUnavailable, pymysql.MySQLError) as error:
        return database_error_response(error)

    return jsonify(answer_chat_question(message.strip(), reports))


@app.get("/original-village-app.html")
@require_login
def original_app():
    original_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "website",
        "original-village-app.html",
    )
    return send_file(original_path, mimetype="text/html")


@app.get("/api/problems")
@require_login
def problems():
    try:
        rows = fetch_problems()
        related = find_related_problems(rows)
    except (DatabaseUnavailable, pymysql.MySQLError) as error:
        return database_error_response(error)
    return jsonify(
        [
            {
                **json_problem(problem),
                "related": related[problem["id"]],
                "suggested_action": recommend_action(problem),
            }
            for problem in rows
        ]
    )


@app.post("/api/problems")
@require_login
def create_problem():
    if not valid_csrf():
        abort(400, description="Session expired. Reload the page and try again.")
    data = request.get_json(silent=True) or {}
    title = str(data.get("title", "")).strip()
    description = str(data.get("description", "")).strip()
    village = str(data.get("village", "")).strip()
    category = str(data.get("category", "")).strip().lower()
    try:
        urgency = int(data.get("urgency", 0))
        public_impact = int(data.get("public_impact", 0))
        affected = int(data.get("affected_residents", 0))
    except (TypeError, ValueError):
        return jsonify(
            {"error": "Urgency, impact, and affected residents must be numbers."}
        ), 400

    if (
        not title
        or not description
        or not village
        or len(title) > 180
        or len(village) > 120
        or len(description) > 12_000
        or category not in PROBLEM_CATEGORIES
        or not 1 <= urgency <= 5
        or not 1 <= public_impact <= 5
        or not 0 <= affected <= 10_000_000
    ):
        return jsonify({"error": "Complete all fields with valid values."}), 400

    try:
        with get_connection() as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO problems
                        (title, description, category, village, urgency,
                         public_impact, affected_residents, created_by)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        title,
                        description,
                        category,
                        village,
                        urgency,
                        public_impact,
                        affected,
                        session["user_id"],
                    ),
                )
                problem_id = cursor.lastrowid
            connection.commit()
    except (DatabaseUnavailable, pymysql.MySQLError) as error:
        return database_error_response(error)
    return jsonify({"id": problem_id}), 201


@app.get("/api/priorities")
@require_login
def priorities():
    try:
        ranked = rank_problems(fetch_problems())
    except (DatabaseUnavailable, pymysql.MySQLError) as error:
        return database_error_response(error)
    return jsonify([json_problem(problem) for problem in ranked])


@app.post("/api/voice")
@require_login
def voice_answer():
    if not valid_csrf():
        abort(400, description="Session expired. Reload the page and try again.")
    data = request.get_json(silent=True) or {}
    transcript = str(data.get("transcript", "")).strip()
    if not transcript or len(transcript) > 1000:
        return jsonify({"error": "A voice transcript is required."}), 400

    try:
        rows = fetch_problems()
        ranked = rank_problems(rows)
        answer = answer_village_question(
            transcript,
            {
                "problems": len(rows),
                "high_priority": sum(problem["priority"] == "High" for problem in ranked),
                "reported_villages": len({problem["village"] for problem in rows}),
            },
        )
    except (DatabaseUnavailable, pymysql.MySQLError) as error:
        return database_error_response(error)
    return jsonify({"answer": answer})


@app.errorhandler(400)
def handle_bad_request(error):
    if request.path.startswith("/api/"):
        return jsonify({"error": error.description}), 400
    return error


@app.errorhandler(413)
def handle_large_request(_error):
    return jsonify({"error": "Request is too large."}), 413


if __name__ == "__main__":
    app.run(
        host=os.environ.get("HOST", "0.0.0.0"),
        port=int(os.environ.get("PORT", "5000")),
    )