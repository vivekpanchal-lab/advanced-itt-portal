"""Authentication helpers, real email domain/MX verification, password validation, signed tokens, and RBAC decorators."""

from functools import lru_cache, wraps
import re
import smtplib
import socket
from email.message import EmailMessage

from flask import abort, current_app, flash, redirect, request, url_for
from flask_login import current_user
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")

# Blocked demo, placeholder, and disposable/temporary email domains
BLOCKED_EMAIL_DOMAINS = {
    # Demo / test / placeholder domains
    "example.com",
    "example.org",
    "example.net",
    "example.edu",
    "test.com",
    "test.org",
    "test.net",
    "demo.com",
    "demo.org",
    "sample.com",
    "fake.com",
    "fakeemail.com",
    "dummy.com",
    "abc.com",
    "xyz.com",
    "qwerty.com",
    "asdf.com",
    "mail.test",
    "localhost",
    "localdomain",
    "invalid",
    # Disposable / temporary inbox providers
    "mailinator.com",
    "guerrillamail.com",
    "guerrillamail.org",
    "guerrillamail.net",
    "sharklasers.com",
    "grr.la",
    "10minutemail.com",
    "10minutemail.net",
    "tempmail.com",
    "temp-mail.org",
    "temp-mail.io",
    "yopmail.com",
    "yopmail.fr",
    "yopmail.net",
    "trashmail.com",
    "trashmail.net",
    "throwawaymail.com",
    "dispostable.com",
    "getnada.com",
    "nada.email",
    "maildrop.cc",
    "fakeinbox.com",
    "mohmal.com",
    "emailondeck.com",
    "mintemail.com",
    "mytemp.email",
    "tempinbox.com",
    "burnermail.io",
    "mailnesia.com",
    "spamgourmet.com",
    "getairmail.com",
    "mailcatch.com",
    "crazymailing.com",
    "tempr.email",
    "discard.email",
}

COMMON_TYPO_DOMAINS = {
    "gamil.com": "gmail.com",
    "gmial.com": "gmail.com",
    "gmal.com": "gmail.com",
    "gmaill.com": "gmail.com",
    "gmail.co": "gmail.com",
    "gnail.com": "gmail.com",
    "yaho.com": "yahoo.com",
    "yahooo.com": "yahoo.com",
    "outlok.com": "outlook.com",
    "outllok.com": "outlook.com",
    "hotmal.com": "hotmail.com",
    "hotmial.com": "hotmail.com",
    "iclod.com": "icloud.com",
    "redifmail.com": "rediffmail.com",
}


def validate_email(email: str) -> bool:
    return bool(email and EMAIL_RE.match(email.strip()))


@lru_cache(maxsize=512)
def _domain_has_valid_mx(domain: str) -> bool:
    """
    Verify that a domain has live DNS MX records (capable of receiving real email).
    Falls back to DNS A/AAAA resolution if dnspython is not installed.
    """
    try:
        import dns.resolver

        resolver = dns.resolver.Resolver()
        resolver.lifetime = 4.0
        resolver.timeout = 2.0
        answers = resolver.resolve(domain, "MX")
        for rdata in answers:
            # RFC 7505 null MX (".") means the domain explicitly does NOT accept email
            if str(rdata.exchange).strip("."):
                return True
        return False
    except ImportError:
        try:
            socket.getaddrinfo(domain, None)
            return True
        except OSError:
            return False
    except Exception:
        return False


def validate_real_email_domain(email: str, check_dns: bool = True):
    """
    Validate email format, reject demo/placeholder/disposable/typo domains,
    and verify live DNS MX records so fake or random domains cannot register or log in.
    Returns (is_valid: bool, error_message: str).
    """
    cleaned = (email or "").strip().lower()
    if not validate_email(cleaned):
        return False, "Please enter a valid email address."

    local_part, domain = cleaned.rsplit("@", 1)
    if len(local_part) < 2 or ".." in cleaned or domain.startswith(".") or domain.endswith("."):
        return False, "Please enter a valid email address."

    # Reject reserved TLDs (.test, .example, .invalid, .local, .localhost)
    tld = domain.rsplit(".", 1)[-1]
    if tld in {"test", "example", "invalid", "local", "localhost"}:
        return False, "Demo or test email domains are not allowed. Please use your real email address."

    # Catch obvious typos
    if domain in COMMON_TYPO_DOMAINS:
        suggestion = COMMON_TYPO_DOMAINS[domain]
        return False, f"Did you mean '{local_part}@{suggestion}'? Please check the spelling of your email domain."

    # Reject blocked demo & disposable domains (including subdomains like sub.mailinator.com)
    parts = domain.split(".")
    for i in range(len(parts) - 1):
        candidate = ".".join(parts[i:])
        if candidate in BLOCKED_EMAIL_DOMAINS:
            return False, "Temporary, disposable, or demo email domains are not allowed. Please use a real personal or institutional email address."

    # Live DNS MX record verification (skipped only when app.config['TESTING'] is True)
    if check_dns:
        if not _domain_has_valid_mx(domain):
            return False, f"The email domain '@{domain}' does not appear to be a valid mail server. Please use a real email address (e.g., Gmail, Outlook, Yahoo, or your organization email)."

    return True, ""


def validate_password_strength(password: str):
    """Return (is_valid, error_message)."""
    if not password or len(password) < 8:
        return False, "Password must be at least 8 characters long."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return False, "Password must include at least one letter and one number."
    return True, ""


def generate_signed_token(payload: str, salt: str) -> str:
    serializer = URLSafeTimedSerializer(current_app.config["SECRET_KEY"])
    return serializer.dumps(payload, salt=salt)


def verify_signed_token(token: str, salt: str, max_age: int = 3600):
    serializer = URLSafeTimedSerializer(current_app.config["SECRET_KEY"])
    try:
        return serializer.loads(token, salt=salt, max_age=max_age)
    except (BadSignature, SignatureExpired):
        return None


def is_smtp_configured() -> bool:
    """Return True when SMTP server & credentials are configured for OTP delivery."""
    return bool(
        current_app.config.get("MAIL_SERVER")
        and current_app.config.get("MAIL_USERNAME")
        and current_app.config.get("MAIL_PASSWORD")
    )


def send_optional_email(to_email: str, subject: str, body: str) -> bool:
    """Send transactional/OTP email via SMTP (supports TLS port 587 and SSL port 465)."""
    server = current_app.config.get("MAIL_SERVER") or ""
    if not server:
        return False
    try:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = current_app.config.get("MAIL_FROM") or current_app.config.get("MAIL_USERNAME") or "noreply@example.com"
        msg["To"] = to_email
        msg.set_content(body)
        port = int(current_app.config.get("MAIL_PORT", 587))
        user = current_app.config.get("MAIL_USERNAME")
        pwd = current_app.config.get("MAIL_PASSWORD")
        if port == 465:
            with smtplib.SMTP_SSL(server, port, timeout=12) as smtp:
                if user and pwd:
                    smtp.login(user, pwd)
                smtp.send_message(msg)
        else:
            with smtplib.SMTP(server, port, timeout=12) as smtp:
                smtp.starttls()
                if user and pwd:
                    smtp.login(user, pwd)
                smtp.send_message(msg)
        return True
    except Exception:
        return False


def admin_required(view_func):
    """Strict RBAC decorator restricting route access to authenticated admin accounts."""
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not current_user.is_authenticated:
            flash("Please sign in with an administrator account.", "warning")
            return redirect(url_for("admin.admin_login", next=request.full_path))
        if not current_user.is_admin:
            abort(403)
        return view_func(*args, **kwargs)
    return wrapped


def log_user_activity(db, user_id: int, action: str, details: str = ""):
    from models.user import UserActivityLog

    entry = UserActivityLog(
        user_id=user_id,
        action=action,
        details=details[:500] if details else "",
        ip_address=request.headers.get("X-Forwarded-For", request.remote_addr or "")[:64],
    )
    db.session.add(entry)
    db.session.commit()
