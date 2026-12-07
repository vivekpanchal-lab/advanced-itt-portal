"""Dedicated Administrator Login, Dashboard, Payment Approval, User, MCQ, and Notification Management."""

import json
import os
from datetime import datetime, timezone
from pathlib import Path

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)
from flask_login import current_user, login_user
from sqlalchemy import func

from models import (
    MCQ,
    AdminApprovalLog,
    ExamDate,
    ICAINotification,
    NotificationFetchLog,
    PaymentOrder,
    User,
    UserActivityLog,
    db,
)
from services.auth_service import admin_required, log_user_activity
from services.icai_scraper import fetch_icai_notifications
from services.payment_service import approve_payment_order, reject_payment_order

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


@admin_bp.route("/login", methods=["GET", "POST"])
def admin_login():
    if current_user.is_authenticated and current_user.is_admin:
        return redirect(url_for("admin.dashboard"))

    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        user = User.query.filter_by(email=email, role="admin").first()
        if not user or not user.check_password(password):
            flash("Invalid administrator credentials.", "danger")
            return render_template("admin/login.html", email=email)
        token = user.rotate_session_token()
        user.last_login_at = datetime.now(timezone.utc)
        db.session.commit()
        login_user(user)
        session['active_session_token'] = token
        log_user_activity(db, user.id, "ADMIN_LOGIN", "Administrator signed in.")
        return redirect(url_for("admin.dashboard"))

    return render_template("admin/login.html")


@admin_bp.route("/dashboard")
@admin_required
def dashboard():
    total_users = User.query.filter_by(role="student").count()
    trial_users = User.query.filter_by(role="student", subscription_status="FREE_TRIAL").count()
    pending_payments = PaymentOrder.query.filter_by(status="PAYMENT_PENDING").count()
    approved_subs = User.query.filter_by(role="student", subscription_status="APPROVED").count()
    rejected_payments = PaymentOrder.query.filter_by(status="REJECTED").count()
    total_revenue = (
        db.session.query(func.coalesce(func.sum(PaymentOrder.amount_inr), 0))
        .filter(PaymentOrder.status == "APPROVED")
        .scalar()
        or 0
    )
    total_mcqs = MCQ.query.count()
    flagged_mcqs = MCQ.query.filter_by(needs_manual_review=True).count()
    recent_orders = PaymentOrder.query.order_by(PaymentOrder.created_at.desc()).limit(8).all()
    recent_logs = AdminApprovalLog.query.order_by(AdminApprovalLog.created_at.desc()).limit(8).all()

    return render_template(
        "admin/dashboard.html",
        total_users=total_users,
        trial_users=trial_users,
        pending_payments=pending_payments,
        approved_subs=approved_subs,
        rejected_payments=rejected_payments,
        total_revenue=total_revenue,
        total_mcqs=total_mcqs,
        flagged_mcqs=flagged_mcqs,
        recent_orders=recent_orders,
        recent_logs=recent_logs,
    )


@admin_bp.route("/payments")
@admin_required
def payments():
    status_filter = (request.args.get("status") or "").strip().upper()
    query = PaymentOrder.query
    if status_filter in ("INITIATED", "PAYMENT_PENDING", "APPROVED", "REJECTED"):
        query = query.filter_by(status=status_filter)
    orders = query.order_by(PaymentOrder.created_at.desc()).all()
    audit_logs = AdminApprovalLog.query.order_by(AdminApprovalLog.created_at.desc()).limit(30).all()
    return render_template(
        "admin/payments.html",
        orders=orders,
        status_filter=status_filter,
        audit_logs=audit_logs,
    )


@admin_bp.route("/payments/<int:order_pk>/approve", methods=["POST"])
@admin_required
def approve_payment(order_pk):
    order = PaymentOrder.query.get_or_404(order_pk)
    note = (request.form.get("admin_note") or "").strip()
    try:
        approve_payment_order(db, order, current_user, admin_note=note)
        log_user_activity(db, current_user.id, "ADMIN_APPROVE_PAYMENT", f"Approved order {order.order_id}.")
        flash(f"Order {order.order_id} approved. Full MCQ access unlocked for {order.user.email}.", "success")
    except ValueError as exc:
        flash(str(exc), "warning")
    return redirect(url_for("admin.payments"))


@admin_bp.route("/payments/<int:order_pk>/reject", methods=["POST"])
@admin_required
def reject_payment(order_pk):
    order = PaymentOrder.query.get_or_404(order_pk)
    reason = (request.form.get("rejection_reason") or "").strip()
    note = (request.form.get("admin_note") or "").strip()
    try:
        reject_payment_order(db, order, current_user, rejection_reason=reason, admin_note=note)
        log_user_activity(db, current_user.id, "ADMIN_REJECT_PAYMENT", f"Rejected order {order.order_id}: {reason}")
        flash(f"Order {order.order_id} rejected. Access remains locked.", "info")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("admin.payments"))


@admin_bp.route("/payments/screenshot/<filename>")
@admin_required
def view_screenshot(filename):
    """Serve private payment screenshots ONLY to authenticated admins."""
    safe = os.path.basename(filename)
    if safe != filename:
        abort(400)
    return send_from_directory(current_app.config["UPLOAD_FOLDER"], safe)


@admin_bp.route("/users")
@admin_required
def users():
    q = (request.args.get("q") or "").strip()
    query = User.query.filter_by(role="student")
    if q:
        like = f"%{q}%"
        query = query.filter((User.full_name.ilike(like)) | (User.email.ilike(like)))
    student_list = query.order_by(User.created_at.desc()).all()
    recent_activity = UserActivityLog.query.order_by(UserActivityLog.created_at.desc()).limit(25).all()
    return render_template("admin/users.html", users=student_list, search_q=q, recent_activity=recent_activity)


@admin_bp.route("/users/<int:user_id>/toggle-suspend", methods=["POST"])
@admin_required
def toggle_suspend_user(user_id):
    user = User.query.get_or_404(user_id)
    if user.is_admin:
        flash("Cannot suspend an administrator account.", "danger")
        return redirect(url_for("admin.users"))
    if user.subscription_status == "SUSPENDED" or not user.is_active_account:
        user.is_active_account = True
        user.subscription_status = "APPROVED" if user.subscription_approved_at else "FREE_TRIAL"
        flash(f"Reactivated account for {user.email}.", "success")
    else:
        user.is_active_account = False
        user.subscription_status = "SUSPENDED"
        flash(f"Suspended account for {user.email}.", "warning")
    db.session.commit()
    return redirect(url_for("admin.users"))


@admin_bp.route("/mcqs", methods=["GET", "POST"])
@admin_required
def mcqs():
    if request.method == "POST":
        action = request.form.get("action") or "add"
        if action == "add":
            mcq = MCQ(
                module=(request.form.get("module") or "Module 1").strip(),
                unit=(request.form.get("unit") or "General").strip(),
                chapter=(request.form.get("chapter") or "General").strip(),
                topic=(request.form.get("topic") or "General").strip(),
                question_text=(request.form.get("question_text") or "").strip(),
                option_a=(request.form.get("option_a") or "").strip(),
                option_b=(request.form.get("option_b") or "").strip(),
                option_c=(request.form.get("option_c") or "").strip(),
                option_d=(request.form.get("option_d") or "").strip(),
                correct_option=(request.form.get("correct_option") or "").strip().upper() or None,
                explanation=(request.form.get("explanation") or "").strip(),
                needs_manual_review=not bool((request.form.get("correct_option") or "").strip()),
            )
            db.session.add(mcq)
            db.session.commit()
            flash(f"Added MCQ #{mcq.id}.", "success")
        elif action == "edit":
            mcq = MCQ.query.get_or_404(int(request.form.get("mcq_id")))
            mcq.question_text = (request.form.get("question_text") or mcq.question_text).strip()
            mcq.option_a = (request.form.get("option_a") or mcq.option_a).strip()
            mcq.option_b = (request.form.get("option_b") or mcq.option_b).strip()
            mcq.option_c = (request.form.get("option_c") or "").strip()
            mcq.option_d = (request.form.get("option_d") or "").strip()
            corr = (request.form.get("correct_option") or "").strip().upper()
            mcq.correct_option = corr if corr in ("A", "B", "C", "D") else None
            mcq.explanation = (request.form.get("explanation") or "").strip()
            mcq.needs_manual_review = mcq.correct_option is None
            if mcq.correct_option:
                mcq.review_note = "Verified by administrator."
            db.session.commit()
            flash(f"Updated MCQ #{mcq.id}.", "success")
        elif action == "delete":
            mcq = MCQ.query.get_or_404(int(request.form.get("mcq_id")))
            db.session.delete(mcq)
            db.session.commit()
            flash(f"Deleted MCQ #{mcq.id}.", "info")
        return redirect(url_for("admin.mcqs"))

    filt = (request.args.get("filter") or "all").strip().lower()
    chapter = (request.args.get("chapter") or "").strip()
    page = max(1, int(request.args.get("page") or 1))
    query = MCQ.query
    if filt == "flagged":
        query = query.filter_by(needs_manual_review=True)
    elif filt == "duplicates":
        query = query.filter_by(is_duplicate=True)
    if chapter:
        query = query.filter_by(chapter=chapter)

    pagination = query.order_by(MCQ.id.asc()).paginate(page=page, per_page=25, error_out=False)
    chapters = [r[0] for r in db.session.query(func.distinct(MCQ.chapter)).order_by(MCQ.chapter).all()]

    report_path = Path(current_app.root_path) / "data" / "mcq_import_report.json"
    import_report = json.loads(report_path.read_text(encoding="utf-8")) if report_path.exists() else None

    return render_template(
        "admin/mcqs.html",
        mcqs=pagination.items,
        pagination=pagination,
        filt=filt,
        chapter_filter=chapter,
        chapters=chapters,
        import_report=import_report,
    )


@admin_bp.route("/notifications", methods=["GET", "POST"])
@admin_required
def manage_notifications():
    if request.method == "POST":
        action = request.form.get("action") or "refresh"
        if action == "refresh":
            res = fetch_icai_notifications(db, timeout=current_app.config.get("ICAI_SCRAPE_TIMEOUT", 10))
            flash(f"Fetch completed: {res['saved_or_updated']} saved/updated, {len(res['errors'])} errors.", "info")
        elif action == "add_exam_date":
            ed = ExamDate(
                exam_cycle=(request.form.get("exam_cycle") or "").strip(),
                registration_open_date=(request.form.get("registration_open_date") or "").strip() or None,
                registration_close_date=(request.form.get("registration_close_date") or "").strip() or None,
                exam_date=(request.form.get("exam_date") or "").strip() or None,
                admit_card_date=(request.form.get("admit_card_date") or "").strip() or None,
                official_url=(request.form.get("official_url") or "https://advit.icaiexam.icai.org/").strip(),
                status=(request.form.get("status") or "ANNOUNCED").strip(),
                is_confirmed=bool(request.form.get("is_confirmed")),
            )
            db.session.add(ed)
            db.session.commit()
            flash("Saved official Advanced ITT exam date entry.", "success")
        return redirect(url_for("admin.manage_notifications"))

    notifications = ICAINotification.query.order_by(ICAINotification.fetched_at.desc()).limit(30).all()
    fetch_logs = NotificationFetchLog.query.order_by(NotificationFetchLog.fetched_at.desc()).limit(15).all()
    exam_dates = ExamDate.query.order_by(ExamDate.last_verified_at.desc()).all()
    return render_template(
        "admin/notifications.html",
        notifications=notifications,
        fetch_logs=fetch_logs,
        exam_dates=exam_dates,
    )
