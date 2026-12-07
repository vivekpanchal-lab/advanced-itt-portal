"""
Comprehensive pytest integration suite for Advanced ITT MCQ Practice Portal.
Run locally after `pip install -r requirements.txt`:
    pytest -v
"""

import io
import json
import pytest
from PIL import Image

from app import create_app
from config import TestingConfig
from models import MCQ, PaymentOrder, User, db


@pytest.fixture
def app():
    app = create_app(TestingConfig)
    with app.app_context():
        db.create_all()
        # Seed 8 sample MCQs
        for i in range(1, 9):
            db.session.add(
                MCQ(
                    module="Module 1" if i <= 4 else "Module 2",
                    unit="Unit 1",
                    chapter=f"Chapter {1 if i <= 4 else 2}",
                    topic="Topic A",
                    question_text=f"Official ICAI Test Question {i}?",
                    option_a="Option A",
                    option_b="Option B",
                    option_c="Option C",
                    option_d="Option D",
                    correct_option="B",
                    needs_manual_review=False,
                )
            )
        admin = User(
            full_name="Admin User",
            email="admin@test.local",
            role="admin",
            subscription_status="APPROVED",
            email_verified=True,
        )
        admin.set_password("AdminPass123")
        db.session.add(admin)
        db.session.commit()
    yield app
    with app.app_context():
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


def _register_student(client, email="student@test.local"):
    return client.post(
        "/auth/register",
        data={
            "full_name": "Test Student",
            "email": email,
            "password": "Password123",
            "confirm_password": "Password123",
        },
        follow_redirects=True,
    )


def test_registration_login_and_5_question_trial_enforcement(client, app):
    res = _register_student(client)
    assert res.status_code == 200
    assert b"Test Student" in res.data

    # Attempt 5 MCQs -> all 5 succeed
    for mcq_id in range(1, 6):
        r = client.post(
            "/api/mcq/attempt",
            data=json.dumps({"mcq_id": mcq_id, "selected_option": "B"}),
            content_type="application/json",
        )
        assert r.status_code == 200
        payload = r.get_json()
        assert payload["ok"] is True
        assert payload["is_correct"] is True

    # 6th attempt MUST be blocked server-side with HTTP 402
    r6 = client.post(
        "/api/mcq/attempt",
        data=json.dumps({"mcq_id": 6, "selected_option": "B"}),
        content_type="application/json",
    )
    assert r6.status_code == 402
    assert r6.get_json()["trial_exhausted"] is True


def test_price_tampering_rejected_and_manual_approval_unlocks_access(client, app):
    _register_student(client, "payer@test.local")

    # Attempt to tamper with price via query string -> rejected
    r_tamper = client.get("/subscription/pay?amount=1", follow_redirects=True)
    assert b"Tampered amount rejected" in r_tamper.data

    # Legitimate payment page creates ₹11 order
    r_pay = client.get("/subscription/pay")
    assert r_pay.status_code == 200
    assert b"panchalvivek1005-1@okaxis" in r_pay.data
    assert b"Confirm Payment on WhatsApp" in r_pay.data

    # Upload valid PNG screenshot -> status becomes PAYMENT_PENDING (NOT auto-approved)
    buf = io.BytesIO()
    Image.new("RGB", (50, 50), color="blue").save(buf, format="PNG")
    buf.seek(0)
    r_up = client.post(
        "/subscription/pay",
        data={"utr_reference": "UTR99887766", "screenshot": (buf, "proof.png")},
        content_type="multipart/form-data",
        follow_redirects=True,
    )
    assert r_up.status_code == 200
    with app.app_context():
        user = User.query.filter_by(email="payer@test.local").first()
        order = PaymentOrder.query.filter_by(user_id=user.id).first()
        assert user.subscription_status == "PAYMENT_PENDING"
        assert order.status == "PAYMENT_PENDING"
        assert order.amount_inr == 11
        order_pk = order.id

    # Student cannot access admin routes
    assert client.get("/admin/dashboard").status_code == 403

    # Log out student and log in admin
    client.post("/auth/logout")
    r_adm = client.post("/admin/login", data={"email": "admin@test.local", "password": "AdminPass123"}, follow_redirects=True)
    assert r_adm.status_code == 200

    # Approve order -> unlocks student
    r_ok = client.post(f"/admin/payments/{order_pk}/approve", data={"admin_note": "UTR verified"}, follow_redirects=True)
    assert r_ok.status_code == 200
    with app.app_context():
        user = User.query.filter_by(email="payer@test.local").first()
        assert user.subscription_status == "APPROVED"

    # Duplicate approval prevented
    r_dup = client.post(f"/admin/payments/{order_pk}/approve", data={"admin_note": "Second try"}, follow_redirects=True)
    assert b"Duplicate approval prevented" in r_dup.data


def test_mock_test_blocked_for_trial_and_allowed_for_approved(client, app):
    _register_student(client, "mockuser@test.local")
    r_block = client.post("/mock-test/start", data={"test_type": "custom", "count": 5, "duration": 10}, follow_redirects=False)
    assert r_block.status_code == 302
    assert "/subscription/" in r_block.headers["Location"]

    with app.app_context():
        u = User.query.filter_by(email="mockuser@test.local").first()
        u.subscription_status = "APPROVED"
        db.session.commit()

    r_start = client.post("/mock-test/start", data={"test_type": "custom", "count": 5, "duration": 10}, follow_redirects=True)
    assert r_start.status_code == 200
    assert b"Question Palette" in r_start.data
