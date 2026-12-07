"""
UPI payment order creation, server-locked pricing validation, QR code generation,
WhatsApp confirmation link builder, and auditable admin approval workflow.
"""

import base64
import io
import os
import secrets
from datetime import datetime, timezone
from urllib.parse import quote, urlencode

from PIL import Image

FIXED_PRICE_INR = 29
ORIGINAL_PRICE_INR = 49
FIXED_CURRENCY = "INR"
DEFAULT_UPI_ID = "panchalvivek1005-1@okaxis"
DEFAULT_PAYEE_NAME = "Vivek Panchal"
DEFAULT_WHATSAPP_NUMBER = "918830049935"


def generate_order_id() -> str:
    """Generate a unique, traceable payment order ID."""
    ts = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    rand = secrets.token_hex(3).upper()
    return f"ADVITT-{ts}-{rand}"


def validate_fixed_amount(requested_amount=None) -> int:
    """
    Server-side price lock: always enforces ₹29 INR regardless of client input.
    Raises ValueError if a tampered amount is explicitly supplied.
    """
    if requested_amount is not None:
        try:
            parsed = int(float(requested_amount))
        except (TypeError, ValueError) as exc:
            raise ValueError("Invalid payment amount.") from exc
        if parsed != FIXED_PRICE_INR:
            raise ValueError(f"Subscription price is fixed at ₹{FIXED_PRICE_INR}. Tampered amount rejected.")
    return FIXED_PRICE_INR


def build_upi_uri(
    order_id: str,
    upi_id: str = DEFAULT_UPI_ID,
    payee_name: str = DEFAULT_PAYEE_NAME,
    amount_inr: int = FIXED_PRICE_INR,
) -> str:
    """Build an NPCI-compliant UPI payment URI with server-locked ₹29 amount."""
    locked_amount = validate_fixed_amount(amount_inr)
    params = {
        "pa": upi_id,
        "pn": payee_name,
        "am": f"{locked_amount:.2f}",
        "cu": FIXED_CURRENCY,
        "tn": f"Advanced ITT MCQ Portal {order_id}",
        "tr": order_id,
    }
    return f"upi://pay?{urlencode(params, quote_via=quote)}"


def generate_upi_qr_data_uri(upi_uri: str) -> str:
    """
    Generate a base64 PNG data URI for the UPI QR code.
    Uses the `qrcode` library when installed.
    """
    try:
        import qrcode
    except ImportError:
        return ""

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=3,
    )
    qr.add_data(upi_uri)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0f172a", back_color="#ffffff")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"


def build_whatsapp_confirmation_url(
    order_id: str,
    user_name: str,
    user_email: str,
    whatsapp_number: str = DEFAULT_WHATSAPP_NUMBER,
) -> str:
    """Build the WhatsApp confirmation link with the exact required prepopulated message."""
    message = (
        f"Hi Vivek, I have completed my ₹{FIXED_PRICE_INR} Advanced ITT MCQ subscription payment.\n"
        f"Order ID: {order_id}\n"
        f"Registered Name: {user_name}\n"
        f"Registered Email: {user_email}\n"
        "I am attaching my payment screenshot for verification. Please approve my subscription."
    )
    return f"https://wa.me/{whatsapp_number}?text={quote(message)}"


def validate_and_save_screenshot(file_storage, upload_folder: str, order_id: str, allowed_exts: set) -> str:
    """
    Validate uploaded payment evidence image using Pillow (content check, not just extension)
    and save it outside public static folders with a randomized safe filename.
    """
    if not file_storage or not file_storage.filename:
        raise ValueError("Please select a payment screenshot image to upload.")

    ext = file_storage.filename.rsplit(".", 1)[-1].lower() if "." in file_storage.filename else ""
    if ext not in allowed_exts:
        raise ValueError("Unsupported file type. Allowed formats: PNG, JPG, JPEG, WEBP.")

    raw_bytes = file_storage.read()
    if not raw_bytes:
        raise ValueError("Uploaded file is empty.")
    if len(raw_bytes) > 5 * 1024 * 1024:
        raise ValueError("File exceeds maximum allowed size of 5 MB.")

    # Verify actual image integrity with Pillow
    try:
        img = Image.open(io.BytesIO(raw_bytes))
        img.verify()
    except Exception as exc:
        raise ValueError("Uploaded file is not a valid image.") from exc

    os.makedirs(upload_folder, exist_ok=True)
    safe_name = f"{order_id}_{secrets.token_hex(6)}.{ext}"
    dest = os.path.join(upload_folder, safe_name)
    with open(dest, "wb") as f:
        f.write(raw_bytes)
    return safe_name


def approve_payment_order(db, order, admin_user, admin_note: str = ""):
    """
    Atomically approve a payment order, unlock the student's subscription,
    prevent duplicate approvals, and record an immutable audit log.
    """
    from models.payment import AdminApprovalLog

    if order.status == "APPROVED":
        raise ValueError(f"Order {order.order_id} is already APPROVED. Duplicate approval prevented.")

    prev_status = order.status
    now = datetime.now(timezone.utc)
    order.status = "APPROVED"
    order.admin_note = (admin_note or "").strip() or order.admin_note
    order.rejection_reason = None
    order.reviewed_by_admin_id = admin_user.id
    order.reviewed_at = now

    student = order.user
    student.subscription_status = "APPROVED"
    student.subscription_approved_at = now

    log = AdminApprovalLog(
        payment_order_id=order.id,
        admin_user_id=admin_user.id,
        action="APPROVED",
        previous_status=prev_status,
        new_status="APPROVED",
        note=admin_note or "Payment verified and lifetime access unlocked.",
    )
    db.session.add(log)
    db.session.commit()
    return order


def reject_payment_order(db, order, admin_user, rejection_reason: str, admin_note: str = ""):
    """
    Reject a payment order, keep subscription locked, record reason and audit log.
    """
    from models.payment import AdminApprovalLog

    if order.status == "APPROVED":
        raise ValueError(f"Order {order.order_id} is already APPROVED and cannot be rejected.")

    reason = (rejection_reason or "").strip()
    if not reason:
        raise ValueError("A rejection reason is required.")

    prev_status = order.status
    now = datetime.now(timezone.utc)
    order.status = "REJECTED"
    order.rejection_reason = reason
    order.admin_note = (admin_note or "").strip() or order.admin_note
    order.reviewed_by_admin_id = admin_user.id
    order.reviewed_at = now

    student = order.user
    if student.subscription_status != "APPROVED":
        student.subscription_status = "REJECTED"

    log = AdminApprovalLog(
        payment_order_id=order.id,
        admin_user_id=admin_user.id,
        action="REJECTED",
        previous_status=prev_status,
        new_status="REJECTED",
        note=f"Reason: {reason}" + (f" | Note: {admin_note}" if admin_note else ""),
    )
    db.session.add(log)
    db.session.commit()
    return order
