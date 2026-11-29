"""Person A: register, login, logout and student profile."""
import secrets
import sqlite3
from functools import wraps

from flask import (Blueprint, abort, flash, g, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from database import country_counts, get_db

auth_bp = Blueprint("auth", __name__)


# ---------- helpers ----------

def login_required(view):
    """Put @login_required under @app.route to protect a page."""
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def safe_next(target):
    """Only allow redirects inside our own site (e.g. '/profile')."""
    if target and target.startswith("/") and not target.startswith("//"):
        return target
    return url_for("home")


@auth_bp.before_app_request
def load_user_and_check_csrf():
    # 1. Who is logged in?
    g.user = None
    user_id = session.get("user_id")
    if user_id is not None:
        conn = get_db()
        g.user = conn.execute(
            "SELECT id, email, full_name FROM users WHERE id = ?", (user_id,)).fetchone()
        conn.close()

    # 2. CSRF protection: every POST form must send the secret token
    if request.method == "POST":
        sent = request.form.get("csrf_token", "")
        if not sent or sent != session.get("csrf_token"):
            abort(400, "Invalid or missing form token. Go back and try again.")


@auth_bp.app_context_processor
def inject_user_and_csrf():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_hex(16)
    return {"current_user": g.get("user"), "csrf_token": session["csrf_token"]}


# ---------- routes ----------

@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if g.user:
        return redirect(url_for("home"))

    if request.method == "POST":
        name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm", "")

        error = None
        if not name:
            error = "Please enter your name."
        elif "@" not in email or "." not in email:
            error = "Please enter a valid email."
        elif len(password) < 6:
            error = "Password must be at least 6 characters."
        elif password != confirm:
            error = "Passwords do not match."

        if error is None:
            conn = get_db()
            try:
                cur = conn.execute(
                    "INSERT INTO users (email, password_hash, full_name) VALUES (?, ?, ?)",
                    (email, generate_password_hash(password), name))
                conn.commit()
                session.clear()
                session["user_id"] = cur.lastrowid
                flash("Account created! Fill in your profile to get started.", "success")
                return redirect(url_for("auth.profile"))
            except sqlite3.IntegrityError:
                error = "An account with this email already exists."
            finally:
                conn.close()

        flash(error, "danger")
        return render_template("register.html", form=request.form)

    return render_template("register.html", form={})


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("home"))

    next_url = request.args.get("next", "")
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        next_url = request.form.get("next", "")

        conn = get_db()
        user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        conn.close()

        if user and check_password_hash(user["password_hash"], password):
            session.clear()                 # fresh session on login
            session["user_id"] = user["id"]
            flash(f"Welcome back, {user['full_name']}!", "success")
            return redirect(safe_next(next_url))

        flash("Wrong email or password.", "danger")   # same message for both cases
        return render_template("login.html", email=email, next_url=next_url)

    return render_template("login.html", email="", next_url=next_url)


@auth_bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("home"))


@auth_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    conn = get_db()

    if request.method == "POST":
        degree = request.form.get("current_degree", "")
        field = request.form.get("field_of_study", "").strip()
        citizenship = request.form.get("citizenship", "").strip()
        target = request.form.get("target_country", "").strip()
        try:
            gpa = float(request.form["gpa_percent"]) if request.form.get("gpa_percent") else None
            english = float(request.form["english_score"]) if request.form.get("english_score") else None
        except ValueError:
            conn.close()
            flash("GPA and English score must be numbers.", "danger")
            return redirect(url_for("auth.profile"))

        if gpa is not None and not 0 <= gpa <= 100:
            conn.close()
            flash("GPA must be a percentage between 0 and 100.", "danger")
            return redirect(url_for("auth.profile"))
        if english is not None and not 0 <= english <= 9:
            conn.close()
            flash("English (IELTS) score must be between 0 and 9.", "danger")
            return redirect(url_for("auth.profile"))

        exists = conn.execute(
            "SELECT id FROM student_profiles WHERE user_id = ?", (g.user["id"],)).fetchone()
        if exists:
            conn.execute(
                "UPDATE student_profiles SET current_degree=?, field_of_study=?, gpa_percent=?, "
                "english_score=?, citizenship=?, target_country=? WHERE user_id=?",
                (degree or None, field or None, gpa, english, citizenship or None,
                 target or None, g.user["id"]))
        else:
            conn.execute(
                "INSERT INTO student_profiles (user_id, current_degree, field_of_study, "
                "gpa_percent, english_score, citizenship, target_country) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (g.user["id"], degree or None, field or None, gpa, english, citizenship or None,
                 target or None))
        conn.commit()
        conn.close()
        flash("Profile saved.", "success")
        return redirect(url_for("auth.profile"))

    row = conn.execute(
        "SELECT * FROM student_profiles WHERE user_id = ?", (g.user["id"],)).fetchone()
    conn.close()
    return render_template("profile.html", p=row, counts=country_counts())
