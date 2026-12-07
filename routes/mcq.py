"""MCQ Question Bank, Chapter-wise Practice, 8 Practice Modes, and Backend-Enforced Free Trial API."""

import random
from flask import Blueprint, jsonify, render_template, request
from flask_login import current_user, login_required
from sqlalchemy import func

from models import MCQ, Bookmark, UserAttempt, db
from services.auth_service import log_user_activity

mcq_bp = Blueprint("mcq", __name__)

TRIAL_EXHAUSTED_MESSAGE = (
    "Your free trial has been completed! "
    "Unlock the complete ICAI Advanced ITT MCQ question bank and practise without limitations. "
    "Get lifetime access for just ₹29 (Limited-Time Offer — originally ₹49)."
)


@mcq_bp.route("/question-bank")
@login_required
def question_bank():
    rows = (
        db.session.query(
            MCQ.module,
            MCQ.unit,
            MCQ.chapter,
            func.count(MCQ.id).label("total"),
            func.sum(db.case((MCQ.needs_manual_review.is_(True), 1), else_=0)).label("flagged"),
        )
        .group_by(MCQ.module, MCQ.unit, MCQ.chapter)
        .order_by(MCQ.module, MCQ.unit, MCQ.chapter)
        .all()
    )
    topics = (
        db.session.query(MCQ.module, MCQ.chapter, MCQ.topic, func.count(MCQ.id).label("total"))
        .group_by(MCQ.module, MCQ.chapter, MCQ.topic)
        .order_by(MCQ.module, MCQ.chapter, MCQ.topic)
        .all()
    )
    total_mcqs = MCQ.query.count()
    bookmarked_count = Bookmark.query.filter_by(user_id=current_user.id).count()
    incorrect_count = (
        db.session.query(func.count(func.distinct(UserAttempt.mcq_id)))
        .filter(UserAttempt.user_id == current_user.id, UserAttempt.is_correct.is_(False))
        .scalar()
        or 0
    )
    return render_template(
        "mcq/question_bank.html",
        chapters=rows,
        topics=topics,
        total_mcqs=total_mcqs,
        bookmarked_count=bookmarked_count,
        incorrect_count=incorrect_count,
    )


@mcq_bp.route("/practice")
@login_required
def practice():
    mode = (request.args.get("mode") or "full").strip().lower()
    module_filter = (request.args.get("module") or "").strip()
    chapter_filter = (request.args.get("chapter") or "").strip()
    topic_filter = (request.args.get("topic") or "").strip()

    query = MCQ.query
    if module_filter:
        query = query.filter(MCQ.module == module_filter)
    if chapter_filter:
        query = query.filter(MCQ.chapter == chapter_filter)
    if topic_filter:
        query = query.filter(MCQ.topic == topic_filter)

    attempted_ids = {
        r[0]
        for r in db.session.query(func.distinct(UserAttempt.mcq_id))
        .filter(UserAttempt.user_id == current_user.id)
        .all()
    }
    bookmarked_ids = {
        r[0]
        for r in db.session.query(Bookmark.mcq_id).filter(Bookmark.user_id == current_user.id).all()
    }
    incorrect_ids = {
        r[0]
        for r in db.session.query(func.distinct(UserAttempt.mcq_id))
        .filter(UserAttempt.user_id == current_user.id, UserAttempt.is_correct.is_(False))
        .all()
    }

    if mode == "unattempted":
        if attempted_ids:
            query = query.filter(~MCQ.id.in_(attempted_ids))
    elif mode == "attempted":
        query = query.filter(MCQ.id.in_(attempted_ids)) if attempted_ids else query.filter(MCQ.id == -1)
    elif mode == "incorrect":
        query = query.filter(MCQ.id.in_(incorrect_ids)) if incorrect_ids else query.filter(MCQ.id == -1)
    elif mode == "bookmarked":
        query = query.filter(MCQ.id.in_(bookmarked_ids)) if bookmarked_ids else query.filter(MCQ.id == -1)

    mcqs = query.order_by(MCQ.id.asc()).all()
    if mode == "random":
        random.shuffle(mcqs)

    # Server-side trial enforcement: trial users only receive up to remaining trial questions
    trial_locked = not current_user.can_attempt_mcq()
    if not current_user.has_full_access:
        limit = max(0, current_user.trial_remaining)
        mcqs = mcqs[:limit]

    questions_payload = []
    for q in mcqs:
        d = q.to_dict(include_answer=False)
        d["is_bookmarked"] = q.id in bookmarked_ids
        questions_payload.append(d)

    return render_template(
        "mcq/practice.html",
        mode=mode,
        module_filter=module_filter,
        chapter_filter=chapter_filter,
        topic_filter=topic_filter,
        questions_payload=questions_payload,
        trial_locked=trial_locked,
        trial_exhausted_message=TRIAL_EXHAUSTED_MESSAGE,
    )


@mcq_bp.route("/api/mcq/attempt", methods=["POST"])
@login_required
def api_submit_attempt():
    """Submit an MCQ answer with strict server-side 5-question free trial enforcement."""
    if not current_user.can_attempt_mcq():
        return (
            jsonify(
                {
                    "ok": False,
                    "trial_exhausted": True,
                    "message": TRIAL_EXHAUSTED_MESSAGE,
                    "trial_attempts_used": current_user.trial_attempts_used,
                    "trial_remaining": 0,
                }
            ),
            402,
        )

    data = request.get_json(silent=True) or {}
    mcq_id = data.get("mcq_id")
    selected = (data.get("selected_option") or "").strip().upper()
    time_spent = max(0, int(data.get("time_spent_seconds") or 0))
    mode = (data.get("mode") or "practice")[:40]

    if selected not in ("A", "B", "C", "D"):
        return jsonify({"ok": False, "message": "Please select a valid option (A, B, C, or D)."}), 400

    mcq = MCQ.query.get(mcq_id)
    if not mcq:
        return jsonify({"ok": False, "message": "Question not found."}), 404

    is_correct = None if mcq.correct_option is None else (selected == mcq.correct_option)
    is_trial = not current_user.has_full_access

    attempt = UserAttempt(
        user_id=current_user.id,
        mcq_id=mcq.id,
        selected_option=selected,
        is_correct=is_correct,
        is_trial_attempt=is_trial,
        time_spent_seconds=time_spent,
        mode=mode,
    )
    db.session.add(attempt)

    if is_trial:
        current_user.trial_attempts_used = (current_user.trial_attempts_used or 0) + 1

    db.session.commit()

    trial_now_exhausted = is_trial and (current_user.trial_attempts_used >= 5)
    return jsonify(
        {
            "ok": True,
            "mcq_id": mcq.id,
            "selected_option": selected,
            "correct_option": mcq.correct_option,
            "is_correct": is_correct,
            "needs_manual_review": mcq.needs_manual_review,
            "review_note": mcq.review_note or "",
            "explanation": mcq.explanation or "",
            "trial_attempts_used": current_user.trial_attempts_used,
            "trial_remaining": current_user.trial_remaining,
            "trial_exhausted": trial_now_exhausted,
            "upgrade_message": TRIAL_EXHAUSTED_MESSAGE if trial_now_exhausted else "",
        }
    )


@mcq_bp.route("/api/mcq/bookmark", methods=["POST"])
@login_required
def api_toggle_bookmark():
    data = request.get_json(silent=True) or {}
    mcq_id = data.get("mcq_id")
    mcq = MCQ.query.get(mcq_id)
    if not mcq:
        return jsonify({"ok": False, "message": "Question not found."}), 404

    existing = Bookmark.query.filter_by(user_id=current_user.id, mcq_id=mcq.id).first()
    if existing:
        db.session.delete(existing)
        db.session.commit()
        return jsonify({"ok": True, "bookmarked": False})
    db.session.add(Bookmark(user_id=current_user.id, mcq_id=mcq.id))
    db.session.commit()
    return jsonify({"ok": True, "bookmarked": True})
