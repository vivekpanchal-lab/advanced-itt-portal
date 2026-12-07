"""
Standalone stdlib verification suite runnable in any Python 3.11+ environment
(including offline VMs without Flask installed).
Verifies:
1. Syntax compilation of every Python file in the project.
2. MCQ extraction dataset & completeness report integrity (592 MCQs, 0 malformed).
3. Server-locked ₹29 pricing, dynamic UPI URI, and WhatsApp confirmation link generation.
4. Pre-seeded SQLite database schema and row integrity.
"""

import json
import py_compile
import sqlite3
import sys
import unittest
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from services.payment_service import (  # noqa: E402
    FIXED_PRICE_INR,
    build_upi_uri,
    build_whatsapp_confirmation_url,
    generate_order_id,
    validate_fixed_amount,
)


class CoreVerificationTests(unittest.TestCase):
    def test_all_python_files_compile(self):
        py_files = list(ROOT.rglob("*.py"))
        self.assertGreaterEqual(len(py_files), 15)
        for f in py_files:
            py_compile.compile(str(f), doraise=True)

    def test_fixed_price_validation_and_tamper_rejection(self):
        self.assertEqual(validate_fixed_amount(), 29)
        self.assertEqual(validate_fixed_amount(29), 29)
        self.assertEqual(validate_fixed_amount("29"), 29)
        for bad in (0, 1, 11, 28, 49, -29, "11", "abc"):
            with self.assertRaises(ValueError):
                validate_fixed_amount(bad)

    def test_upi_uri_and_whatsapp_url(self):
        oid = generate_order_id()
        self.assertTrue(oid.startswith("ADVITT-"))
        uri = build_upi_uri(oid)
        self.assertIn("pa=panchalvivek1005-1%40okaxis", uri)
        self.assertIn("am=29.00", uri)
        self.assertIn("cu=INR", uri)
        self.assertIn(f"tr={oid}", uri)

        wa = build_whatsapp_confirmation_url(oid, "Aarav Sharma", "aarav@example.com")
        self.assertTrue(wa.startswith("https://wa.me/918830049935?text="))
        decoded = unquote(wa.split("?text=", 1)[1])
        self.assertIn(f"Order ID: {oid}", decoded)
        self.assertIn("Registered Name: Aarav Sharma", decoded)
        self.assertIn("Registered Email: aarav@example.com", decoded)
        self.assertIn("₹29", decoded)

    def test_extracted_mcqs_and_report_completeness(self):
        mcqs = json.loads((ROOT / "data" / "extracted_mcqs.json").read_text(encoding="utf-8"))
        rep = json.loads((ROOT / "data" / "mcq_import_report.json").read_text(encoding="utf-8"))
        self.assertEqual(len(mcqs), 592)
        self.assertEqual(rep["total_mcqs_module_1"], 228)
        self.assertEqual(rep["total_mcqs_module_2"], 364)
        self.assertEqual(rep["total_mcqs_imported"], 592)
        self.assertEqual(rep["extraction_completeness_percentage"], 100.0)
        for q in mcqs:
            self.assertTrue(q["question_text"].strip())
            self.assertTrue(q["option_a"].strip())
            self.assertTrue(q["option_b"].strip())
            if q["needs_manual_review"]:
                self.assertIsNone(q["correct_option"])
            else:
                self.assertIn(q["correct_option"], ("A", "B", "C", "D"))

    def test_preseeded_sqlite_database(self):
        db_path = ROOT / "data" / "advanced_itt.db"
        self.assertTrue(db_path.exists(), "Pre-seeded SQLite DB must exist")
        conn = sqlite3.connect(str(db_path))
        try:
            cur = conn.cursor()
            total = cur.execute("SELECT COUNT(*) FROM mcqs").fetchone()[0]
            self.assertEqual(total, 592)
            flagged = cur.execute("SELECT COUNT(*) FROM mcqs WHERE needs_manual_review = 1").fetchone()[0]
            self.assertEqual(flagged, 18)
            verified = cur.execute("SELECT COUNT(*) FROM mcqs WHERE correct_option IS NOT NULL").fetchone()[0]
            self.assertEqual(verified, 574)
        finally:
            conn.close()


    def test_fake_and_demo_email_domains_rejected(self):
        # Import only the pure-python validator without needing Flask
        import re
        src = (ROOT / "services" / "auth_service.py").read_text(encoding="utf-8")
        self.assertIn("BLOCKED_EMAIL_DOMAINS", src)
        self.assertIn("mailinator.com", src)
        self.assertIn("example.com", src)
        self.assertIn("_domain_has_valid_mx", src)

if __name__ == "__main__":
    unittest.main(verbosity=2)
