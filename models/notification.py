"""ICAI official notifications, Advanced ITT important dates, and scraper logs."""

from datetime import datetime, timezone
from models.database import db


def utcnow():
    return datetime.now(timezone.utc)


class ICAINotification(db.Model):
    __tablename__ = "icai_notifications"

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(300), nullable=False)
    published_date = db.Column(db.String(64), nullable=True)
    category = db.Column(db.String(80), nullable=False, default="Announcement")
    summary = db.Column(db.Text, nullable=True)
    source_url = db.Column(db.String(500), nullable=False, unique=True)
    is_advanced_itt_related = db.Column(db.Boolean, nullable=False, default=False, index=True)
    fetched_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)


class ExamDate(db.Model):
    __tablename__ = "exam_dates"

    id = db.Column(db.Integer, primary_key=True)
    exam_cycle = db.Column(db.String(120), nullable=False)
    registration_open_date = db.Column(db.String(80), nullable=True)
    registration_close_date = db.Column(db.String(80), nullable=True)
    exam_date = db.Column(db.String(80), nullable=True)
    admit_card_date = db.Column(db.String(80), nullable=True)
    official_url = db.Column(db.String(500), nullable=False)
    status = db.Column(db.String(40), nullable=False, default="UNANNOUNCED")  # ANNOUNCED | OPEN | CLOSED | UNANNOUNCED
    is_confirmed = db.Column(db.Boolean, nullable=False, default=False)
    last_verified_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)


class NotificationFetchLog(db.Model):
    __tablename__ = "notification_fetch_logs"

    id = db.Column(db.Integer, primary_key=True)
    source_url = db.Column(db.String(500), nullable=False)
    success = db.Column(db.Boolean, nullable=False, default=False)
    items_found = db.Column(db.Integer, nullable=False, default=0)
    error_message = db.Column(db.Text, nullable=True)
    fetched_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
