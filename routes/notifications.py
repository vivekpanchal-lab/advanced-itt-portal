"""Live ICAI Notifications and Advanced ITT Examination Important Dates routes."""

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user

from models import ExamDate, ICAINotification, NotificationFetchLog, db
from services.icai_scraper import OFFICIAL_ICAI_SOURCES, fetch_icai_notifications

notifications_bp = Blueprint("notifications", __name__)


@notifications_bp.route("/icai-notifications")
def icai_notifications():
    only_adv_itt = request.args.get("filter") == "adv_itt"
    query = ICAINotification.query
    if only_adv_itt:
        query = query.filter_by(is_advanced_itt_related=True)
    items = query.order_by(ICAINotification.fetched_at.desc()).limit(50).all()
    last_success = (
        NotificationFetchLog.query.filter_by(success=True)
        .order_by(NotificationFetchLog.fetched_at.desc())
        .first()
    )
    last_error = (
        NotificationFetchLog.query.filter_by(success=False)
        .order_by(NotificationFetchLog.fetched_at.desc())
        .first()
    )
    return render_template(
        "notifications/icai_notifications.html",
        notifications=items,
        only_adv_itt=only_adv_itt,
        official_sources=OFFICIAL_ICAI_SOURCES,
        last_success=last_success,
        last_error=last_error,
    )


@notifications_bp.route("/icai-notifications/refresh", methods=["POST"])
def refresh_icai_notifications():
    res = fetch_icai_notifications(db, timeout=current_app.config.get("ICAI_SCRAPE_TIMEOUT", 10))
    if res["saved_or_updated"] > 0:
        flash(f"Refreshed {res['saved_or_updated']} official ICAI notifications.", "success")
    elif res["errors"]:
        flash(
            "Unable to reach official ICAI pages right now. Please check the official ICAI links directly.",
            "warning",
        )
    else:
        flash("Checked official ICAI sources; no new announcements were found.", "info")

    next_page = request.form.get("next") or url_for("notifications.icai_notifications")
    if next_page.startswith("/"):
        return redirect(next_page)
    return redirect(url_for("notifications.icai_notifications"))


@notifications_bp.route("/advanced-itt-important-dates")
def important_dates():
    dates = ExamDate.query.order_by(ExamDate.last_verified_at.desc()).all()
    adv_itt_notices = (
        ICAINotification.query.filter_by(is_advanced_itt_related=True)
        .order_by(ICAINotification.fetched_at.desc())
        .limit(10)
        .all()
    )
    return render_template(
        "notifications/important_dates.html",
        exam_dates=dates,
        adv_itt_notices=adv_itt_notices,
        official_sources=OFFICIAL_ICAI_SOURCES,
    )
