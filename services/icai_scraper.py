"""
Official ICAI Notification & Advanced ITT Important Dates Retriever.
Scrapes public official ICAI pages respectfully with timeouts and caching.
NEVER fabricates announcements or exam dates when unreachable or unannounced.
"""

import re
from datetime import datetime, timezone
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

OFFICIAL_ICAI_SOURCES = [
    {
        "name": "ICAI Official Announcements",
        "url": "https://www.icai.org/category/announcements",
    },
    {
        "name": "ICAI Examination Announcements",
        "url": "https://www.icai.org/category/examination-announcements",
    },
    {
        "name": "ICAI AICITSS / Advanced IT Portal",
        "url": "https://advit.icaiexam.icai.org/",
    },
]

ADV_ITT_KEYWORDS = (
    "advanced itt",
    "advanced it",
    "aicitss",
    "advit",
    "information technology test",
    "advanced information technology",
)

HEADERS = {
    "User-Agent": "AdvancedITTPracticePortal/1.0 (+Educational ICAI Student Companion; Contact: Vivek Panchal)",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

DATE_RE = re.compile(
    r"\b(\d{1,2}(?:st|nd|rd|th)?\s+(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s*,?\s*20\d{2}|\d{1,2}[-/\.]\d{1,2}[-/\.]20\d{2})\b",
    re.IGNORECASE,
)


def _is_adv_itt(text: str) -> bool:
    low = (text or "").lower()
    return any(kw in low for kw in ADV_ITT_KEYWORDS)


def fetch_icai_notifications(db, timeout: int = 10):
    """
    Attempt to retrieve live notifications from official ICAI pages and store them in DB.
    Returns summary dict with counts and any retrieval errors (never creates dummy data).
    """
    from models.notification import ICAINotification, NotificationFetchLog

    now = datetime.now(timezone.utc)
    total_saved = 0
    errors = []

    for src in OFFICIAL_ICAI_SOURCES:
        url = src["url"]
        items_found = 0
        try:
            resp = requests.get(url, headers=HEADERS, timeout=timeout)
            resp.raise_for_status()
            soup = BeautifulSoup(resp.text, "html.parser")

            # Parse announcement links from ICAI listing pages
            candidates = soup.select("a[href]")
            seen_urls = set()
            for a in candidates:
                title = " ".join(a.get_text(" ", strip=True).split())
                href = (a.get("href") or "").strip()
                if not title or len(title) < 18 or not href or href.startswith("#") or href.startswith("javascript:"):
                    continue
                full_url = urljoin(url, href)
                if full_url in seen_urls:
                    continue
                # Keep ICAI post/announcement links or Advanced IT portal notices
                if ("icai.org/post/" in full_url or "advit.icaiexam.icai.org" in full_url or _is_adv_itt(title)):
                    seen_urls.add(full_url)
                    date_match = DATE_RE.search(title)
                    pub_date = date_match.group(1) if date_match else None
                    is_itt = _is_adv_itt(title) or "advit.icaiexam.icai.org" in full_url
                    existing = ICAINotification.query.filter_by(source_url=full_url).first()
                    if existing:
                        existing.title = title[:300]
                        existing.published_date = pub_date or existing.published_date
                        existing.is_advanced_itt_related = is_itt
                        existing.fetched_at = now
                    else:
                        notif = ICAINotification(
                            title=title[:300],
                            published_date=pub_date,
                            category="Advanced ITT" if is_itt else src["name"],
                            summary=f"Retrieved from {src['name']}. Click the official link to read the full ICAI notice.",
                            source_url=full_url[:500],
                            is_advanced_itt_related=is_itt,
                            fetched_at=now,
                        )
                        db.session.add(notif)
                    items_found += 1
                    total_saved += 1
                    if items_found >= 25:
                        break

            db.session.add(
                NotificationFetchLog(
                    source_url=url,
                    success=True,
                    items_found=items_found,
                    fetched_at=now,
                )
            )
            db.session.commit()
        except Exception as exc:
            err_msg = f"{src['name']} ({url}): {exc}"
            errors.append(err_msg)
            db.session.add(
                NotificationFetchLog(
                    source_url=url,
                    success=False,
                    items_found=0,
                    error_message=str(exc)[:500],
                    fetched_at=now,
                )
            )
            db.session.commit()

    return {
        "saved_or_updated": total_saved,
        "errors": errors,
        "fetched_at": now.isoformat(),
    }
