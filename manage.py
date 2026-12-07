"""
Management CLI for Advanced ITT MCQ Practice Portal.
Usage:
  python manage.py init-db
  python manage.py create-admin --email admin@example.com --name "Vivek Panchal" --password "YourStrongPassword1"
  python manage.py import-mcqs
  python manage.py extract-pdfs --module1 path/to/m1.pdf --module2 path/to/m2.pdf
  python manage.py refresh-icai
"""

import argparse
import getpass
import json
import os
import sys
from pathlib import Path

from app import create_app, seed_mcqs_if_empty
from models import MCQ, User, db
from services.icai_scraper import fetch_icai_notifications
from services.mcq_extractor import extract_all_mcqs


def cmd_init_db(_args):
    app = create_app()
    with app.app_context():
        db.create_all()
        count = seed_mcqs_if_empty(app)
        print(f"Database initialized. Newly imported MCQs: {count} (Total in DB: {MCQ.query.count()})")


def cmd_create_admin(args):
    app = create_app()
    email = (args.email or os.environ.get("ADMIN_EMAIL") or "").strip().lower()
    name = (args.name or os.environ.get("ADMIN_NAME") or "Vivek Panchal").strip()
    password = args.password or os.environ.get("ADMIN_PASSWORD") or ""

    if not email:
        email = input("Admin Email: ").strip().lower()
    if not password:
        password = getpass.getpass("Admin Password (min 8 chars, letters + numbers): ")

    if len(password) < 8:
        print("Error: Password must be at least 8 characters.", file=sys.stderr)
        sys.exit(1)

    with app.app_context():
        db.create_all()
        user = User.query.filter_by(email=email).first()
        if user:
            user.role = "admin"
            user.full_name = name
            user.subscription_status = "APPROVED"
            user.is_active_account = True
            user.email_verified = True
            user.set_password(password)
            db.session.commit()
            print(f"Updated existing user '{email}' as administrator.")
        else:
            user = User(
                full_name=name,
                email=email,
                role="admin",
                subscription_status="APPROVED",
                is_active_account=True,
                email_verified=True,
            )
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            print(f"Created administrator account for '{email}'.")


def cmd_import_mcqs(_args):
    app = create_app()
    with app.app_context():
        db.create_all()
        if MCQ.query.count() > 0:
            print(f"MCQs already present ({MCQ.query.count()}). Skipping duplicate import.")
            return
        added = seed_mcqs_if_empty(app)
        print(f"Imported {added} MCQs from data/extracted_mcqs.json.")


def cmd_extract_pdfs(args):
    mcqs, report = extract_all_mcqs(args.module1, args.module2)
    data_dir = Path(__file__).resolve().parent / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "extracted_mcqs.json").write_text(json.dumps(mcqs, indent=2, ensure_ascii=False), encoding="utf-8")
    (data_dir / "mcq_import_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Extracted {report['total_mcqs_imported']} MCQs (Mod1={report['total_mcqs_module_1']}, Mod2={report['total_mcqs_module_2']}, Flagged={report['total_flagged_for_manual_review']}).")


def cmd_refresh_icai(_args):
    app = create_app()
    with app.app_context():
        res = fetch_icai_notifications(db)
        print(json.dumps(res, indent=2))


def main():
    parser = argparse.ArgumentParser(description="Advanced ITT MCQ Practice Portal CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init-db", help="Initialize database tables and seed MCQs")

    p_admin = sub.add_parser("create-admin", help="Create or update a secure administrator account")
    p_admin.add_argument("--email", help="Administrator email")
    p_admin.add_argument("--name", help="Administrator display name")
    p_admin.add_argument("--password", help="Administrator password (or set ADMIN_PASSWORD env var)")

    sub.add_parser("import-mcqs", help="Import extracted_mcqs.json into database")

    p_ext = sub.add_parser("extract-pdfs", help="Re-extract MCQs from ICAI Module 1 and Module 2 PDFs")
    p_ext.add_argument("--module1", required=True, help="Path to aicitss_module_1.pdf")
    p_ext.add_argument("--module2", required=True, help="Path to aicitss_module_2.pdf")

    sub.add_parser("refresh-icai", help="Fetch latest official ICAI notifications")

    args = parser.parse_args()
    handlers = {
        "init-db": cmd_init_db,
        "create-admin": cmd_create_admin,
        "import-mcqs": cmd_import_mcqs,
        "extract-pdfs": cmd_extract_pdfs,
        "refresh-icai": cmd_refresh_icai,
    }
    handlers[args.command](args)


if __name__ == "__main__":
    main()
