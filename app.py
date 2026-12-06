import hashlib
import hmac
import json
import math
import os
import secrets
import sqlite3
import threading
from datetime import datetime
from functools import wraps

from flask import Flask, flash, g, redirect, render_template, request, session, url_for
from flask_wtf.csrf import CSRFProtect, generate_csrf


SUBJECT = "COMPUTER FUNDAMENTALS AND PROGRAMMING"
COMPONENTS = [
    ("Attendance", 10),
    ("Quiz / Seatworks / Acts.", 20),
    ("Major Exam", 30),
    ("Projects", 40),
]
DEFAULT_DATA = {"rows": [[0, 100] for _ in COMPONENTS], "target": 85, "wf": 50}


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
        DATABASE_PATH=os.environ.get(
            "DATABASE_PATH", os.path.join(app.instance_path, "smart_users.db")
        ),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE", "0") == "1",
        MAX_CONTENT_LENGTH=16 * 1024,
    )
    if test_config:
        app.config.update(test_config)
    CSRFProtect(app)
    app.jinja_env.globals["csrf_token"] = generate_csrf

    initialized = False
    init_lock = threading.Lock()

    def connect_db():
        path = app.config["DATABASE_PATH"]
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        db = sqlite3.connect(path)
        db.row_factory = sqlite3.Row
        return db

    def init_db():
        db = connect_db()
        try:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    full_name TEXT NOT NULL,
                    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    password_hash BLOB NOT NULL,
                    salt BLOB NOT NULL,
                    created_at TEXT NOT NULL,
                    last_login TEXT
                );
                CREATE TABLE IF NOT EXISTS grades (
                    username TEXT PRIMARY KEY COLLATE NOCASE,
                    data TEXT NOT NULL
                );
                """
            )
        finally:
            db.close()

    def get_db():
        if "db" not in g:
            g.db = connect_db()
        return g.db

    @app.before_request
    def load_user():
        nonlocal initialized
        if not initialized:
            with init_lock:
                if not initialized:
                    init_db()
                    initialized = True
        username = session.get("username")
        g.user = None
        if username:
            g.user = get_db().execute(
                "SELECT full_name, username FROM users WHERE username = ?",
                (username,),
            ).fetchone()
            if g.user is None:
                session.clear()

    @app.teardown_appcontext
    def close_db(_error=None):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    def login_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if g.user is None:
                flash("Please log in to continue.", "info")
                return redirect(url_for("login"))
            return view(*args, **kwargs)

        return wrapped

    def password_hash(password, salt):
        return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)

    def valid_number(value):
        try:
            number = float(value)
        except (TypeError, ValueError):
            return None
        return number if math.isfinite(number) else None

    def load_grades(username):
        record = get_db().execute(
            "SELECT data FROM grades WHERE username = ?", (username,)
        ).fetchone()
        if record is None:
            return json.loads(json.dumps(DEFAULT_DATA))
        data = json.loads(record["data"])
        if len(data.get("rows", [])) != len(COMPONENTS):
            data["rows"] = [[0, 100] for _ in COMPONENTS]
        data.setdefault("target", 85)
        data.setdefault("wf", 50)
        return data

    def save_grades(username, data):
        get_db().execute(
            "INSERT OR REPLACE INTO grades(username, data) VALUES (?, ?)",
            (username, json.dumps(data)),
        )
        get_db().commit()

    def percentage(row):
        score, total = row
        return min(100, score / total * 100) if total > 0 else 0

    def average(data):
        return sum(
            percentage(row) * weight / 100
            for row, (_, weight) in zip(data["rows"], COMPONENTS)
        )

    def needed_grade(data):
        weight = data["wf"] / 100
        return (data["target"] - average(data) * (1 - weight)) / weight

    def format_percent(number):
        return f"{number:.2f}%"

    def needed_text(data):
        needed = needed_grade(data)
        if needed > 100:
            return "> 100%"
        if needed <= 0:
            return "0.00%"
        return format_percent(needed)

    def standing(value):
        if value >= 90:
            return "Excellent"
        if value >= 85:
            return "Very Good"
        if value >= 75:
            return "Satisfactory"
        return "Needs Improvement"

    @app.context_processor
    def inject_common():
        return {"subject": SUBJECT, "components": COMPONENTS}

    @app.get("/")
    @login_required
    def dashboard():
        data = load_grades(g.user["username"])
        return render_template(
            "dashboard.html",
            data=data,
            average=average(data),
            needed_text=needed_text(data),
            format_percent=format_percent,
        )

    @app.route("/signup", methods=["GET", "POST"])
    def signup():
        if request.method == "POST":
            name = request.form.get("name", "").strip()
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            confirm = request.form.get("confirm", "")
            error = None
            if not name or not username or not password or not confirm:
                error = "Please fill in every field."
            elif len(username) < 3 or len(username) > 64 or any(
                char.isspace() for char in username
            ):
                error = "Username must be 3+ characters with no spaces."
            elif len(name) > 120:
                error = "Full name must be 120 characters or fewer."
            elif len(password) < 6:
                error = "Password must be at least 6 characters."
            elif len(password) > 256:
                error = "Password must be 256 characters or fewer."
            elif password != confirm:
                error = "Passwords do not match."
            if error:
                flash(error, "error")
            else:
                salt = os.urandom(16)
                try:
                    get_db().execute(
                        """INSERT INTO users
                           (full_name, username, password_hash, salt, created_at)
                           VALUES (?, ?, ?, ?, ?)""",
                        (
                            name,
                            username,
                            password_hash(password, salt),
                            salt,
                            datetime.now().isoformat(timespec="seconds"),
                        ),
                    )
                    get_db().commit()
                except sqlite3.IntegrityError:
                    flash("That username is already taken.", "error")
                else:
                    flash("Account created. You can now log in.", "success")
                    return redirect(url_for("login"))
        return render_template("auth.html", mode="signup")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            user = get_db().execute(
                """SELECT full_name, username, password_hash, salt
                   FROM users WHERE username = ?""",
                (username,),
            ).fetchone()
            salt = user["salt"] if user else bytes(16)
            expected_hash = user["password_hash"] if user else bytes(32)
            matches = hmac.compare_digest(
                expected_hash, password_hash(password, salt)
            )
            if user and matches:
                get_db().execute(
                    "UPDATE users SET last_login = ? WHERE username = ?",
                    (datetime.now().isoformat(timespec="seconds"), user["username"]),
                )
                get_db().commit()
                session.clear()
                session["username"] = user["username"]
                return redirect(url_for("dashboard"))
            flash("Incorrect username or password.", "error")
        return render_template("auth.html", mode="login")

    @app.post("/logout")
    @login_required
    def logout():
        session.clear()
        flash("You have been signed out.", "info")
        return redirect(url_for("login"))

    @app.route("/calculator", methods=["GET", "POST"])
    @login_required
    def calculator():
        data = load_grades(g.user["username"])
        if request.method == "POST":
            rows = []
            for index in range(len(COMPONENTS)):
                score = valid_number(request.form.get(f"score_{index}"))
                total = valid_number(request.form.get(f"total_{index}"))
                if score is None or total is None or score < 0 or total < 0:
                    flash("Scores and totals must be valid non-negative numbers.", "error")
                    break
                rows.append([score, total])
            else:
                data["rows"] = rows
                save_grades(g.user["username"], data)
                flash("Grades saved.", "success")
        return render_template(
            "calculator.html",
            data=data,
            average=average(data),
            standing=standing,
            percentage=percentage,
            format_percent=format_percent,
        )

    @app.route("/predictor", methods=["GET", "POST"])
    @login_required
    def predictor():
        data = load_grades(g.user["username"])
        if request.method == "POST":
            target = valid_number(request.form.get("target"))
            weight = valid_number(request.form.get("wf"))
            if target is None or weight is None:
                flash("Enter valid numbers for target and final-term weight.", "error")
            else:
                data["target"] = min(100, max(0, target))
                data["wf"] = min(99, max(1, weight))
                save_grades(g.user["username"], data)
                flash("Prediction settings saved.", "success")
        return render_template(
            "predictor.html",
            data=data,
            average=average(data),
            needed=needed_grade(data),
            needed_text=needed_text(data),
            format_percent=format_percent,
        )

    @app.get("/analyzer")
    @login_required
    def analyzer():
        data = load_grades(g.user["username"])
        results = [
            (name, percentage(row))
            for (name, _), row in zip(COMPONENTS, data["rows"])
        ]
        overall = average(data)
        strongest = max(results, key=lambda item: item[1])
        weakest = min(results, key=lambda item: item[1])
        return render_template(
            "analyzer.html",
            results=results,
            overall=overall,
            strongest=strongest,
            weakest=weakest,
            standing=standing,
            format_percent=format_percent,
        )

    @app.post("/calculator/clear")
    @login_required
    def clear_grades():
        data = load_grades(g.user["username"])
        data["rows"] = [[0, 100] for _ in COMPONENTS]
        save_grades(g.user["username"], data)
        flash("Grade entries cleared.", "info")
        return redirect(url_for("calculator"))

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("error.html", code=404, message="Page not found."), 404

    return app


app = create_app()
