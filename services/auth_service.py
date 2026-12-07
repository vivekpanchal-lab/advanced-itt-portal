"""Authentication helpers, password validation, signed tokens, and RBAC decorators."""

import re
import smtplib
from email.message import EmailMessage
from functools import wraps

from flask import abort, current_app, flash, redirect, request, url_for
from flask_login import current_user
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def validate_email(email: str) -> bool:
    return bool(email and EMAIL_RE.match(email.strip()))


def validate_password_strength(password: str):
    """Return (is_valid, error_message)."""
    if not password or len(password) < 8:
        return False, "Password must be at least 8 characters long."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return False, "Password must include at least one letter and one number."
    return True, ""


def generate_signed_token(payload: str, salt: str) -> str:
    serializer = URLSafeTimedSerializer(current_app.config["SECRET_KEY"])
    return serializer.dumps(payload, salt=salt)


def verify_signed_token(token: str, salt: str, max_age: int = 3600):
    serializer = URLSafeTimedSerializer(current_app.config["SECRET_KEY"])
    try:
        return serializer.loads(token, salt=salt, max_age=max_age)
    except (BadSignature, SignatureExpired):
        return None


def send_optional_email(to_email: str, subject: str, body: str) -> bool:
    """Send transactional email if SMTP env vars are configured; otherwise no-op safely."""
    server = current_app.config.get("MAIL_SERVER") or ""
    if not server:
        return False
    try:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = current_app.config.get("MAIL_FROM", "noreply@example.com")
        msg["To"] = to_email
        msg.set_content(body)
        port = int(current_app.config.get("MAIL_PORT", 587))
        with smtplib.SMTP(server, port, timeout=10) as smtp:
            smtp.starttls()
            user = current_app.config.get("MAIL_USERNAME")
            pwd = current_app.config.get("MAIL_PASSWORD")
            if user and pwd:
                smtp.login(user, pwd)
            smtp.send_message(msg)
        return True
    except Exception:
        return False


def admin_required(view_func):
    """Strict RBAC decorator restricting route access to authenticated admin accounts."""
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not current_user.is_authenticated:
            flash("Please sign in with an administrator account.", "warning")
            return redirect(url_for("admin.admin_login", next=request.full_path))
        if not current_user.is_admin:
            abort(403)
        return view_func(*args, **kwargs)
    return wrapped


def log_user_activity(db, user_id: int, action: str, details: str = ""):
    from models.user import UserActivityLog

    entry = UserActivityLog(
        user_id=user_id,
        action=action,
        details=details[:500] if details else "",
        ip_address=request.headers.get("X-Forwarded-For", request.remote_addr or "")[:64],
    )
    db.session.add(entry)
    db.session.commit()
