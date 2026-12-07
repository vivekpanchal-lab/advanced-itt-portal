# Advanced ITT MCQ Practice Portal

A complete, responsive, production-ready educational web application built with **Python (Flask + SQLAlchemy)**, **HTML5**, **CSS3**, **JavaScript**, and **Bootstrap 5** for students preparing for the **ICAI Advanced Information Technology Training (AICITSS Part-A: Advanced IT)** examination.

**Developed & Managed by Vivek Panchal**  
&copy; 2026 Vivek Panchal. All Rights Reserved.

---

## Key Features

- **100% Authentic ICAI Question Bank (592 MCQs):** Extracted verbatim from ICAI AICITSS Part-A Module 1 (228 MCQs) and Module 2 (364 MCQs), January 2025 Updated Edition, with exact module, unit, chapter, topic, PDF page, and book page references.
  - **574 MCQs** have verified official printed ICAI answer keys.
  - **18 MCQs** (Module 1, Unit 1 — FAFD) have no printed answer key in the official PDF and are transparently flagged (`needs_manual_review = True`, `correct_option = NULL`) for administrator verification rather than guessed.
  - **2 Duplicate Questions** identified and logged in `data/mcq_import_report.json`.
- **Free Registration & Server-Enforced 5-Question Free Trial:** Registration and login (email/password + optional Google OAuth 2.0) are always free. Every new student receives exactly 5 free trial MCQ attempts enforced on the backend (`/api/mcq/attempt`).
- **One-Time ₹29 Lifetime Subscription (Offer — Originally ₹49) with UPI QR & WhatsApp Verification:**
  - Price locked server-side at **₹29 INR** (`panchalvivek1005-1@okaxis`). Tampered client amounts are rejected.
  - Dynamic UPI QR code (`upi://pay?...`) with unique Order ID.
  - Prepopulated **Confirm Payment on WhatsApp** button (`https://wa.me/918830049935`) with dynamic Order ID, registered name, and registered email.
  - Private screenshot upload stored outside `static/` (`uploads/payment_screenshots/`), accessible only to authenticated administrators. Payments are never auto-approved.
- **8 MCQ Practice Modes & Timed Mock Examinations:** Full bank, Chapter-wise, Topic-wise, Random, Unattempted, Attempted, Incorrect, and Bookmarked modes; plus Full-length, Custom, and Chapter-specific Mock Tests with countdown timer, question palette, mark-for-review, clear response, live server-side answer persistence, and chapter-wise scorecard.
- **Dedicated Administrator Dashboard:** Overview metrics (users, trial, pending/approved/rejected payments, revenue, MCQs), Payment Approval Management with audit trail & duplicate-approval prevention, User Management (search, suspend/reactivate), MCQ CRUD/Manual-Review/Duplicates management, and Live ICAI Notification & Important Dates management.
- **Live ICAI Notifications & Important Dates:** Respectful official ICAI webpage scraper (`requests` + `BeautifulSoup`) with zero fabricated announcements or exam dates.
- **Light & Dark Mode + Mobile-First Responsive UI.**

---

## Project Structure

```text
advanced_itt_portal/
├── app.py                     # Flask application factory, CSRF, Login, Limiter, OAuth, Security Headers
├── config.py                  # Server-locked pricing, SQLite/PostgreSQL config, session security
├── manage.py                  # CLI: init-db, create-admin, import-mcqs, extract-pdfs, refresh-icai
├── requirements.txt           # Python dependencies
├── .env.example               # Environment variables template (no hardcoded secrets)
├── models/                    # SQLAlchemy ORM models (User, MCQ, PaymentOrder, ICAINotification, etc.)
├── routes/                    # Flask blueprints (main, auth, student, mcq, mock_test, payment, notifications, admin)
├── services/                  # Business logic (mcq_extractor, payment_service, auth_service, icai_scraper)
├── templates/                 # Responsive Jinja2 HTML5 templates (all 26 pages + error views)
├── static/                    # Custom CSS (light/dark tokens) & JS (app, practice, mock_test)
├── data/
│   ├── extracted_mcqs.json    # All 592 extracted ICAI MCQs
│   ├── mcq_import_report.json # Extraction & verification audit report
│   └── advanced_itt.db        # Pre-seeded SQLite database (ready to run)
├── uploads/payment_screenshots/ # Private payment proof storage (served only via @admin_required)
└── tests/                     # Pytest integration tests + stdlib verification suite
```

---

## Local Setup & Run Instructions

### 1. Create Virtual Environment & Install Dependencies
```bash
cd advanced_itt_portal
python3 -m venv .venv
source .venv/bin/activate      # On Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Configure Environment Variables
```bash
cp .env.example .env
```
Edit `.env` and set a strong `SECRET_KEY`. Optionally configure `GOOGLE_CLIENT_ID` & `GOOGLE_CLIENT_SECRET` for Google OAuth 2.0 and SMTP settings for email verification/password reset.

### 3. Initialize Database & Create Administrator Account
The repository includes a pre-seeded `data/advanced_itt.db` containing all 592 extracted MCQs. To initialize a fresh DB or create your administrator account (no hardcoded admin credentials exist in the codebase):
```bash
python manage.py init-db
python manage.py create-admin --email admin@yourdomain.com --name "Vivek Panchal"
```
(You will be securely prompted for the admin password.)

### 4. Run the Development Server
```bash
flask --app app run --debug
# or:
python app.py
```
Visit `http://127.0.0.1:5000` in your browser. Admin login is at `http://127.0.0.1:5000/admin/login`.

### 5. Run Automated Tests
```bash
pytest -v
python tests/test_core_stdlib.py
```

---

## Re-Extracting MCQs from ICAI PDFs (Optional)
If ICAI releases updated study modules:
```bash
python manage.py extract-pdfs --module1 /path/to/aicitss_module_1.pdf --module2 /path/to/aicitss_module_2.pdf
```

---

## Production Deployment Guide (PostgreSQL + Gunicorn + Nginx + HTTPS)

1. **PostgreSQL Database:** Create a PostgreSQL database and set `DATABASE_URL=postgresql+psycopg2://user:password@host:5432/advanced_itt_portal` in `.env`.
2. **Environment Hardening:** Set `FLASK_ENV=production`, `SESSION_COOKIE_SECURE=true`, and a 64-character random `SECRET_KEY`.
3. **Google OAuth 2.0:** Register `https://yourdomain.com/auth/google/callback` in Google Cloud Console and add `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` to `.env`.
4. **Gunicorn WSGI Server:**
   ```bash
   gunicorn -w 4 -b 127.0.0.1:8000 "app:create_app()"
   ```
5. **Nginx Reverse Proxy & TLS:** Proxy port 443 (Let's Encrypt Certbot SSL) to `127.0.0.1:8000`, enforce `client_max_body_size 6M;`, and never expose `uploads/` directly via Nginx static rules.
6. **Scheduled ICAI Refresh & Backups:** Add a daily cron job for `python manage.py refresh-icai` and `pg_dump` database backups.
