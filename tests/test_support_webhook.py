import hashlib
import hmac
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import public_mail, support_webhook

SECRET = "local-razorpay-webhook-test-secret"


@pytest.fixture
def client(monkeypatch):
    sent = []
    monkeypatch.setenv("RAZORPAY_WEBHOOK_SECRET", SECRET)
    monkeypatch.setenv("SUPPORT_NOTIFY_EMAIL", "owner@example.org")
    monkeypatch.setenv("PUBLIC_ORIGIN", "https://brief.example.org")
    monkeypatch.setattr(support_webhook, "get_store", lambda: None)
    monkeypatch.setattr(public_mail, "has_transport", lambda: True)
    monkeypatch.setattr(
        public_mail,
        "send_message",
        lambda to, subject, body, html, key, *a, **k: sent.append(
            (to, subject, body, html, key)
        ),
    )
    app = FastAPI()
    app.include_router(support_webhook.router)
    return TestClient(app), sent


def payment_event(kind="payment.captured", **entity):
    base = {
        "id": "pay_Test123456",
        "amount": 25000,
        "currency": "INR",
        "email": "reader@example.org",
        "notes": {"name": "Asha"},
    }
    base.update(entity)
    return json.dumps(
        {"event": kind, "payload": {"payment": {"entity": base}}}
    ).encode()


def post(client, payload, secret=SECRET):
    signature = hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()
    return client.post(
        "/api/support/razorpay-webhook",
        content=payload,
        headers={"X-Razorpay-Signature": signature, "Content-Type": "application/json"},
    )


def test_captured_payment_thanks_the_supporter_and_tells_the_owner(client):
    http, sent = client
    assert post(http, payment_event()).status_code == 200
    (
        (to_reader, subject, body, html, key),
        (to_owner, owner_subject, owner_body, owner_html, owner_key),
    ) = sent
    assert (
        to_reader == "reader@example.org"
        and subject == "Thank you for supporting Informa AI"
    )
    assert "Hi Asha," in body and "₹250" in body and "pay_Test123456" in body
    assert (
        "Thank you for the coffee" in html
        and 'href="https://brief.example.org"' in html
    )
    assert key == "support-thanks-pay_Test123456"
    assert (
        to_owner == "owner@example.org"
        and owner_subject == "New coffee for Informa AI: ₹250"
    )
    assert "reader@example.org" in owner_body and owner_html is None
    assert owner_key == "support-owner-pay_Test123456"


def test_retries_reuse_the_same_idempotency_keys(client):
    http, sent = client
    assert post(http, payment_event()).status_code == 200
    assert post(http, payment_event()).status_code == 200
    assert {item[4] for item in sent} == {
        "support-thanks-pay_Test123456",
        "support-owner-pay_Test123456",
    }


def test_bad_signature_and_missing_secret_are_rejected(client, monkeypatch):
    http, sent = client
    assert (
        post(http, payment_event(), secret="wrong-secret-value-1234").status_code == 401
    )
    monkeypatch.setenv("RAZORPAY_WEBHOOK_SECRET", "")
    assert post(http, payment_event()).status_code == 503
    assert sent == []


def test_other_events_and_missing_email_send_only_what_applies(client):
    http, sent = client
    assert post(http, payment_event(kind="payment.failed")).status_code == 200
    assert sent == []
    assert (
        post(
            http, payment_event(email="", notes=[], amount=500, currency="USD")
        ).status_code
        == 200
    )
    assert [item[0] for item in sent] == ["owner@example.org"]
    assert "$5" in sent[0][1] and "No email was given" in sent[0][2]


def test_html_escapes_supporter_supplied_names(client):
    http, sent = client
    assert post(http, payment_event(notes={"name": "Ann & Co"})).status_code == 200
    assert "Ann &amp; Co" in sent[0][3]
    sent.clear()
    assert (
        post(http, payment_event(notes={"name": "<script>x</script>"})).status_code
        == 200
    )
    assert "Hi," in sent[0][2] and "script" not in sent[0][3]


def test_malformed_payment_is_rejected(client):
    http, sent = client
    assert post(http, payment_event(id="not-a-payment")).status_code == 400
    assert post(http, payment_event(amount="250")).status_code == 400
    assert sent == []


def test_mail_failure_asks_razorpay_to_retry(client, monkeypatch):
    http, _ = client

    def fail(*args, **kwargs):
        raise OSError("down")

    monkeypatch.setattr(public_mail, "send_message", fail)
    assert post(http, payment_event()).status_code == 503
