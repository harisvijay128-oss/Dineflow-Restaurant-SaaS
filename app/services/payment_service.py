import hashlib
import hmac
from datetime import datetime, timezone
from decimal import Decimal

from flask import current_app

from app.extensions import db
from app.models.order import Order
from app.models.payment import Payment, WebhookEvent
from app.models.reservation import Reservation


class PaymentError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def verify_hmac_signature(message: str, signature: str, secret: str) -> bool:
    if not secret or not signature:
        return False
    expected = hmac.new(
        secret.encode("utf-8"), message.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature)


def create_payment_for_order(order: Order) -> Payment:
    """Create a Razorpay order (or test-mode stub when keys are unset) and persist Payment."""
    existing = Payment.query.filter_by(order_id=order.id, status="CAPTURED").first()
    if existing:
        raise PaymentError("Order is already paid.", 409)

    amount_paise = int(Decimal(str(order.total_amount)) * 100)
    key_id = current_app.config.get("RAZORPAY_KEY_ID")
    key_secret = current_app.config.get("RAZORPAY_KEY_SECRET")

    if key_id and key_secret:
        import razorpay

        client = razorpay.Client(auth=(key_id, key_secret))
        rp_order = client.order.create(
            {
                "amount": amount_paise,
                "currency": "INR",
                "receipt": order.order_code,
                "payment_capture": 1,
            }
        )
        provider_order_id = rp_order["id"]
    else:
        # Local dev fallback when Razorpay test credentials are not configured
        import secrets

        provider_order_id = f"order_dev_{secrets.token_hex(8)}"

    payment = Payment(
        restaurant_id=order.restaurant_id,
        customer_id=order.customer_id,
        order_id=order.id,
        provider="RAZORPAY",
        provider_order_id=provider_order_id,
        amount=order.total_amount,
        currency="INR",
        status="CREATED",
    )
    db.session.add(payment)
    db.session.commit()
    return payment


def verify_and_capture_payment(
    provider_order_id: str,
    provider_payment_id: str,
    provider_signature: str,
) -> Payment:
    """Verify Razorpay HMAC-SHA256 payment signature on the backend and mark captured."""
    payment = (
        db.session.query(Payment)
        .filter_by(provider_order_id=provider_order_id)
        .with_for_update()
        .first()
    )
    if not payment:
        raise PaymentError("Payment record not found.", 404)
    if payment.status == "CAPTURED":
        return payment  # Idempotent

    secret = current_app.config.get("RAZORPAY_KEY_SECRET", "")
    msg = f"{provider_order_id}|{provider_payment_id}"
    if not verify_hmac_signature(msg, provider_signature, secret):
        payment.status = "FAILED"
        payment.failure_reason = "Invalid payment signature"
        db.session.commit()
        raise PaymentError("Payment signature verification failed.", 400)

    payment.provider_payment_id = provider_payment_id
    payment.provider_signature = provider_signature
    payment.status = "CAPTURED"
    payment.paid_at = _utcnow()

    if payment.order_id:
        order = db.session.get(Order, payment.order_id)
        if order:
            order.payment_status = "PAID"
            if order.status == "PLACED":
                order.status = "CONFIRMED"

    if payment.reservation_id:
        res = db.session.get(Reservation, payment.reservation_id)
        if res:
            res.payment_status = "PAID"
            if res.status == "PENDING":
                res.status = "CONFIRMED"

    db.session.commit()
    return payment


def process_razorpay_webhook(raw_body: bytes, signature: str, payload: dict) -> tuple[bool, str]:
    """Verify webhook signature and process event idempotently via webhook_events.event_id."""
    secret = current_app.config.get("RAZORPAY_WEBHOOK_SECRET", "")
    if not verify_hmac_signature(raw_body.decode("utf-8"), signature, secret):
        raise PaymentError("Invalid webhook signature.", 400)

    event_id = payload.get("id") or payload.get("event_id")
    event_type = payload.get("event", "")
    if not event_id:
        raise PaymentError("Missing webhook event ID.", 400)

    if WebhookEvent.query.filter_by(event_id=event_id).first():
        return False, "Duplicate webhook event ignored."

    event = WebhookEvent(
        provider="RAZORPAY",
        event_id=event_id,
        event_type=event_type,
        payload_json=payload,
        processed=False,
    )
    db.session.add(event)
    db.session.flush()

    entity = (
        payload.get("payload", {})
        .get("payment", {})
        .get("entity", {})
    )
    rp_order_id = entity.get("order_id")
    rp_payment_id = entity.get("id")

    if rp_order_id and event_type == "payment.captured":
        payment = Payment.query.filter_by(provider_order_id=rp_order_id).first()
        if payment and payment.status != "CAPTURED":
            payment.status = "CAPTURED"
            payment.provider_payment_id = rp_payment_id
            payment.paid_at = _utcnow()
            if payment.order_id:
                order = db.session.get(Order, payment.order_id)
                if order:
                    order.payment_status = "PAID"
                    if order.status == "PLACED":
                        order.status = "CONFIRMED"

    event.processed = True
    db.session.commit()
    return True, "Webhook processed."
