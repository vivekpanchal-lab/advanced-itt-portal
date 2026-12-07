"""MCQ question bank, attempts, bookmarks, and mock test models."""

from datetime import datetime, timezone
from models.database import db


def utcnow():
    return datetime.now(timezone.utc)


class MCQ(db.Model):
    __tablename__ = "mcqs"

    id = db.Column(db.Integer, primary_key=True)
    module = db.Column(db.String(40), nullable=False, index=True)      # Module 1 / Module 2
    unit = db.Column(db.String(160), nullable=False, index=True)
    chapter = db.Column(db.String(200), nullable=False, index=True)
    topic = db.Column(db.String(200), nullable=False, index=True)
    source_q_num = db.Column(db.Integer, nullable=True)
    pdf_page = db.Column(db.Integer, nullable=True)
    book_page = db.Column(db.Integer, nullable=True)

    question_text = db.Column(db.Text, nullable=False)
    option_a = db.Column(db.Text, nullable=False)
    option_b = db.Column(db.Text, nullable=False)
    option_c = db.Column(db.Text, nullable=True, default="")
    option_d = db.Column(db.Text, nullable=True, default="")
    correct_option = db.Column(db.String(1), nullable=True)  # 'A','B','C','D' or None if unverified
    explanation = db.Column(db.Text, nullable=True, default="")

    needs_manual_review = db.Column(db.Boolean, nullable=False, default=False, index=True)
    review_note = db.Column(db.Text, nullable=True, default="")
    is_duplicate = db.Column(db.Boolean, nullable=False, default=False, index=True)
    duplicate_of_id = db.Column(db.Integer, nullable=True)

    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    def options_list(self):
        opts = [("A", self.option_a), ("B", self.option_b)]
        if self.option_c:
            opts.append(("C", self.option_c))
        if self.option_d:
            opts.append(("D", self.option_d))
        return opts

    def to_dict(self, include_answer=False):
        data = {
            "id": self.id,
            "module": self.module,
            "unit": self.unit,
            "chapter": self.chapter,
            "topic": self.topic,
            "pdf_page": self.pdf_page,
            "book_page": self.book_page,
            "question_text": self.question_text,
            "options": [{"key": k, "text": v} for k, v in self.options_list()],
            "needs_manual_review": self.needs_manual_review,
        }
        if include_answer:
            data["correct_option"] = self.correct_option
            data["explanation"] = self.explanation or ""
            data["review_note"] = self.review_note or ""
        return data


class UserAttempt(db.Model):
    __tablename__ = "user_attempts"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    mcq_id = db.Column(db.Integer, db.ForeignKey("mcqs.id"), nullable=False, index=True)
    selected_option = db.Column(db.String(1), nullable=False)
    is_correct = db.Column(db.Boolean, nullable=True)  # None if MCQ answer pending manual review
    is_trial_attempt = db.Column(db.Boolean, nullable=False, default=False)
    time_spent_seconds = db.Column(db.Integer, nullable=False, default=0)
    mode = db.Column(db.String(40), nullable=False, default="practice")
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    mcq = db.relationship("MCQ")


class Bookmark(db.Model):
    __tablename__ = "bookmarks"
    __table_args__ = (db.UniqueConstraint("user_id", "mcq_id", name="uq_user_mcq_bookmark"),)

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    mcq_id = db.Column(db.Integer, db.ForeignKey("mcqs.id"), nullable=False, index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    mcq = db.relationship("MCQ")


class MockTest(db.Model):
    __tablename__ = "mock_tests"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    title = db.Column(db.String(160), nullable=False)
    test_type = db.Column(db.String(40), nullable=False, default="full")  # full | chapter | custom
    chapter_filter = db.Column(db.String(200), nullable=True)
    total_questions = db.Column(db.Integer, nullable=False)
    duration_minutes = db.Column(db.Integer, nullable=False, default=60)
    status = db.Column(db.String(24), nullable=False, default="IN_PROGRESS", index=True)  # IN_PROGRESS | COMPLETED | TIMED_OUT

    score = db.Column(db.Integer, nullable=False, default=0)
    attempted_count = db.Column(db.Integer, nullable=False, default=0)
    correct_count = db.Column(db.Integer, nullable=False, default=0)
    wrong_count = db.Column(db.Integer, nullable=False, default=0)
    unanswered_count = db.Column(db.Integer, nullable=False, default=0)
    accuracy_pct = db.Column(db.Float, nullable=False, default=0.0)

    started_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    expires_at = db.Column(db.DateTime(timezone=True), nullable=False)
    completed_at = db.Column(db.DateTime(timezone=True), nullable=True)

    questions = db.relationship(
        "MockTestQuestion",
        backref="mock_test",
        lazy="dynamic",
        order_by="MockTestQuestion.question_order",
        cascade="all, delete-orphan",
    )


class MockTestQuestion(db.Model):
    __tablename__ = "mock_test_questions"
    __table_args__ = (db.UniqueConstraint("mock_test_id", "question_order", name="uq_mock_order"),)

    id = db.Column(db.Integer, primary_key=True)
    mock_test_id = db.Column(db.Integer, db.ForeignKey("mock_tests.id"), nullable=False, index=True)
    mcq_id = db.Column(db.Integer, db.ForeignKey("mcqs.id"), nullable=False)
    question_order = db.Column(db.Integer, nullable=False)
    selected_option = db.Column(db.String(1), nullable=True)
    marked_for_review = db.Column(db.Boolean, nullable=False, default=False)
    is_correct = db.Column(db.Boolean, nullable=True)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    mcq = db.relationship("MCQ")
