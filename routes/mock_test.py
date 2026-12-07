"""Mock Test engine: hub, instructions, timed exam interface, answer persistence, auto-submit, and scorecard."""

import random
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from flask import Blueprint, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func

from models import MCQ, MockTest, MockTestQuestion, db
from services.auth_service import log_user_activity

mock_test_bp = Blueprint("mock_test", __name__, url_prefix="/mock-test")


def _require_paid_access():
    """Enforce paid subscription on backend for Mock Examinations."""
    if not current_user.has_full_access:
        flash(
            "Mock Examinations require an approved ₹29 lifetime subscription (Limited-Time Offer — originally ₹49). Unlock full access below!",
            "warning",
        )
        return redirect(url_for("payment.subscription"))
    return None


def _finalize_mock_test(mock_test: MockTest, timed_out: bool = False):
    if mock_test.status != "IN_PROGRESS":
        return mock_test

    now = datetime.now(timezone.utc)
    correct = 0
    wrong = 0
    attempted = 0
    unanswered = 0

    for mtq in mock_test.questions.all():
        if not mtq.selected_option:
            unanswered += 1
            mtq.is_correct = None
        else:
            attempted += 1
            if mtq.mcq.correct_option is None:
                mtq.is_correct = None
            elif mtq.selected_option == mtq.mcq.correct_option:
                mtq.is_correct = True
                correct += 1
            else:
                mtq.is_correct = False
                wrong += 1

    graded = correct + wrong
    mock_test.attempted_count = attempted
    mock_test.correct_count = correct
    mock_test.wrong_count = wrong
    mock_test.unanswered_count = unanswered
    mock_test.score = correct
    mock_test.accuracy_pct = round((correct / graded) * 100, 1) if graded else 0.0
    mock_test.status = "TIMED_OUT" if timed_out else "COMPLETED"
    mock_test.completed_at = now
    db.session.commit()
    return mock_test


@mock_test_bp.route("/")
@login_required
def hub():
    chapters = (
        db.session.query(MCQ.module, MCQ.chapter, func.count(MCQ.id).label("total"))
        .filter(MCQ.correct_option.isnot(None))
        .group_by(MCQ.module, MCQ.chapter)
        .order_by(MCQ.module, MCQ.chapter)
        .all()
    )
    past_tests = (
        MockTest.query.filter_by(user_id=current_user.id)
        .order_by(MockTest.started_at.desc())
        .limit(15)
        .all()
    )
    total_verified = MCQ.query.filter(MCQ.correct_option.isnot(None)).count()
    return render_template(
        "mock_test/hub.html",
        chapters=chapters,
        past_tests=past_tests,
        total_verified=total_verified,
    )


@mock_test_bp.route("/instructions")
@login_required
def instructions():
    test_type = (request.args.get("type") or "full").strip().lower()
    chapter = (request.args.get("chapter") or "").strip()
    count = int(request.args.get("count") or (50 if test_type == "full" else 20))
    duration = int(request.args.get("duration") or (60 if test_type == "full" else 25))
    return render_template(
        "mock_test/instructions.html",
        test_type=test_type,
        chapter=chapter,
        count=max(5, min(count, 200)),
        duration=max(5, min(duration, 180)),
    )


@mock_test_bp.route("/start", methods=["POST"])
@login_required
def start():
    gate = _require_paid_access()
    if gate:
        return gate

    test_type = (request.form.get("test_type") or "full").strip().lower()
    chapter = (request.form.get("chapter") or "").strip()
    requested_count = max(5, min(int(request.form.get("count") or 50), 200))
    duration_minutes = max(5, min(int(request.form.get("duration") or 60), 180))

    # Select only questions with verified official ICAI answer keys for graded mock tests
    query = MCQ.query.filter(MCQ.correct_option.isnot(None), MCQ.is_duplicate.is_(False))
    if test_type == "chapter" and chapter:
        query = query.filter(MCQ.chapter == chapter)

    pool = query.all()
    if not pool:
        flash("No verified questions available for the selected mock test configuration.", "danger")
        return redirect(url_for("mock_test.hub"))

    selected = random.sample(pool, min(requested_count, len(pool)))
    now = datetime.now(timezone.utc)
    title = (
        f"Chapter Mock: {chapter[:80]}"
        if test_type == "chapter" and chapter
        else ("Full-Length ICAI Advanced ITT Mock Test" if test_type == "full" else "Custom Advanced ITT Mock Test")
    )

    mt = MockTest(
        user_id=current_user.id,
        title=title,
        test_type=test_type,
        chapter_filter=chapter or None,
        total_questions=len(selected),
        duration_minutes=duration_minutes,
        status="IN_PROGRESS",
        started_at=now,
        expires_at=now + timedelta(minutes=duration_minutes),
    )
    db.session.add(mt)
    db.session.flush()

    for idx, q in enumerate(selected, 1):
        db.session.add(
            MockTestQuestion(
                mock_test_id=mt.id,
                mcq_id=q.id,
                question_order=idx,
            )
        )
    db.session.commit()
    log_user_activity(db, current_user.id, "MOCK_TEST_START", f"Started mock test #{mt.id} ({mt.total_questions} Qs).")
    return redirect(url_for("mock_test.exam", test_id=mt.id))


@mock_test_bp.route("/exam/<int:test_id>")
@login_required
def exam(test_id):
    gate = _require_paid_access()
    if gate:
        return gate

    mt = MockTest.query.filter_by(id=test_id, user_id=current_user.id).first_or_404()
    now = datetime.now(timezone.utc)
    exp = mt.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)

    if mt.status != "IN_PROGRESS":
        return redirect(url_for("mock_test.result", test_id=mt.id))
    if now >= exp:
        _finalize_mock_test(mt, timed_out=True)
        return redirect(url_for("mock_test.result", test_id=mt.id))

    remaining_seconds = max(0, int((exp - now).total_seconds()))
    items = []
    for mtq in mt.questions.all():
        d = mtq.mcq.to_dict(include_answer=False)
        d["order"] = mtq.question_order
        d["selected_option"] = mtq.selected_option
        d["marked_for_review"] = mtq.marked_for_review
        items.append(d)

    return render_template(
        "mock_test/exam.html",
        mock_test=mt,
        questions_payload=items,
        remaining_seconds=remaining_seconds,
    )


@mock_test_bp.route("/api/<int:test_id>/save", methods=["POST"])
@login_required
def api_save_answer(test_id):
    if not current_user.has_full_access:
        return jsonify({"ok": False, "message": "Subscription required."}), 403

    mt = MockTest.query.filter_by(id=test_id, user_id=current_user.id).first_or_404()
    if mt.status != "IN_PROGRESS":
        return jsonify({"ok": False, "completed": True, "message": "Test is already completed."}), 400

    data = request.get_json(silent=True) or {}
    order = int(data.get("order") or 0)
    selected = data.get("selected_option")
    marked = data.get("marked_for_review")

    mtq = MockTestQuestion.query.filter_by(mock_test_id=mt.id, question_order=order).first()
    if not mtq:
        return jsonify({"ok": False, "message": "Question not found in test."}), 404

    if selected is not None:
        selected = str(selected).strip().upper()
        mtq.selected_option = selected if selected in ("A", "B", "C", "D") else None
    if marked is not None:
        mtq.marked_for_review = bool(marked)

    db.session.commit()
    return jsonify(
        {
            "ok": True,
            "order": mtq.question_order,
            "selected_option": mtq.selected_option,
            "marked_for_review": mtq.marked_for_review,
        }
    )


@mock_test_bp.route("/submit/<int:test_id>", methods=["POST"])
@login_required
def submit(test_id):
    mt = MockTest.query.filter_by(id=test_id, user_id=current_user.id).first_or_404()
    timed_out = request.form.get("timed_out") == "1"
    _finalize_mock_test(mt, timed_out=timed_out)
    log_user_activity(db, current_user.id, "MOCK_TEST_SUBMIT", f"Completed mock test #{mt.id}: {mt.score}/{mt.total_questions}.")
    return redirect(url_for("mock_test.result", test_id=mt.id))


@mock_test_bp.route("/result/<int:test_id>")
@login_required
def result(test_id):
    mt = MockTest.query.filter_by(id=test_id, user_id=current_user.id).first_or_404()
    if mt.status == "IN_PROGRESS":
        _finalize_mock_test(mt, timed_out=False)

    mtqs = mt.questions.all()
    chapter_stats = defaultdict(lambda: {"total": 0, "correct": 0, "wrong": 0, "unanswered": 0})
    for mtq in mtqs:
        ch = mtq.mcq.chapter
        chapter_stats[ch]["total"] += 1
        if not mtq.selected_option:
            chapter_stats[ch]["unanswered"] += 1
        elif mtq.is_correct:
            chapter_stats[ch]["correct"] += 1
        else:
            chapter_stats[ch]["wrong"] += 1

    return render_template(
        "mock_test/result.html",
        mock_test=mt,
        mtqs=mtqs,
        chapter_stats=dict(chapter_stats),
    )
