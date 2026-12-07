"""User, authentication, subscription state, single-device session token, Email OTP, and activity log models."""

import secrets
from datetime import datetime, timezone
from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from models.database import db

SUBSCRIPTION_STATUSES = (
    "FREE_TRIAL",
    "PAYMENT_PENDING",
    "APPROVED",
    "REJECTED",
    "SUSPENDED",
)


def utcnow():
    return datetime.now(timezone.utc)


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(180), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(256), nullable=True)
    google_id = db.Column(db.String(128), unique=True, nullable=True, index=True)
    role = db.Column(db.String(20), nullable=False, default="student")  # 'student' | 'admin'
    is_active_account = db.Column(db.Boolean, nullable=False, default=True)
    email_verified = db.Column(db.Boolean, nullable=False, default=False)

    # Single-device session lock: rotated on every login so older devices are logged out
    active_session_token = db.Column(db.String(64), nullable=True)

    # Subscription & Free Trial tracking (enforced server-side)
    subscription_status = db.Column(db.String(32), nullable=False, default="FREE_TRIAL", index=True)
    trial_attempts_used = db.Column(db.Integer, nullable=False, default=0)
    subscription_approved_at = db.Column(db.DateTime(timezone=True), nullable=True)

    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    last_login_at = db.Column(db.DateTime(timezone=True), nullable=True)

    # Relationships
    attempts = db.relationship("UserAttempt", backref="user", lazy="dynamic", cascade="all, delete-orphan")
    bookmarks = db.relationship("Bookmark", backref="user", lazy="dynamic", cascade="all, delete-orphan")
    mock_tests = db.relationship("MockTest", backref="user", lazy="dynamic", cascade="all, delete-orphan")
    payment_orders = db.relationship(
        "PaymentOrder",
        foreign_keys="PaymentOrder.user_id",
        backref="user",
        lazy="dynamic",
        cascade="all, delete-orphan",
    )
    activity_logs = db.relationship("UserActivityLog", backref="user", lazy="dynamic", cascade="all, delete-orphan")

    def set_password(self, raw_password: str) -> None:
        self.password_hash = generate_password_hash(raw_password, method="pbkdf2:sha256", salt_length=16)

    def check_password(self, raw_password: str) -> bool:
        if not self.password_hash:
            return False
        return check_password_hash(self.password_hash, raw_password)

    def rotate_session_token(self) -> str:
        """Issue a fresh session token so only the most recent device remains logged in."""
        token = secrets.token_hex(32)
        self.active_session_token = token
        return token

    @property
    def is_active(self) -> bool:
        return self.is_active_account and self.subscription_status != "SUSPENDED"

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def has_full_access(self) -> bool:
        return self.is_admin or self.subscription_status == "APPROVED"

    @property
    def trial_remaining(self) -> int:
        if self.has_full_access:
            return 0
        return max(0, 5 - (self.trial_attempts_used or 0))

    def can_attempt_mcq(self) -> bool:
        if not self.is_active:
            return False
        if self.has_full_access:
            return True
        return (self.trial_attempts_used or 0) < 5


class EmailOTP(db.Model):
    """Stores hashed 6-digit email OTPs for pending student registrations (10-minute TTL)."""

    __tablename__ = "email_otps"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(180), nullable=False, index=True)
    full_name = db.Column(db.String(120), nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    otp_hash = db.Column(db.String(256), nullable=False)
    attempts = db.Column(db.Integer, nullable=False, default=0)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    def set_otp(self, code: str) -> None:
        self.otp_hash = generate_password_hash(code, method="pbkdf2:sha256", salt_length=12)

    def verify_otp(self, code: str) -> bool:
        return check_password_hash(self.otp_hash, (code or "").strip())


class UserActivityLog(db.Model):
    __tablename__ = "user_activity_logs"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    action = db.Column(db.String(80), nullable=False)
    details = db.Column(db.Text, nullable=True)
    ip_address = db.Column(db.String(64), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
