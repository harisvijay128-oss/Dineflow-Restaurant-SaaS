import hashlib
import hmac
import json
from decimal import Decimal

import pytest

from app.extensions import db
from app.models.menu import FoodCategory, MenuItem
from app.models.order import Order
from app.models.table import DiningTable
from app.services.auth_service import register_customer, register_owner
from app.services.order_service import OrderError, create_order, transition_order_status
from app.services.payment_service import (
    PaymentError,
    create_payment_for_order,
    process_razorpay_webhook,
    verify_and_capture_payment,
)


def _setup_restaurant_with_menu():
    _, rest = register_owner(
        "Owner", "ordowner@example.com", "Pass1234!", "+919666600001", "Spice Loft", "Chennai", "1 St"
    )
    rest.approval_status = "APPROVED"
    rest.tax_percent = Decimal("5.00")
    rest.delivery_fee = Decimal("40.00")
    db.session.flush()

    cat = FoodCategory(restaurant_id=rest.id, name="Mains")
    db.session.add(cat)
    db.session.flush()

    dish = MenuItem(
        restaurant_id=rest.id,
        category_id=cat.id,
        name="Butter Chicken",
        price=Decimal("300.00"),
        is_available=True,
    )
    unavailable = MenuItem(
        restaurant_id=rest.id,
        category_id=cat.id,
        name="Seasonal Fish",
        price=Decimal("450.00"),
        is_available=False,
    )
    table = DiningTable(restaurant_id=rest.id, table_number="T1", capacity=4, qr_token="spice-t1-qr")
    db.session.add_all([dish, unavailable, table])
    db.session.commit()
    return rest, dish, unavailable, table


def test_order_totals_computed_server_side_and_rejects_unavailable(app):
    with app.app_context():
        rest, dish, unavailable, table = _setup_restaurant_with_menu()
        cust = register_customer("Diner", "diner@example.com", "Pass1234!")

        # Delivery order: 2 * 300 = 600, tax 5% = 30, delivery = 40 -> total 670
        order = create_order(
            restaurant=rest,
            cart_items=[{"menu_item_id": dish.id, "quantity": 2}],
            order_type="DELIVERY",
            customer_id=cust.id,
            delivery_address="42 Lake View Road",
        )
        assert order.subtotal == Decimal("600.00")
        assert order.tax_amount == Decimal("30.00")
        assert order.delivery_fee == Decimal("40.00")
        assert order.total_amount == Decimal("670.00")

        # Unavailable dish rejected
        with pytest.raises(OrderError) as exc:
            create_order(
                restaurant=rest,
                cart_items=[{"menu_item_id": unavailable.id, "quantity": 1}],
                order_type="DINE_IN",
                table_id=table.id,
            )
        assert exc.value.status_code == 409


def test_order_status_transitions(app):
    with app.app_context():
        rest, dish, _, table = _setup_restaurant_with_menu()
        order = create_order(
            restaurant=rest,
            cart_items=[{"menu_item_id": dish.id, "quantity": 1}],
            order_type="DINE_IN",
            table_id=table.id,
        )
        transition_order_status(order, "CONFIRMED")
        transition_order_status(order, "PREPARING")
        transition_order_status(order, "READY")
        # Dine-in cannot transition to OUT_FOR_DELIVERY
        with pytest.raises(OrderError):
            transition_order_status(order, "OUT_FOR_DELIVERY")
        transition_order_status(order, "COMPLETED")
        assert order.status == "COMPLETED"


def test_payment_signature_verification_and_duplicate_webhook_prevention(app):
    app.config["RAZORPAY_KEY_SECRET"] = "test_secret_key"
    app.config["RAZORPAY_WEBHOOK_SECRET"] = "test_webhook_secret"

    with app.app_context():
        rest, dish, _, _ = _setup_restaurant_with_menu()
        cust = register_customer("Payer", "payer@example.com", "Pass1234!")
        order = create_order(
            restaurant=rest,
            cart_items=[{"menu_item_id": dish.id, "quantity": 1}],
            order_type="TAKEAWAY",
            customer_id=cust.id,
        )
        payment = create_payment_for_order(order)

        # Invalid signature rejected
        with pytest.raises(PaymentError):
            verify_and_capture_payment(payment.provider_order_id, "pay_123", "bad_sig")
        assert payment.status == "FAILED"

        # Valid signature accepted
        good_sig = hmac.new(
            b"test_secret_key",
            f"{payment.provider_order_id}|pay_valid_1".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        captured = verify_and_capture_payment(payment.provider_order_id, "pay_valid_1", good_sig)
        assert captured.status == "CAPTURED"
        assert db.session.get(Order, order.id).payment_status == "PAID"

        # Duplicate webhook event prevented
        payload = {
            "id": "evt_unique_001",
            "event": "payment.captured",
            "payload": {"payment": {"entity": {"order_id": payment.provider_order_id, "id": "pay_valid_1"}}},
        }
        raw = json.dumps(payload).encode("utf-8")
        wh_sig = hmac.new(b"test_webhook_secret", raw, hashlib.sha256).hexdigest()

        first_ok, _ = process_razorpay_webhook(raw, wh_sig, payload)
        second_ok, msg = process_razorpay_webhook(raw, wh_sig, payload)
        assert first_ok is True
        assert second_ok is False
        assert "Duplicate" in msg
