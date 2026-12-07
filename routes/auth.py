"""User registration and login with 6-digit Email OTP verification, Google OAuth 2.0, single-device session lock, logout, forgot password, and email verification."""

from datetime import datetime, timedelta, timezone
import secrets

from flask import Blueprint, current_app, flash, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user
from werkzeug.security import generate_password_hash

from models import EmailOTP, User, db
from services.auth_service import (
    generate_signed_token,
    is_smtp_configured,
    log_user_activity,
    send_optional_email,
    validate_email,
    validate_password_strength,
    validate_real_email_domain,
    verify_signed_token,
)

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


def _establish_single_device_login(user: User, remember: bool = False) -> None:
    """Rotate user's DB session token and store it in this device's cookie session."""
    token = user.rotate_session_token()
    user.last_login_at = datetime.now(timezone.utc)
    db.session.commit()
    login_user(user, remember=remember)
    session["active_session_token"] = token


def _issue_and_send_otp(full_name: str, email: str, password_hash: str, purpose: str = "register") -> bool:
    """Generate a 6-digit OTP, save hashed record in EmailOTP, and email it."""
    otp_code = f"{secrets.randbelow(900000) + 100000}"
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=int(current_app.config.get("OTP_EXPIRY_MINUTES", 10)))

    # Clear any older pending OTPs for this email
    EmailOTP.query.filter_by(email=email).delete()
    record = EmailOTP(
        email=email,
        full_name=full_name,
        password_hash=password_hash or "oauth-or-existing",
        otp_hash="",
        attempts=0,
        expires_at=expires_at,
        created_at=now,
    )
    record.set_otp(otp_code)
    db.session.add(record)
    db.session.commit()

    action_label = "sign in to" if purpose == "login" else "activate"
    body = (
        f"Hi {full_name},\n\n"
        f"Your 6-digit verification OTP to {action_label} your Advanced ITT MCQ Practice Portal account is:\n\n"
        f"    {otp_code}\n\n"
        f"This code expires in {current_app.config.get('OTP_EXPIRY_MINUTES', 10)} minutes. "
        "Do not share it with anyone.\n\n"
        "— Advanced ITT MCQ Practice Portal (Vivek Panchal)\n"
    )
    subject = (
        f"{otp_code} is your Advanced ITT Portal Login OTP"
        if purpose == "login"
        else f"{otp_code} is your Advanced ITT Portal Verification OTP"
    )
    return send_optional_email(email, subject, body)


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("student.dashboard"))

    if request.method == "POST":
        full_name = (request.form.get("full_name") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        confirm_password = request.form.get("confirm_password") or ""

        if not full_name or len(full_name) < 2:
            flash("Please enter your full name.", "danger")
            return render_template("auth/register.html", full_name=full_name, email=email)
        email_ok, email_err = validate_real_email_domain(email, check_dns=not current_app.config.get("TESTING"))
        if not email_ok:
            flash(email_err, "danger")
            return render_template("auth/register.html", full_name=full_name, email=email)
        if password != confirm_password:
            flash("Passwords do not match.", "danger")
            return render_template("auth/register.html", full_name=full_name, email=email)
        ok, err = validate_password_strength(password)
        if not ok:
            flash(err, "danger")
            return render_template("auth/register.html", full_name=full_name, email=email)
        if User.query.filter_by(email=email).first():
            flash("An account with this email already exists. Please log in.", "warning")
            return redirect(url_for("auth.login"))

        pw_hash = generate_password_hash(password, method="pbkdf2:sha256", salt_length=16)

        # When SMTP is configured on the server, enforce mandatory 6-digit Email OTP verification
        if is_smtp_configured():
            sent = _issue_and_send_otp(full_name, email, pw_hash, purpose="register")
            if not sent:
                flash("Could not send the verification OTP email right now. Please try again in a moment or use Sign in with Google.", "danger")
                return render_template("auth/register.html", full_name=full_name, email=email)
            session["pending_otp_email"] = email
            session["pending_otp_purpose"] = "register"
            flash(f"A 6-digit verification OTP has been sent to {email}.", "info")
            return redirect(url_for("auth.verify_otp"))

        # Fallback when SMTP env vars are not configured yet (e.g. local dev / automated tests)
        user = User(
            full_name=full_name,
            email=email,
            password_hash=pw_hash,
            role="student",
            subscription_status="FREE_TRIAL",
            trial_attempts_used=0,
        )
        db.session.add(user)
        db.session.commit()

        _establish_single_device_login(user)
        log_user_activity(db, user.id, "REGISTER", "New free student account registered.")
        flash("Welcome! Your free account is ready with 5 free trial MCQ attempts.", "success")
        return redirect(url_for("student.dashboard"))

    return render_template("auth/register.html")


@auth_bp.route("/verify-otp", methods=["GET", "POST"])
def verify_otp():
    if current_user.is_authenticated:
        return redirect(url_for("student.dashboard"))

    pending_email = session.get("pending_otp_email")
    purpose = session.get("pending_otp_purpose", "register")
    if not pending_email:
        flash("No pending verification found. Please log in or register first.", "warning")
        return redirect(url_for("auth.login" if purpose == "login" else "auth.register"))

    record = EmailOTP.query.filter_by(email=pending_email).order_by(EmailOTP.created_at.desc()).first()
    if not record:
        session.pop("pending_otp_email", None)
        session.pop("pending_otp_purpose", None)
        flash("Verification session expired. Please try again.", "warning")
        return redirect(url_for("auth.login" if purpose == "login" else "auth.register"))

    if request.method == "POST":
        code = (request.form.get("otp_code") or "").strip()
        now = datetime.now(timezone.utc)
        exp = record.expires_at
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)

        if now > exp:
            db.session.delete(record)
            db.session.commit()
            session.pop("pending_otp_email", None)
            session.pop("pending_otp_purpose", None)
            flash("Your OTP has expired. Please request a fresh code.", "danger")
            return redirect(url_for("auth.login" if purpose == "login" else "auth.register"))

        if record.attempts >= 5:
            db.session.delete(record)
            db.session.commit()
            session.pop("pending_otp_email", None)
            session.pop("pending_otp_purpose", None)
            flash("Too many incorrect OTP attempts. Please try again to request a new code.", "danger")
            return redirect(url_for("auth.login" if purpose == "login" else "auth.register"))

        if not record.verify_otp(code):
            record.attempts += 1
            db.session.commit()
            remaining = max(0, 5 - record.attempts)
            flash(f"Incorrect OTP code. {remaining} attempt(s) remaining.", "danger")
            return render_template("auth/verify_otp.html", pending_email=pending_email, purpose=purpose)

        # OTP verified! Complete either LOGIN or REGISTER
        if purpose == "login":
            user = User.query.filter_by(email=record.email).first()
            db.session.delete(record)
            db.session.commit()
            remember = bool(session.pop("pending_otp_remember", False))
            next_url = session.pop("pending_otp_next", None)
            session.pop("pending_otp_email", None)
            session.pop("pending_otp_purpose", None)
            if not user or not user.is_active:
                flash("Account not found or suspended.", "danger")
                return redirect(url_for("auth.login"))
            user.email_verified = True
            had_other_session = bool(user.active_session_token)
            _establish_single_device_login(user, remember=remember)
            log_user_activity(db, user.id, "LOGIN_OTP_VERIFIED", "Verified 6-digit login OTP (single-device session rotated).")
            if had_other_session:
                flash("Email OTP verified! Any previous session on another device has been logged out.", "info")
            else:
                flash("Email OTP verified! Welcome back.", "success")
            if next_url and next_url.startswith("/"):
                return redirect(next_url)
            return redirect(url_for("admin.dashboard") if user.is_admin else url_for("student.dashboard"))

        # Registration flow
        if User.query.filter_by(email=record.email).first():
            db.session.delete(record)
            db.session.commit()
            session.pop("pending_otp_email", None)
            session.pop("pending_otp_purpose", None)
            flash("Account already exists. Please log in.", "info")
            return redirect(url_for("auth.login"))

        user = User(
            full_name=record.full_name,
            email=record.email,
            password_hash=record.password_hash,
            role="student",
            email_verified=True,
            subscription_status="FREE_TRIAL",
            trial_attempts_used=0,
        )
        db.session.add(user)
        db.session.delete(record)
        db.session.commit()
        session.pop("pending_otp_email", None)
        session.pop("pending_otp_purpose", None)

        _establish_single_device_login(user)
        log_user_activity(db, user.id, "REGISTER_OTP_VERIFIED", "Verified 6-digit email OTP and registered.")
        flash("Email verified! Welcome to Advanced ITT MCQ Practice Portal (5 free trial MCQs unlocked).", "success")
        return redirect(url_for("student.dashboard"))

    return render_template("auth/verify_otp.html", pending_email=pending_email, purpose=purpose)


@auth_bp.route("/resend-otp", methods=["POST"])
def resend_otp():
    pending_email = session.get("pending_otp_email")
    purpose = session.get("pending_otp_purpose", "register")
    if not pending_email:
        return redirect(url_for("auth.login" if purpose == "login" else "auth.register"))

    record = EmailOTP.query.filter_by(email=pending_email).order_by(EmailOTP.created_at.desc()).first()
    if not record:
        return redirect(url_for("auth.login" if purpose == "login" else "auth.register"))

    now = datetime.now(timezone.utc)
    created = record.created_at
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    if (now - created).total_seconds() < 60:
        wait_s = int(60 - (now - created).total_seconds())
        flash(f"Please wait {wait_s} seconds before requesting a new OTP.", "warning")
        return redirect(url_for("auth.verify_otp"))

    sent = _issue_and_send_otp(record.full_name, record.email, record.password_hash, purpose=purpose)
    if sent:
        flash(f"A new 6-digit OTP has been sent to {pending_email}.", "success")
    else:
        flash("Failed to resend OTP email. Please try again shortly.", "danger")
    return redirect(url_for("auth.verify_otp"))


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("admin.dashboard") if current_user.is_admin else url_for("student.dashboard"))

    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        remember = bool(request.form.get("remember"))
        next_url = request.args.get("next")

        email_ok, email_err = validate_real_email_domain(email, check_dns=not current_app.config.get("TESTING"))
        if not email_ok:
            flash(email_err, "danger")
            return render_template("auth/login.html", email=email)
        user = User.query.filter_by(email=email).first()
        if not user or not user.check_password(password):
            flash("Invalid email address or password.", "danger")
            return render_template("auth/login.html", email=email)
        if not user.is_active:
            flash("Your account is currently suspended. Please contact the administrator.", "danger")
            return render_template("auth/login.html", email=email)

        # Enforce 6-digit Email OTP on student email/password login whenever SMTP is configured
        if is_smtp_configured() and not user.is_admin:
            sent = _issue_and_send_otp(user.full_name, user.email, user.password_hash or "", purpose="login")
            if not sent:
                flash("Could not send the login OTP email right now. Please try again or use Sign in with Google.", "danger")
                return render_template("auth/login.html", email=email)
            session["pending_otp_email"] = user.email
            session["pending_otp_purpose"] = "login"
            session["pending_otp_remember"] = remember
            if next_url and next_url.startswith("/"):
                session["pending_otp_next"] = next_url
            flash(f"A 6-digit login OTP has been sent to {user.email}.", "info")
            return redirect(url_for("auth.verify_otp"))

        had_other_session = bool(user.active_session_token)
        _establish_single_device_login(user, remember=remember)
        log_user_activity(db, user.id, "LOGIN", "Logged in with email & password (single-device session rotated).")
        if had_other_session:
            flash("Signed in successfully. Any previous session on another device has been logged out.", "info")
        if next_url and next_url.startswith("/"):
            return redirect(next_url)
        return redirect(url_for("admin.dashboard") if user.is_admin else url_for("student.dashboard"))

    return render_template("auth/login.html")


@auth_bp.route("/google")
def google_login():
    oauth = current_app.extensions.get("authlib.integrations.flask_client")
    if not oauth or not current_app.config.get("GOOGLE_CLIENT_ID"):
        return render_template("auth/google_login.html", oauth_configured=False)
    redirect_uri = url_for("auth.google_callback", _external=True)
    return oauth.google.authorize_redirect(redirect_uri)


@auth_bp.route("/google/callback")
def google_callback():
    oauth = current_app.extensions.get("authlib.integrations.flask_client")
    if not oauth or not current_app.config.get("GOOGLE_CLIENT_ID"):
        flash("Google OAuth 2.0 is not configured on this server.", "warning")
        return redirect(url_for("auth.login"))

    token = oauth.google.authorize_access_token()
    userinfo = token.get("userinfo") or oauth.google.userinfo()
    email = (userinfo.get("email") or "").strip().lower()
    google_sub = str(userinfo.get("sub") or "")
    full_name = (userinfo.get("name") or email.split("@")[0]).strip()

    if not email:
        flash("Could not retrieve email from Google account.", "danger")
        return redirect(url_for("auth.login"))

    user = User.query.filter((User.google_id == google_sub) | (User.email == email)).first()
    if not user:
        user = User(
            full_name=full_name,
            email=email,
            google_id=google_sub,
            role="student",
            email_verified=bool(userinfo.get("email_verified", True)),
            subscription_status="FREE_TRIAL",
            trial_attempts_used=0,
        )
        db.session.add(user)
        db.session.commit()
    else:
        if not user.google_id and google_sub:
            user.google_id = google_sub
        if not user.is_active:
            flash("Your account is suspended. Please contact the administrator.", "danger")
            return redirect(url_for("auth.login"))

    _establish_single_device_login(user)
    log_user_activity(db, user.id, "GOOGLE_LOGIN", "Authenticated via Google OAuth 2.0 (single-device session rotated).")
    flash(f"Signed in as {user.full_name} via Google.", "success")
    return redirect(url_for("student.dashboard"))


@auth_bp.route("/logout", methods=["POST", "GET"])
@login_required
def logout():
    uid = current_user.id
    current_user.active_session_token = None
    db.session.commit()
    session.pop("active_session_token", None)
    logout_user()
    log_user_activity(db, uid, "LOGOUT", "User logged out.")
    flash("You have been logged out securely.", "info")
    return redirect(url_for("main.home"))


@auth_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    reset_demo_link = None
    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        user = User.query.filter_by(email=email).first()
        if user:
            token = generate_signed_token(user.email, salt="password-reset")
            reset_url = url_for("auth.reset_password", token=token, _external=True)
            sent = send_optional_email(
                user.email,
                "Password Reset — Advanced ITT MCQ Practice Portal",
                f"Hi {user.full_name},\n\nReset your password using the link below (valid for 1 hour):\n{reset_url}\n",
            )
            if not sent and current_app.debug:
                reset_demo_link = reset_url
        flash("If an account exists for that email, a password reset link has been issued.", "info")
    return render_template("auth/forgot_password.html", reset_demo_link=reset_demo_link)


@auth_bp.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    email = verify_signed_token(token, salt="password-reset", max_age=3600)
    if not email:
        flash("This password reset link is invalid or has expired.", "danger")
        return redirect(url_for("auth.forgot_password"))

    user = User.query.filter_by(email=email).first_or_404()
    if request.method == "POST":
        password = request.form.get("password") or ""
        confirm = request.form.get("confirm_password") or ""
        if password != confirm:
            flash("Passwords do not match.", "danger")
            return render_template("auth/reset_password.html", token=token)
        ok, err = validate_password_strength(password)
        if not ok:
            flash(err, "danger")
            return render_template("auth/reset_password.html", token=token)
        user.set_password(password)
        user.active_session_token = None  # Force logout on all existing devices after password reset
        db.session.commit()
        log_user_activity(db, user.id, "PASSWORD_RESET", "Password updated via signed reset token.")
        flash("Your password has been updated. Please log in.", "success")
        return redirect(url_for("auth.login"))

    return render_template("auth/reset_password.html", token=token)


@auth_bp.route("/verify-email/<token>")
def verify_email(token):
    email = verify_signed_token(token, salt="email-verify", max_age=86400)
    if not email:
        flash("Verification link is invalid or expired.", "danger")
        return redirect(url_for("main.home"))
    user = User.query.filter_by(email=email).first_or_404()
    user.email_verified = True
    db.session.commit()
    flash("Your email address has been verified!", "success")
    return redirect(url_for("student.dashboard") if current_user.is_authenticated else url_for("auth.login"))
