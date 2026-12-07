"""Subscription, fixed ₹29 UPI QR payment, private evidence upload, and WhatsApp confirmation routes."""

from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from models import MCQ, PaymentOrder, db
from services.auth_service import log_user_activity
from services.payment_service import (
    FIXED_PRICE_INR,
    ORIGINAL_PRICE_INR,
    build_upi_uri,
    build_whatsapp_confirmation_url,
    generate_order_id,
    generate_upi_qr_data_uri,
    validate_and_save_screenshot,
    validate_fixed_amount,
)

payment_bp = Blueprint("payment", __name__, url_prefix="/subscription")


@payment_bp.route("/")
@login_required
def subscription():
    total_mcqs = MCQ.query.count()
    orders = (
        PaymentOrder.query.filter_by(user_id=current_user.id)
        .order_by(PaymentOrder.created_at.desc())
        .all()
    )
    return render_template(
        "payment/subscription.html",
        fixed_price=FIXED_PRICE_INR,
        original_price=ORIGINAL_PRICE_INR,
        total_mcqs=total_mcqs,
        orders=orders,
    )


@payment_bp.route("/pay", methods=["GET", "POST"])
@login_required
def upi_payment():
    if current_user.has_full_access:
        flash("Your lifetime subscription is already active!", "success")
        return redirect(url_for("student.dashboard"))

    # Reject any tampered amount parameter sent from client
    if "amount" in request.values:
        try:
            validate_fixed_amount(request.values.get("amount"))
        except ValueError as exc:
            flash(str(exc), "danger")
            return redirect(url_for("payment.subscription"))

    # Reuse an open INITIATED/PAYMENT_PENDING order or create a fresh one
    order = (
        PaymentOrder.query.filter(
            PaymentOrder.user_id == current_user.id,
            PaymentOrder.status.in_(["INITIATED", "PAYMENT_PENDING"]),
        )
        .order_by(PaymentOrder.created_at.desc())
        .first()
    )
    if not order or order.amount_inr != FIXED_PRICE_INR or request.args.get("new") == "1":
        order_id = generate_order_id()
        upi_id = current_app.config["UPI_ID"]
        payee_name = current_app.config["UPI_PAYEE_NAME"]
        upi_uri = build_upi_uri(order_id=order_id, upi_id=upi_id, payee_name=payee_name, amount_inr=FIXED_PRICE_INR)
        order = PaymentOrder(
            order_id=order_id,
            user_id=current_user.id,
            amount_inr=FIXED_PRICE_INR,
            currency="INR",
            upi_id=upi_id,
            upi_uri=upi_uri,
            status="INITIATED",
        )
        db.session.add(order)
        db.session.commit()
        log_user_activity(db, current_user.id, "PAYMENT_ORDER_CREATED", f"Generated UPI order {order.order_id} for ₹29.")

    if request.method == "POST":
        utr = (request.form.get("utr_reference") or "").strip()[:80]
        file_obj = request.files.get("screenshot")
        try:
            if file_obj and file_obj.filename:
                saved_name = validate_and_save_screenshot(
                    file_obj,
                    current_app.config["UPLOAD_FOLDER"],
                    order.order_id,
                    current_app.config["ALLOWED_IMAGE_EXTENSIONS"],
                )
                order.screenshot_filename = saved_name
            if utr:
                order.utr_reference = utr

            # NEVER auto-approve: always mark PAYMENT_PENDING for manual admin verification
            order.status = "PAYMENT_PENDING"
            if current_user.subscription_status != "APPROVED":
                current_user.subscription_status = "PAYMENT_PENDING"
            db.session.commit()
            log_user_activity(
                db,
                current_user.id,
                "PAYMENT_EVIDENCE_SUBMITTED",
                f"Submitted payment proof for order {order.order_id}. Awaiting admin approval.",
            )
            return redirect(url_for("payment.confirmation", order_id=order.order_id))
        except ValueError as exc:
            flash(str(exc), "danger")

    qr_data_uri = generate_upi_qr_data_uri(order.upi_uri)
    whatsapp_url = build_whatsapp_confirmation_url(
        order_id=order.order_id,
        user_name=current_user.full_name,
        user_email=current_user.email,
        whatsapp_number=current_app.config["WHATSAPP_NUMBER"],
    )
    return render_template(
        "payment/upi_payment.html",
        order=order,
        qr_data_uri=qr_data_uri,
        whatsapp_url=whatsapp_url,
        fixed_price=FIXED_PRICE_INR,
        original_price=ORIGINAL_PRICE_INR,
    )


@payment_bp.route("/confirmation/<order_id>")
@login_required
def confirmation(order_id):
    order = PaymentOrder.query.filter_by(order_id=order_id, user_id=current_user.id).first_or_404()
    whatsapp_url = build_whatsapp_confirmation_url(
        order_id=order.order_id,
        user_name=current_user.full_name,
        user_email=current_user.email,
        whatsapp_number=current_app.config["WHATSAPP_NUMBER"],
    )
    return render_template("payment/confirmation.html", order=order, whatsapp_url=whatsapp_url)
