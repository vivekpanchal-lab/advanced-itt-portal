"""Student dashboard, profile, and account management routes."""

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func

from models import (
    MCQ,
    Bookmark,
    ICAINotification,
    MockTest,
    PaymentOrder,
    UserAttempt,
    db,
)
from services.auth_service import log_user_activity, validate_password_strength

student_bp = Blueprint("student", __name__, url_prefix="/student")


@student_bp.route("/dashboard")
@login_required
def dashboard():
    total_mcqs = MCQ.query.count()
    attempted_distinct = (
        db.session.query(func.count(func.distinct(UserAttempt.mcq_id)))
        .filter(UserAttempt.user_id == current_user.id)
        .scalar()
        or 0
    )
    total_attempts = UserAttempt.query.filter_by(user_id=current_user.id).count()
    correct_attempts = UserAttempt.query.filter_by(user_id=current_user.id, is_correct=True).count()
    graded_attempts = (
        UserAttempt.query.filter(
            UserAttempt.user_id == current_user.id,
            UserAttempt.is_correct.isnot(None),
        ).count()
    )
    accuracy = round((correct_attempts / graded_attempts) * 100, 1) if graded_attempts else 0.0

    bookmarks_count = Bookmark.query.filter_by(user_id=current_user.id).count()
    recent_tests = (
        MockTest.query.filter_by(user_id=current_user.id)
        .order_by(MockTest.started_at.desc())
        .limit(5)
        .all()
    )
    latest_order = (
        PaymentOrder.query.filter_by(user_id=current_user.id)
        .order_by(PaymentOrder.created_at.desc())
        .first()
    )
    latest_notifications = (
        ICAINotification.query.order_by(ICAINotification.fetched_at.desc()).limit(5).all()
    )

    return render_template(
        "student/dashboard.html",
        total_mcqs=total_mcqs,
        attempted_distinct=attempted_distinct,
        total_attempts=total_attempts,
        correct_attempts=correct_attempts,
        accuracy=accuracy,
        bookmarks_count=bookmarks_count,
        recent_tests=recent_tests,
        latest_order=latest_order,
        latest_notifications=latest_notifications,
    )


@student_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        action = request.form.get("action") or "update_profile"
        if action == "update_profile":
            full_name = (request.form.get("full_name") or "").strip()
            if len(full_name) < 2:
                flash("Full name must be at least 2 characters.", "danger")
            else:
                current_user.full_name = full_name
                db.session.commit()
                log_user_activity(db, current_user.id, "PROFILE_UPDATE", "Updated display name.")
                flash("Profile updated successfully.", "success")
        elif action == "change_password":
            old_pw = request.form.get("current_password") or ""
            new_pw = request.form.get("new_password") or ""
            confirm_pw = request.form.get("confirm_password") or ""
            if current_user.password_hash and not current_user.check_password(old_pw):
                flash("Current password is incorrect.", "danger")
            elif new_pw != confirm_pw:
                flash("New passwords do not match.", "danger")
            else:
                ok, err = validate_password_strength(new_pw)
                if not ok:
                    flash(err, "danger")
                else:
                    current_user.set_password(new_pw)
                    db.session.commit()
                    log_user_activity(db, current_user.id, "PASSWORD_CHANGE", "Changed password from profile.")
                    flash("Password changed successfully.", "success")
        return redirect(url_for("student.profile"))

    payment_history = (
        PaymentOrder.query.filter_by(user_id=current_user.id)
        .order_by(PaymentOrder.created_at.desc())
        .all()
    )
    return render_template("student/profile.html", payment_history=payment_history)
