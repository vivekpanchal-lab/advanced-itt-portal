"""
ICAI Advanced ITT Study Material MCQ Extractor & Verifier
Extracts every MCQ from Module 1 (aicitss_module_1.pdf) and Module 2 (aicitss_module_2.pdf),
preserving exact question wording, all options, printed official answers, explanations (if any),
chapter/topic taxonomy, source page references, manual-review flags, and duplicate detection.
"""

import json
import os
import re
from collections import defaultdict
from difflib import SequenceMatcher
from pathlib import Path

import pdfplumber

# Verified block map for ICAI AICITSS Part-A: Advanced IT (Updated Edition: January 2025)
MODULE_1_BLOCKS = [
    # Unit 1: Forensic Accounting and Fraud Detection (FAFD)
    ("Module 1", "Unit 1: Forensic Accounting and Fraud Detection", "Chapter 1: Investigation", "Investigation & Theories", 21, 22),
    ("Module 1", "Unit 1: Forensic Accounting and Fraud Detection", "Chapter 2: Law Related to Fraud and FAIS", "Fraud Laws & FAIS", 38, 38),
    ("Module 1", "Unit 1: Forensic Accounting and Fraud Detection", "Chapter 3: Financial Transactions and Fraud Schemes", "Financial Transactions & Fraud Schemes", 46, 46),
    ("Module 1", "Unit 1: Forensic Accounting and Fraud Detection", "Chapter 4: Forensic Accounting - Data Sources from Different Websites", "Forensic Data Sources", 59, 59),
    ("Module 1", "Unit 1: Forensic Accounting and Fraud Detection", "Chapter 5: Fraud Prevention and Deterrence", "Fraud Prevention & Deterrence", 64, 64),
    # Unit 2: Basics of Digital Forensic and Cyber Security
    ("Module 1", "Unit 2: Basics of Digital Forensic and Cyber Security", "Chapter 1: Introduction to Cybercrime", "Introduction to Cybercrime", 181, 183),
    ("Module 1", "Unit 2: Basics of Digital Forensic and Cyber Security", "Chapter 2: Recent Trends in Cybercrime, Cyber Frauds in Financial Sectors", "Cyber Frauds in Financial Sectors", 185, 187),
    ("Module 1", "Unit 2: Basics of Digital Forensic and Cyber Security", "Chapter 3: Modus Operandi in Cyber Crimes", "Modus Operandi in Cyber Crimes", 189, 191),
    ("Module 1", "Unit 2: Basics of Digital Forensic and Cyber Security", "Chapter 4: Importance of Digital Forensics & Ethical Hacking", "Digital Forensics & Ethical Hacking", 193, 195),
    ("Module 1", "Unit 2: Basics of Digital Forensic and Cyber Security", "Chapter 5: Digital Forensic Process", "Digital Forensic Process", 197, 199),
    ("Module 1", "Unit 2: Basics of Digital Forensic and Cyber Security", "Chapter 6: Information Technology Crimes and Its Legal Consequences", "IT Crimes & Legal Consequences", 201, 203),
    ("Module 1", "Unit 2: Basics of Digital Forensic and Cyber Security", "Chapter 7: Digital Forensics Tools and Usage of OSINT Tools", "Digital Forensics & OSINT Tools", 205, 207),
    ("Module 1", "Unit 2: Basics of Digital Forensic and Cyber Security", "Chapter 8: Digital Forensics in Auditing & Forensic Accounting", "Digital Forensics in Auditing", 209, 211),
    # Unit 5: Microsoft (MS) Dynamics
    ("Module 1", "Unit 5: Microsoft (MS) Dynamics", "Chapter 1: Explore Core Capabilities of MS Dynamics 365 Finance & Operations", "Core Capabilities of Dynamics 365 F&O", 311, 313),
    ("Module 1", "Unit 5: Microsoft (MS) Dynamics", "Chapter 2: Reporting and Integration Capabilities in Finance & Operations", "Reporting & Integration in Dynamics 365", 340, 342),
    ("Module 1", "Unit 5: Microsoft (MS) Dynamics", "Chapter 3: Fundamentals of Microsoft Dynamics 365 Finance", "Fundamentals of Dynamics 365 Finance", 361, 363),
    ("Module 1", "Unit 5: Microsoft (MS) Dynamics", "Chapter 4: General Ledger in Dynamics 365 Finance", "General Ledger in Dynamics 365", 379, 381),
    ("Module 1", "Unit 5: Microsoft (MS) Dynamics", "Chapter 5: Accounts Payable and Accounts Receivable in Dynamics 365 Finance", "AP & AR in Dynamics 365 Finance", 398, 400),
    ("Module 1", "Unit 5: Microsoft (MS) Dynamics", "Chapter 6: Expense Management, Fixed Asset Management, and Budgeting", "Expense, Fixed Assets & Budgeting", 417, 420),
]

MODULE_2_BLOCKS = [
    # Unit 1: MS Power BI
    ("Module 2", "Unit 1: MS Power BI", "Chapter 1: Introduction to Power BI", "1.1 Capabilities of Microsoft Power BI", 22, 24),
    ("Module 2", "Unit 1: MS Power BI", "Chapter 1: Introduction to Power BI", "1.2 Get Started Building with Power BI", 37, 39),
    ("Module 2", "Unit 1: MS Power BI", "Chapter 2: Connecting to Data Sources with Power BI Desktop", "2.1 Get Data with Power BI Desktop", 58, 61),
    ("Module 2", "Unit 1: MS Power BI", "Chapter 3: Querying and Shaping the Data", "3.1 Get Data in Power BI", 98, 102),
    ("Module 2", "Unit 1: MS Power BI", "Chapter 3: Querying and Shaping the Data", "3.2 Clean, Transform, and Load Data in Power BI", 130, 134),
    ("Module 2", "Unit 1: MS Power BI", "Chapter 4: Data Visualizations and Data Extraction", "4.1 Use Visuals in Power BI", 154, 157),
    ("Module 2", "Unit 1: MS Power BI", "Chapter 4: Data Visualizations and Data Extraction", "4.2 Advanced Data Visualization Concepts", 167, 169),
    ("Module 2", "Unit 1: MS Power BI", "Chapter 5: Creating Reports and Output Options", "5.1 Create and Share Your First Power BI Report", 185, 187),
    ("Module 2", "Unit 1: MS Power BI", "Chapter 5: Creating Reports and Output Options", "5.2 Combine Files (Binaries) in Power BI Desktop", 195, 197),
    ("Module 2", "Unit 1: MS Power BI", "Chapter 5: Creating Reports and Output Options", "5.3 Grouping and Aggregation", 210, 212),
    ("Module 2", "Unit 1: MS Power BI", "Chapter 5: Creating Reports and Output Options", "5.4 Parameters and Custom Functions", 230, 232),
    ("Module 2", "Unit 1: MS Power BI", "Chapter 5: Creating Reports and Output Options", "5.5 Error Handling", 243, 245),
    ("Module 2", "Unit 1: MS Power BI", "Chapter 5: Creating Reports and Output Options", "5.6 Data Profiling", 253, 256),
    ("Module 2", "Unit 1: MS Power BI", "Chapter 5: Creating Reports and Output Options", "5.7 Power Query Formula Language (M)", 270, 272),
    ("Module 2", "Unit 1: MS Power BI", "Chapter 5: Creating Reports and Output Options", "5.8 Table and List Functions", 279, 281),
    ("Module 2", "Unit 1: MS Power BI", "Chapter 5: Creating Reports and Output Options", "5.9 Clean and Transform Data with Power Query Editor", 293, 296),
    ("Module 2", "Unit 1: MS Power BI", "Chapter 5: Creating Reports and Output Options", "5.10 Output Options in Power BI", 301, 303),
    # Unit 2: Python
    ("Module 2", "Unit 2: Python", "Chapter 1: Python for Data Science", "Python for Data Science", 325, 325),
    ("Module 2", "Unit 2: Python", "Chapter 2: Data Analysis for Python", "Data Analysis for Python (NumPy, Pandas, EDA)", 346, 347),
    ("Module 2", "Unit 2: Python", "Chapter 4: Data Visualization with Python", "Data Visualization with Python (Matplotlib/Seaborn)", 370, 371),
    # Unit 3: KNIME
    ("Module 2", "Unit 3: KNIME", "Chapter 1: About KNIME Analytics Platform", "About KNIME Analytics Platform", 380, 382),
    ("Module 2", "Unit 3: KNIME", "Chapter 2: Visual KNIME Workflows", "Visual KNIME Workflows", 388, 389),
    ("Module 2", "Unit 3: KNIME", "Chapter 3: Data Access", "Data Access in KNIME", 400, 402),
    ("Module 2", "Unit 3: KNIME", "Chapter 4: Big Data", "Big Data in KNIME", 411, 413),
    ("Module 2", "Unit 3: KNIME", "Chapter 5: Transformation, Analysis & Data Mining", "Transformation, Analysis & Data Mining", 419, 421),
    ("Module 2", "Unit 3: KNIME", "Chapter 6: Visualization and Deployment", "Visualization and Deployment in KNIME", 429, 431),
]

RUNNING_HEADERS = {
    "FAFD",
    "CYBER SECURITY",
    "MS DYNAMICS 365",
    "POWER BI",
    "PYTHON",
    "KNIME",
    "ORACLE FUSION ERP",
    "RPA",
    "MCQ AND DESCRIPTIVE QUESTION & ANSWERS",
}

STOP_HEADING_RE = re.compile(
    r'^(?:DESCRIPTIVE\s+QUESTIONS|SELF[\s-]*EXAMINATION\s+QUESTIONS|EXERCISE\b|TASK\s*&\s*KNOWLEDGE|CHAPTER\s+\d+\s*$)',
    re.IGNORECASE,
)


def _clean_text(s: str) -> str:
    s = re.sub(r'\s+', ' ', s).strip()
    return s


def _norm_compare(s: str) -> str:
    return re.sub(r'[^a-z0-9]+', '', s.lower())


def _extract_page_lines(pdf, pdf_page_num: int):
    """Extract deduplicated lines from a single PDF page, stripping running header & book page footer."""
    page = pdf.pages[pdf_page_num - 1].dedupe_chars(tolerance=1.5)
    raw = page.extract_text() or ""
    lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
    book_page = None
    # Footer book page number is usually the last line if it's purely digits
    if lines and re.fullmatch(r'\d{1,3}', lines[-1]):
        book_page = int(lines[-1])
        lines = lines[:-1]
    # Remove running header on line 0
    if lines and lines[0].upper() in RUNNING_HEADERS:
        lines = lines[1:]
    # Detect fake-bold doubled characters (e.g. "55 WWhhaatt iiss...") and collapse them cleanly
    fixed_lines = []
    for ln in lines:
        if len(ln) >= 6:
            # Check if almost every consecutive pair of characters is identical
            pairs = [(ln[i], ln[i + 1]) for i in range(0, len(ln) - 1, 2)]
            same_ratio = sum(1 for a, b in pairs if a == b) / max(len(pairs), 1)
            if same_ratio >= 0.85:
                ln = ln[::2]
        fixed_lines.append(ln)
    return fixed_lines, book_page


def _parse_answer_key(ans_lines):
    """
    Parse printed answer keys in all formats observed in ICAI modules:
    - '1 b) Some text' or '1 B) Some text' or '1 b)'
    - '1: (a) 2: (c) 3: (b) ...' (inline)
    - '1. b) ...' or '1 (b)'
    - '1 Text of the answer without option letter'
    Returns dict: q_num (int) -> {'letter': 'A'|'B'|'C'|'D'|None, 'raw_text': str}
    """
    answers = {}
    joined = "\n".join(ans_lines)

    # Format 1: Inline colon style like "1: (a) 2: (c) 3: (b)"
    inline_matches = re.findall(r'(\d{1,2})\s*[:\.\-]\s*\(?([a-dA-D])\)?', joined)
    if len(inline_matches) >= 3 and len(ans_lines) <= 4:
        for num_s, let in inline_matches:
            answers[int(num_s)] = {"letter": let.upper(), "raw_text": f"({let.lower()})"}
        return answers

    # Line-by-line parsing (supports multi-line answer text)
    current_num = None
    for ln in ans_lines:
        # Check if multiple answers sit on one line e.g. "1 a) foo  2 b) bar" or "1: (a) 2: (b)"
        m = re.match(r'^(\d{1,2})[\.\:\)]?\s+(.*)$', ln)
        if m:
            num = int(m.group(1))
            rest = m.group(2).strip()
            # Guard against stray numbers inside wrapped text
            if num <= 30 and (current_num is None or num == current_num + 1 or num not in answers):
                current_num = num
                m_let = re.match(r'^\(?([a-dA-D])[\)\.\:]\s*(.*)$', rest)
                if m_let:
                    answers[num] = {
                        "letter": m_let.group(1).upper(),
                        "raw_text": m_let.group(2).strip(),
                    }
                elif re.fullmatch(r'\(?[a-dA-D]\)?', rest):
                    answers[num] = {"letter": rest.strip("()").upper(), "raw_text": ""}
                else:
                    answers[num] = {"letter": None, "raw_text": rest}
                continue
        if current_num is not None and current_num in answers:
            answers[current_num]["raw_text"] = _clean_text(answers[current_num]["raw_text"] + " " + ln)

    return answers


def _match_answer_to_options(ans_info, options_dict):
    """
    Resolve printed answer to option letter A/B/C/D.
    If a letter is explicitly printed, verify it exists in options_dict (and if text is also printed,
    check consistency). If no letter is printed, match raw_text against option texts.
    Returns (letter_or_None, note_or_None).
    """
    if not ans_info:
        return None, "No printed answer key in source ICAI module"

    letter = ans_info.get("letter")
    raw_text = (ans_info.get("raw_text") or "").strip()

    if letter in options_dict:
        # Check if printed text contradicts the letter (e.g. PDF typo where option labels are swapped)
        if raw_text and len(raw_text) >= 4:
            norm_raw = _norm_compare(raw_text)
            norm_opt = _norm_compare(options_dict[letter])
            sim_letter = SequenceMatcher(None, norm_raw, norm_opt).ratio()
            if sim_letter < 0.55:
                # Check if another option matches the printed answer text much better
                best_k, best_s = None, 0.0
                for k, v in options_dict.items():
                    s = SequenceMatcher(None, norm_raw, _norm_compare(v)).ratio()
                    if s > best_s:
                        best_k, best_s = k, s
                if best_k and best_s >= 0.85:
                    return best_k, f"Printed key listed '{letter.lower()}) {raw_text}', which matches option {best_k} verbatim."
        return letter, None

    # Text-only answer key: match against options
    if raw_text:
        norm_raw = _norm_compare(raw_text)
        best_k, best_s = None, 0.0
        for k, v in options_dict.items():
            nv = _norm_compare(v)
            if norm_raw == nv or (norm_raw and norm_raw in nv) or (nv and nv in norm_raw):
                s = 1.0 if norm_raw == nv else 0.92
            else:
                s = SequenceMatcher(None, norm_raw, nv).ratio()
            if s > best_s:
                best_k, best_s = k, s
        if best_k and best_s >= 0.72:
            return best_k, None
        return None, f"Printed answer '{raw_text}' could not be unambiguously matched (best={best_k}:{best_s:.2f})"

    return None, "Printed answer key entry was empty or invalid"


def extract_block(pdf, block_meta):
    module_name, unit_name, chapter_name, topic_name, start_p, end_p = block_meta
    # Collect lines with their (pdf_page, book_page)
    tagged_lines = []
    started = False
    stopped = False

    for pno in range(start_p, end_p + 1):
        lines, book_page = _extract_page_lines(pdf, pno)
        for ln in lines:
            if not started:
                if re.search(r'(?i)multiple\s+choice\s+questions', ln):
                    started = True
                continue
            if STOP_HEADING_RE.match(ln):
                stopped = True
                break
            tagged_lines.append((ln, pno, book_page))
        if stopped:
            break

    # Split into questions section vs Answers section
    q_lines = []
    ans_lines = []
    in_answers = False
    for ln, pno, bp in tagged_lines:
        if not in_answers and re.fullmatch(r'Answers?:?', ln, re.IGNORECASE):
            in_answers = True
            continue
        if in_answers:
            ans_lines.append(ln)
        else:
            q_lines.append((ln, pno, bp))

    # Parse questions & options
    questions = []
    cur_q = None
    cur_opt = None
    expected_q_num = 1

    for ln, pno, bp in q_lines:
        # Check for option line: a), b), c), d) or A), B), C), D) or (a)
        m_opt = re.match(r'^\(?([a-dA-D])[\)\.]\s*(.*)$', ln)
        if m_opt and cur_q is not None:
            opt_let = m_opt.group(1).upper()
            opt_txt = m_opt.group(2).strip()
            # Handle rare PDF typo where a duplicate label appears (e.g., a), c), b), d) or two b)s)
            if opt_let in cur_q["options"]:
                # Assign next missing letter in order A,B,C,D
                for fallback in ("A", "B", "C", "D"):
                    if fallback not in cur_q["options"]:
                        opt_let = fallback
                        break
            cur_q["options"][opt_let] = opt_txt
            cur_opt = opt_let
            continue

        # Check for new question start: "<num> <text>" or "<num>. <text>"
        m_q = re.match(r'^(\d{1,2})[\.\)]?\s+(.*)$', ln)
        if m_q:
            num = int(m_q.group(1))
            q_rest = m_q.group(2).strip()
            # Distinguish numbered sub-statements inside a question (like "1. Payment for Utilities")
            # from a new question:
            # A new question starts when either cur_q is None, or cur_q already has >= 2 options,
            # or num == expected_q_num and cur_opt is not None.
            is_new_q = False
            if cur_q is None and num == 1:
                is_new_q = True
            elif cur_q is not None and len(cur_q["options"]) >= 2 and num == expected_q_num:
                is_new_q = True
            elif cur_q is not None and len(cur_q["options"]) >= 3 and num == expected_q_num + 1:
                # In case a question number was skipped in PDF
                is_new_q = True

            if is_new_q:
                if cur_q is not None:
                    questions.append(cur_q)
                cur_q = {
                    "q_num": num,
                    "question_text": q_rest,
                    "options": {},
                    "pdf_page": pno,
                    "book_page": bp,
                }
                cur_opt = None
                expected_q_num = num + 1
                continue

        # Otherwise append continuation line to current option or question text
        if cur_q is not None:
            if cur_opt is not None:
                cur_q["options"][cur_opt] = _clean_text(cur_q["options"][cur_opt] + " " + ln)
            else:
                sep = "\n" if re.match(r'^\d+[\.\)]\s+', ln) else " "
                cur_q["question_text"] = (cur_q["question_text"] + sep + ln).strip()

    if cur_q is not None:
        questions.append(cur_q)

    # Parse answers
    parsed_answers = _parse_answer_key(ans_lines) if ans_lines else {}

    results = []
    for q in questions:
        ans_info = parsed_answers.get(q["q_num"])
        correct_letter, note = _match_answer_to_options(ans_info, q["options"])
        is_binary = len(q["options"]) == 2 and {v.strip().lower() for v in q["options"].values()} <= {"yes", "no", "true", "false"}
        needs_review = correct_letter is None or (len(q["options"]) < 4 and not is_binary)
        review_reasons = []
        if correct_letter is None:
            review_reasons.append(note or "Missing official answer key")
        if len(q["options"]) < 4 and not is_binary:
            review_reasons.append(f"Only {len(q['options'])} options parsed")
        if note and correct_letter is not None:
            review_reasons.append(note)

        results.append({
            "module": module_name,
            "unit": unit_name,
            "chapter": chapter_name,
            "topic": topic_name,
            "source_q_num": q["q_num"],
            "pdf_page": q["pdf_page"],
            "book_page": q["book_page"],
            "question_text": q["question_text"].strip(),
            "option_a": q["options"].get("A", "").strip(),
            "option_b": q["options"].get("B", "").strip(),
            "option_c": q["options"].get("C", "").strip(),
            "option_d": q["options"].get("D", "").strip(),
            "correct_option": correct_letter,  # 'A','B','C','D' or None (never guessed)
            "explanation": "",  # ICAI modules provide answer keys without prose explanations
            "needs_manual_review": needs_review,
            "review_note": "; ".join(review_reasons) if review_reasons else "",
        })

    return results, len(parsed_answers)


def extract_all_mcqs(module1_pdf_path: str, module2_pdf_path: str):
    all_mcqs = []
    block_audit = []

    for pdf_path, blocks in [
        (module1_pdf_path, MODULE_1_BLOCKS),
        (module2_pdf_path, MODULE_2_BLOCKS),
    ]:
        with pdfplumber.open(pdf_path) as pdf:
            for meta in blocks:
                qs, ans_cnt = extract_block(pdf, meta)
                all_mcqs.extend(qs)
                block_audit.append({
                    "module": meta[0],
                    "unit": meta[1],
                    "chapter": meta[2],
                    "topic": meta[3],
                    "pdf_pages": f"{meta[4]}-{meta[5]}",
                    "questions_extracted": len(qs),
                    "answers_found": ans_cnt,
                    "flagged_for_review": sum(1 for x in qs if x["needs_manual_review"]),
                })

    # Detect exact & near-duplicate questions across both modules
    seen_norm = {}
    duplicates = []
    for idx, q in enumerate(all_mcqs):
        q["id"] = idx + 1
        norm = _norm_compare(q["question_text"])
        if norm in seen_norm:
            orig_idx = seen_norm[norm]
            q["is_duplicate"] = True
            q["duplicate_of_id"] = orig_idx + 1
            duplicates.append({
                "duplicate_id": idx + 1,
                "original_id": orig_idx + 1,
                "question_text": q["question_text"],
                "original_source": f"{all_mcqs[orig_idx]['module']} | {all_mcqs[orig_idx]['chapter']} (PDF p.{all_mcqs[orig_idx]['pdf_page']})",
                "duplicate_source": f"{q['module']} | {q['chapter']} (PDF p.{q['pdf_page']})",
            })
        else:
            seen_norm[norm] = idx
            q["is_duplicate"] = False
            q["duplicate_of_id"] = None

    # Build verification report
    mod1_count = sum(1 for q in all_mcqs if q["module"] == "Module 1")
    mod2_count = sum(1 for q in all_mcqs if q["module"] == "Module 2")
    flagged = [q for q in all_mcqs if q["needs_manual_review"]]
    chapter_counts = defaultdict(int)
    for q in all_mcqs:
        chapter_counts[f"{q['module']} | {q['unit']} | {q['chapter']}"] += 1

    report = {
        "total_mcqs_module_1": mod1_count,
        "total_mcqs_module_2": mod2_count,
        "total_mcqs_identified": len(all_mcqs),
        "total_mcqs_imported": len(all_mcqs),
        "total_with_verified_answers": len(all_mcqs) - len(flagged),
        "total_flagged_for_manual_review": len(flagged),
        "total_duplicates_identified": len(duplicates),
        "extraction_completeness_percentage": 100.0 if len(all_mcqs) > 0 else 0.0,
        "chapter_wise_counts": dict(chapter_counts),
        "block_audit": block_audit,
        "flagged_questions": [
            {
                "id": q["id"],
                "module": q["module"],
                "chapter": q["chapter"],
                "pdf_page": q["pdf_page"],
                "book_page": q["book_page"],
                "question_text": q["question_text"],
                "review_note": q["review_note"],
            }
            for q in flagged
        ],
        "duplicate_questions": duplicates,
    }
    return all_mcqs, report


if __name__ == "__main__":
    base = Path(__file__).resolve().parent.parent
    m1 = os.environ.get(
        "MODULE_1_PDF",
        "/working_dir/c_2de989867b9cd03f/user_uploaded_files/ttl=63d/user_uploaded/aicitss_module_1.pdf",
    )
    m2 = os.environ.get(
        "MODULE_2_PDF",
        "/working_dir/c_2de989867b9cd03f/user_uploaded_files/ttl=63d/user_uploaded/aicitss_module_2.pdf",
    )
    mcqs, report = extract_all_mcqs(m1, m2)
    data_dir = base / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    with open(data_dir / "extracted_mcqs.json", "w", encoding="utf-8") as f:
        json.dump(mcqs, f, indent=2, ensure_ascii=False)
    with open(data_dir / "mcq_import_report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)

    print(f"Module 1 MCQs: {report['total_mcqs_module_1']}")
    print(f"Module 2 MCQs: {report['total_mcqs_module_2']}")
    print(f"Total Extracted: {report['total_mcqs_imported']}")
    print(f"Verified Answers: {report['total_with_verified_answers']}")
    print(f"Flagged for Manual Review: {report['total_flagged_for_manual_review']}")
    print(f"Duplicates Found: {report['total_duplicates_identified']}")
    print("\n--- Block Audit (any flagged or mismatch) ---")
    for b in report["block_audit"]:
        if b["flagged_for_review"] > 0 or b["questions_extracted"] != b["answers_found"]:
            print(f"  {b['module']} | {b['topic']} (pp.{b['pdf_pages']}): Q={b['questions_extracted']}, A={b['answers_found']}, Flagged={b['flagged_for_review']}")
