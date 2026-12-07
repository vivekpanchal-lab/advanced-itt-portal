"""Payment order, screenshot evidence, and auditable admin approval models."""

from datetime import datetime, timezone
from models.database import db


def utcnow():
    return datetime.now(timezone.utc)


class PaymentOrder(db.Model):
    __tablename__ = "payment_orders"

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.String(40), unique=True, nullable=False, index=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)

    # Server-locked amount (always ₹11 INR)
    amount_inr = db.Column(db.Integer, nullable=False, default=11)
    currency = db.Column(db.String(8), nullable=False, default="INR")
    upi_id = db.Column(db.String(120), nullable=False)
    upi_uri = db.Column(db.Text, nullable=False)

    # Status: INITIATED | PAYMENT_PENDING | APPROVED | REJECTED
    status = db.Column(db.String(32), nullable=False, default="INITIATED", index=True)
    utr_reference = db.Column(db.String(80), nullable=True)
    screenshot_filename = db.Column(db.String(255), nullable=True)
    whatsapp_confirmed_clicked = db.Column(db.Boolean, nullable=False, default=False)

    # Admin review fields
    admin_note = db.Column(db.Text, nullable=True)
    rejection_reason = db.Column(db.Text, nullable=True)
    reviewed_by_admin_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    reviewed_at = db.Column(db.DateTime(timezone=True), nullable=True)

    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    reviewed_by = db.relationship("User", foreign_keys=[reviewed_by_admin_id])
    audit_logs = db.relationship("AdminApprovalLog", backref="payment_order", lazy="dynamic", cascade="all, delete-orphan")


class AdminApprovalLog(db.Model):
    __tablename__ = "admin_approval_logs"

    id = db.Column(db.Integer, primary_key=True)
    payment_order_id = db.Column(db.Integer, db.ForeignKey("payment_orders.id"), nullable=False, index=True)
    admin_user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    action = db.Column(db.String(32), nullable=False)  # APPROVED | REJECTED | NOTE_UPDATED
    previous_status = db.Column(db.String(32), nullable=False)
    new_status = db.Column(db.String(32), nullable=False)
    note = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    admin = db.relationship("User", foreign_keys=[admin_user_id])
