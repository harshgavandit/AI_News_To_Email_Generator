"""Thank supporters and tell the owner when a "Buy me a coffee" payment completes.

Razorpay signs each webhook with a shared secret. PayPal Instant Payment Notifications (IPN)
cover PayPal.me payments and are confirmed by posting the message back to PayPal.
Nothing about the payment is stored: Resend's idempotency keys (one per payment and message)
stop retried notifications from sending twice.
"""

import hashlib
import hmac
import json
import logging
import os
import re
from decimal import Decimal, InvalidOperation
from html import escape
from urllib.parse import parse_qsl

import httpx

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from app import public_mail
from app.launch_store import get_store
from app.mail_capacity import mail_capacity

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/support")

EMAIL = re.compile(r"^[^@\s<>]{1,64}@[^@\s<>]{1,180}\.[A-Za-z]{2,24}$")
PAYMENT_ID = re.compile(r"^pay_[A-Za-z0-9]{6,40}$")
PAYPAL_TXN = re.compile(r"^[A-Z0-9]{8,24}$")
CURRENCY = re.compile(r"^[A-Z]{3}$")
MAX_DAILY_SUPPORT_EMAILS = 200
SYMBOLS = {"INR": "₹", "USD": "$", "EUR": "€", "GBP": "£"}


def valid_signature(body: bytes, signature: str, secret: str) -> bool:
    if not secret or not signature or len(signature) > 128:
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode(), signature.strip().encode())


def amount_label(amount: int, currency: str) -> str:
    value = f"{amount / 100:,.2f}".removesuffix(".00")
    symbol = SYMBOLS.get(currency)
    return f"{symbol}{value}" if symbol else f"{value} {currency}"


def decimal_label(value: str, currency: str) -> str:
    amount = Decimal(value)
    if not amount.is_finite() or not 0 < amount <= 1_000_000:
        raise ValueError
    return amount_label(int((amount * 100).to_integral_value()), currency)


def clean_text_name(value) -> str:
    if not isinstance(value, str):
        return ""
    value = " ".join(value.split())[:80]
    return "" if not value or any(char in value for char in "<>@/\\") else value


def clean_name(notes) -> str:
    if not isinstance(notes, dict):
        return ""
    for key in ("name", "full_name", "customer_name"):
        value = notes.get(key)
        if isinstance(value, str):
            value = " ".join(value.split())[:80]
            if value and not any(char in value for char in "<>@/\\"):
                return value
    return ""


def parse_payment(event: dict) -> dict:
    payment = event["payload"]["payment"]["entity"]
    ident, amount, currency = payment["id"], payment["amount"], payment["currency"]
    if not isinstance(ident, str) or not PAYMENT_ID.fullmatch(ident):
        raise ValueError
    if (
        not isinstance(amount, int)
        or isinstance(amount, bool)
        or not 0 < amount <= 100_000_000
    ):
        raise ValueError
    if not isinstance(currency, str) or not CURRENCY.fullmatch(currency):
        raise ValueError
    email = payment.get("email")
    email = (
        email.strip()
        if isinstance(email, str) and EMAIL.fullmatch(email.strip())
        else ""
    )
    return {
        "id": ident,
        "amount": amount_label(amount, currency),
        "email": email,
        "name": clean_name(payment.get("notes")),
        "provider": "Razorpay",
    }


def thank_you(payment: dict) -> tuple[str, str, str]:
    greeting = f"Hi {payment['name']}," if payment["name"] else "Hi,"
    site = public_mail_site()
    subject = "Thank you for supporting Informa AI"
    body = (
        f"{greeting}\n\n"
        f"Thank you for your {payment['amount']} coffee. It means a lot.\n\n"
        "Informa AI is free to read, with no ads and no paywall, and I build and run it on my own. "
        "Your support goes toward hosting and adding new sources.\n\n"
        f"Your payment reference is {payment['id']}. {payment['provider']} sends the receipt separately.\n\n"
        f"Harsh Gavand\nInforma AI · {site}\n"
    )
    html = f"""<!doctype html><html><body style="margin:0;padding:24px;background:#f3f5f4;font-family:Arial,Helvetica,sans-serif;color:#1d2a24;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;background:#ffffff;border:1px solid #d9e1db;border-radius:12px;">
<tr><td style="padding:28px;font-size:15px;line-height:1.6;">
<p style="margin:0 0 14px;font-size:20px;font-weight:700;">Thank you for the coffee</p>
<p style="margin:0 0 12px;">{escape(greeting)}</p>
<p style="margin:0 0 12px;">Thank you for your {escape(payment["amount"])} coffee. It means a lot.</p>
<p style="margin:0 0 12px;">Informa AI is free to read, with no ads and no paywall, and I build and run it on my own. Your support goes toward hosting and adding new sources.</p>
<p style="margin:0 0 18px;color:#506158;font-size:13px;">Payment reference: {escape(payment["id"])}. {escape(payment["provider"])} sends the receipt separately.</p>
<p style="margin:0;">Harsh Gavand<br><a href="{escape(site, quote=True)}" style="color:#294a3b;">Informa AI</a></p>
</td></tr></table></td></tr></table></body></html>"""
    return subject, body, html


def owner_note(payment: dict) -> tuple[str, str]:
    subject = f"New coffee for Informa AI: {payment['amount']}"
    body = (
        f"Someone bought you a coffee through {payment['provider']}.\n\n"
        f"Amount: {payment['amount']}\n"
        f"Name: {payment['name'] or 'Not provided'}\n"
        f"Email: {payment['email'] or 'Not provided'}\n"
        f"Payment ID: {payment['id']}\n\n"
        f"{'A thank-you email was sent to them.' if payment['email'] else 'No email was given, so no thank-you was sent.'}\n"
    )
    return subject, body


def public_mail_site() -> str:
    from app.web_digest import public_site

    return public_site()


def send_emails(payment: dict) -> None:
    if not public_mail.has_transport():
        raise OSError("Mail transport is not configured")
    store = get_store()
    if store:
        try:
            if not store.admit(
                [
                    ("outbound", public_mail.day(), mail_capacity().outbound),
                    ("support_email", public_mail.day(), MAX_DAILY_SUPPORT_EMAILS),
                ]
            ):
                logger.info("support_email_limit_reached")
                return
        except SQLAlchemyError:
            logger.warning("support_email_admission_unavailable")
    if payment["email"]:
        subject, body, html = thank_you(payment)
        public_mail.send_message(
            payment["email"], subject, body, html, f"support-thanks-{payment['id']}"
        )
    recipient = (
        os.getenv("SUPPORT_NOTIFY_EMAIL") or os.getenv("FEEDBACK_NOTIFY_EMAIL") or ""
    ).strip()
    if EMAIL.fullmatch(recipient):
        subject, body = owner_note(payment)
        public_mail.send_message(
            recipient, subject, body, None, f"support-owner-{payment['id']}"
        )


@router.post("/razorpay-webhook")
async def razorpay_webhook(request: Request):
    secret = os.getenv("RAZORPAY_WEBHOOK_SECRET", "")
    if len(secret) < 16:
        raise HTTPException(503, "Support payments are not configured.")
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > 64_000:
            raise HTTPException(413, "Event too large.")
    if not valid_signature(
        bytes(raw), request.headers.get("x-razorpay-signature", ""), secret
    ):
        raise HTTPException(401, "Invalid signature.")
    try:
        event = json.loads(raw)
        kind = event["event"]
    except (KeyError, ValueError, TypeError):
        raise HTTPException(400, "Invalid event.") from None
    if kind != "payment.captured":
        return {"received": True}
    try:
        payment = parse_payment(event)
    except (KeyError, ValueError, TypeError):
        raise HTTPException(400, "Invalid payment event.") from None
    try:
        await run_in_threadpool(send_emails, payment)
    except OSError:
        # Razorpay retries failed deliveries; Resend idempotency keys prevent duplicates.
        logger.warning("support_email_failed payment=%s", payment["id"])
        raise HTTPException(503, "Could not send support emails yet.") from None
    return {"received": True}


def paypal_verify_url() -> str:
    host = (
        "ipnpb.sandbox.paypal.com"
        if os.getenv("PAYPAL_IPN_SANDBOX") == "1"
        else "ipnpb.paypal.com"
    )
    return f"https://{host}/cgi-bin/webscr"


def paypal_verified(raw: bytes) -> bool:
    """Post the untouched message back to PayPal, as its IPN protocol requires."""
    response = httpx.post(
        paypal_verify_url(),
        content=b"cmd=_notify-validate&" + raw,
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": "InformaAI-IPN/1.0",
        },
        timeout=10,
    )
    response.raise_for_status()
    return response.text.strip() == "VERIFIED"


def parse_paypal(raw: bytes) -> dict[str, str]:
    charset = "utf-8"
    for key, value in parse_qsl(raw.decode("latin-1"), keep_blank_values=True):
        if key == "charset" and re.fullmatch(r"[A-Za-z0-9_-]{2,20}", value):
            charset = value
    try:
        text = raw.decode("latin-1")
        fields = dict(
            parse_qsl(text, keep_blank_values=True, encoding=charset, errors="replace")
        )
    except LookupError:
        fields = dict(parse_qsl(raw.decode("utf-8", "replace"), keep_blank_values=True))
    return fields


def paypal_payment(fields: dict[str, str], receiver: str) -> dict | None:
    """Return the payment to thank for, or None when this message needs no email."""
    if fields.get("payment_status") != "Completed":
        return None
    to = (fields.get("receiver_email") or fields.get("business") or "").strip().lower()
    if to != receiver.strip().lower():
        return None
    ident, currency = fields.get("txn_id", ""), fields.get("mc_currency", "")
    if not PAYPAL_TXN.fullmatch(ident) or not CURRENCY.fullmatch(currency):
        raise ValueError
    email = (fields.get("payer_email") or "").strip()
    return {
        "id": ident,
        "amount": decimal_label(fields.get("mc_gross", ""), currency),
        "email": email if EMAIL.fullmatch(email) else "",
        "name": clean_text_name(fields.get("first_name")),
        "provider": "PayPal",
    }


@router.post("/paypal-ipn")
async def paypal_ipn(request: Request):
    receiver = os.getenv("PAYPAL_RECEIVER_EMAIL", "").strip()
    if not EMAIL.fullmatch(receiver):
        raise HTTPException(503, "Support payments are not configured.")
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > 16_000:
            raise HTTPException(413, "Message too large.")
    try:
        verified = await run_in_threadpool(paypal_verified, bytes(raw))
    except httpx.HTTPError:
        # PayPal resends the notification later when we do not answer 200.
        raise HTTPException(503, "Could not confirm the notification yet.") from None
    if not verified:
        logger.warning("paypal_ipn_not_verified")
        return {"received": True}
    try:
        payment = paypal_payment(parse_paypal(bytes(raw)), receiver)
    except (ValueError, InvalidOperation):
        logger.warning("paypal_ipn_invalid_payment")
        return {"received": True}
    if payment is None:
        return {"received": True}
    try:
        await run_in_threadpool(send_emails, payment)
    except OSError:
        logger.warning("support_email_failed payment=%s", payment["id"])
        raise HTTPException(503, "Could not send support emails yet.") from None
    return {"received": True}
