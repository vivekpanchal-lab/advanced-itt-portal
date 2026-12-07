"""
Advanced ITT MCQ Practice Portal — Flask Application Factory
Developed & Managed by Vivek Panchal
"""

import json
import os
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, flash, jsonify, redirect, render_template, request, session, url_for
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_login import LoginManager, current_user, logout_user
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import inspect, text
from werkzeug.middleware.proxy_fix import ProxyFix

from config import Config
from models import MCQ, User, db

load_dotenv()

csrf = CSRFProtect()
login_manager = LoginManager()
login_manager.login_view = "auth.login"
login_manager.login_message = "Please log in to access this page."
login_manager.login_message_category = "info"

limiter = Limiter(key_func=get_remote_address, default_limits=["300 per hour", "60 per minute"])


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


def ensure_single_session_column() -> None:
    """
    Idempotent schema upgrade for already-live PostgreSQL or SQLite databases:
    adds users.active_session_token if missing without losing any existing data.
    """
    inspector = inspect(db.engine)
    if "users" not in inspector.get_table_names():
        return
    cols = {c["name"] for c in inspector.get_columns("users")}
    if "active_session_token" not in cols:
        with db.engine.begin() as conn:
            conn.execute(text("ALTER TABLE users ADD COLUMN active_session_token VARCHAR(64)"))


def seed_mcqs_if_empty(app: Flask) -> int:
    """Import extracted ICAI MCQs from data/extracted_mcqs.json if the mcqs table is empty."""
    if MCQ.query.count() > 0:
        return 0
    json_path = Path(app.root_path) / "data" / "extracted_mcqs.json"
    if not json_path.exists():
        return 0
    items = json.loads(json_path.read_text(encoding="utf-8"))
    for row in items:
        db.session.add(
            MCQ(
                module=row["module"],
                unit=row["unit"],
                chapter=row["chapter"],
                topic=row["topic"],
                source_q_num=row.get("source_q_num"),
                pdf_page=row.get("pdf_page"),
                book_page=row.get("book_page"),
                question_text=row["question_text"],
                option_a=row["option_a"],
                option_b=row["option_b"],
                option_c=row.get("option_c") or "",
                option_d=row.get("option_d") or "",
                correct_option=row.get("correct_option"),
                explanation=row.get("explanation") or "",
                needs_manual_review=bool(row.get("needs_manual_review")),
                review_note=row.get("review_note") or "",
                is_duplicate=bool(row.get("is_duplicate")),
                duplicate_of_id=row.get("duplicate_of_id"),
            )
        )
    db.session.commit()
    return len(items)


def bootstrap_admin_from_env() -> bool:
    """
    Create initial administrator account automatically from ADMIN_EMAIL and ADMIN_PASSWORD
    environment variables if no admin exists yet (essential for Render free tier without shell).
    """
    if User.query.filter_by(role="admin").first():
        return False
    email = (os.environ.get("ADMIN_EMAIL") or "").strip().lower()
    password = os.environ.get("ADMIN_PASSWORD") or ""
    name = (os.environ.get("ADMIN_NAME") or "Vivek Panchal").strip()
    if not email or len(password) < 8:
        return False
    admin = User(
        full_name=name,
        email=email,
        role="admin",
        subscription_status="APPROVED",
        is_active_account=True,
        email_verified=True,
    )
    admin.set_password(password)
    db.session.add(admin)
    db.session.commit()
    return True


def create_app(config_class=Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Trust Render / Nginx reverse-proxy headers for HTTPS URLs and client IP
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    os.makedirs(Path(app.root_path) / "data", exist_ok=True)

    # Initialize extensions
    db.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)
    limiter.init_app(app)

    # Optional Google OAuth 2.0 via Authlib
    if app.config.get("GOOGLE_CLIENT_ID") and app.config.get("GOOGLE_CLIENT_SECRET"):
        try:
            from authlib.integrations.flask_client import OAuth

            oauth = OAuth(app)
            oauth.register(
                name="google",
                server_metadata_url=app.config["GOOGLE_DISCOVERY_URL"],
                client_kwargs={"scope": "openid email profile"},
            )
        except Exception:
            pass

    # Register blueprints
    from routes.admin import admin_bp
    from routes.auth import auth_bp
    from routes.main import main_bp
    from routes.mcq import mcq_bp
    from routes.mock_test import mock_test_bp
    from routes.notifications import notifications_bp
    from routes.payment import payment_bp
    from routes.student import student_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(student_bp)
    app.register_blueprint(mcq_bp)
    app.register_blueprint(mock_test_bp)
    app.register_blueprint(payment_bp)
    app.register_blueprint(notifications_bp)
    app.register_blueprint(admin_bp)

    # Single-Device Simultaneous Login Enforcement
    @app.before_request
    def enforce_single_device_session():
        if request.endpoint == "static" or not current_user.is_authenticated:
            return None
        db_token = current_user.active_session_token
        cookie_token = session.get("active_session_token")
        if db_token and cookie_token != db_token:
            was_admin = current_user.is_admin
            logout_user()
            session.pop("active_session_token", None)
            msg = (
                "You have been logged out because this email was signed in on another device. "
                "Only one active device is allowed per account at a time."
            )
            if request.path.startswith("/api/") or "/api/" in request.path or request.is_json:
                return jsonify({"ok": False, "session_expired": True, "message": msg}), 401
            flash(msg, "warning")
            return redirect(url_for("admin.admin_login" if was_admin else "auth.login"))
        return None

    # Global security headers
    @app.after_request
    def add_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        return response

    # Error handlers
    @app.errorhandler(403)
    def forbidden(_err):
        return render_template("errors/error.html", code=403, title="Access Denied", message="You do not have permission to access this resource."), 403

    @app.errorhandler(404)
    def not_found(_err):
        return render_template("errors/error.html", code=404, title="Page Not Found", message="The requested page could not be found."), 404

    @app.errorhandler(500)
    def server_error(_err):
        return render_template("errors/error.html", code=500, title="Server Error", message="Something went wrong on our end. Please try again."), 500

    with app.app_context():
        db.create_all()
        ensure_single_session_column()
        if not app.config.get("TESTING"):
            seed_mcqs_if_empty(app)
            bootstrap_admin_from_env()

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=os.environ.get("FLASK_ENV") == "development")
