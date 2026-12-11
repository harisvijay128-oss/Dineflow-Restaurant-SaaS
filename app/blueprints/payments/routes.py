from flask import current_app, jsonify, request
from flask_login import current_user, login_required

from app.blueprints.payments import payments_bp
from app.extensions import csrf, db
from app.models.order import Order
from app.services.payment_service import (
    PaymentError,
    create_payment_for_order,
    process_razorpay_webhook,
    verify_and_capture_payment,
)


@payments_bp.route("/create", methods=["POST"])
@login_required
def create_payment():
    data = request.get_json(silent=True) or {}
    order_id = data.get("order_id")
    order = db.session.get(Order, order_id) if order_id else None
    if not order or order.customer_id != current_user.id:
        return jsonify({"error": "Order not found"}), 404

    try:
        payment = create_payment_for_order(order)
        return (
            jsonify(
                {
                    "payment_id": payment.id,
                    "razorpay_order_id": payment.provider_order_id,
                    "amount_paise": int(payment.amount * 100),
                    "currency": payment.currency,
                    "key_id": current_app.config.get("RAZORPAY_KEY_ID", ""),
                }
            ),
            201,
        )
    except PaymentError as exc:
        return jsonify({"error": exc.message}), exc.status_code


@payments_bp.route("/verify", methods=["POST"])
@login_required
def verify_payment():
    data = request.get_json(silent=True) or {}
    try:
        payment = verify_and_capture_payment(
            provider_order_id=data.get("razorpay_order_id", ""),
            provider_payment_id=data.get("razorpay_payment_id", ""),
            provider_signature=data.get("razorpay_signature", ""),
        )
        return jsonify({"status": payment.status, "order_id": payment.order_id}), 200
    except PaymentError as exc:
        return jsonify({"error": exc.message}), exc.status_code


@payments_bp.route("/webhook", methods=["POST"])
@csrf.exempt
def razorpay_webhook():
    signature = request.headers.get("X-Razorpay-Signature", "")
    payload = request.get_json(silent=True) or {}
    try:
        processed, message = process_razorpay_webhook(request.get_data(), signature, payload)
        return jsonify({"processed": processed, "message": message}), 200
    except PaymentError as exc:
        return jsonify({"error": exc.message}), exc.status_code
