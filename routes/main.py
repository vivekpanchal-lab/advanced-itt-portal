"""Public informational pages: Home, About, Privacy Policy, Terms & Conditions, Contact."""

from flask import Blueprint, flash, redirect, render_template, request, url_for
from sqlalchemy import func

from models import MCQ, ICAINotification, User, db

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def home():
    total_mcqs = MCQ.query.count()
    mod1_count = MCQ.query.filter_by(module="Module 1").count()
    mod2_count = MCQ.query.filter_by(module="Module 2").count()
    chapter_count = db.session.query(func.count(func.distinct(MCQ.chapter))).scalar() or 0
    latest_notifications = (
        ICAINotification.query.order_by(ICAINotification.fetched_at.desc()).limit(4).all()
    )
    return render_template(
        "home.html",
        total_mcqs=total_mcqs,
        mod1_count=mod1_count,
        mod2_count=mod2_count,
        chapter_count=chapter_count,
        latest_notifications=latest_notifications,
    )


@main_bp.route("/about")
def about():
    total_mcqs = MCQ.query.count()
    verified_mcqs = MCQ.query.filter_by(needs_manual_review=False).count()
    flagged_mcqs = MCQ.query.filter_by(needs_manual_review=True).count()
    return render_template(
        "about.html",
        total_mcqs=total_mcqs,
        verified_mcqs=verified_mcqs,
        flagged_mcqs=flagged_mcqs,
    )


@main_bp.route("/privacy-policy")
def privacy_policy():
    return render_template("privacy.html")


@main_bp.route("/terms-and-conditions")
def terms_and_conditions():
    return render_template("terms.html")


@main_bp.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        email = (request.form.get("email") or "").strip()
        message = (request.form.get("message") or "").strip()
        if not name or not email or not message:
            flash("Please fill in your name, email address, and message.", "danger")
        else:
            flash("Thank you for reaching out. For fastest subscription support, you may also message on WhatsApp.", "success")
            return redirect(url_for("main.contact"))
    return render_template("contact.html")
