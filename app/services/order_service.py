import secrets
from decimal import Decimal

from app.extensions import db, socketio
from app.models.menu import MenuItem
from app.models.order import Order, OrderItem
from app.models.restaurant import Restaurant
from app.models.review import Notification
from app.models.table import DiningTable

ORDER_TRANSITIONS = {
    "PLACED": {"CONFIRMED", "CANCELLED"},
    "CONFIRMED": {"PREPARING", "CANCELLED"},
    "PREPARING": {"READY"},
    "READY": {"OUT_FOR_DELIVERY", "COMPLETED"},
    "OUT_FOR_DELIVERY": {"COMPLETED"},
    "COMPLETED": set(),
    "CANCELLED": set(),
}


class OrderError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _emit_order_event(restaurant_id: int, payload: dict) -> None:
    try:
        socketio.emit("order_updated", payload, to=f"restaurant_admin_{restaurant_id}")
    except Exception:
        pass


def create_order(
    restaurant: Restaurant,
    cart_items: list[dict],
    order_type: str,
    customer_id: int | None = None,
    table_id: int | None = None,
    reservation_id: int | None = None,
    delivery_address: str | None = None,
    customer_notes: str | None = None,
) -> Order:
    """Validate cart strictly against DB prices/availability and create an Order."""
    if restaurant.approval_status != "APPROVED":
        raise OrderError("This restaurant is not currently accepting orders.", 403)

    order_type = (order_type or "TAKEAWAY").upper()
    if order_type not in {"DINE_IN", "TAKEAWAY", "DELIVERY"}:
        raise OrderError("Invalid order type.", 400)
    if order_type == "DINE_IN" and not restaurant.supports_dine_in:
        raise OrderError("Dine-in ordering is disabled for this restaurant.", 400)
    if order_type == "TAKEAWAY" and not restaurant.supports_takeaway:
        raise OrderError("Takeaway ordering is disabled for this restaurant.", 400)
    if order_type == "DELIVERY":
        if not restaurant.supports_delivery:
            raise OrderError("Delivery ordering is disabled for this restaurant.", 400)
        if not (delivery_address or "").strip():
            raise OrderError("Delivery address is required for delivery orders.", 400)

    if not cart_items:
        raise OrderError("Your cart is empty.", 400)

    if table_id is not None:
        table = DiningTable.query.filter_by(
            id=table_id, restaurant_id=restaurant.id, is_active=True
        ).first()
        if not table:
            raise OrderError("Invalid table for this restaurant.", 404)

    subtotal = Decimal("0.00")
    order_item_models: list[OrderItem] = []

    for entry in cart_items:
        menu_item_id = entry.get("menu_item_id")
        qty = entry.get("quantity", 0)
        if not isinstance(menu_item_id, int) or not isinstance(qty, int) or qty < 1:
            raise OrderError("Invalid cart item or quantity.", 400)

        # Always fetch authoritative price and availability from MySQL
        item = MenuItem.query.filter_by(
            id=menu_item_id, restaurant_id=restaurant.id
        ).first()
        if not item:
            raise OrderError("One of the items in your cart does not exist.", 404)
        if not item.is_available:
            raise OrderError(f"'{item.name}' is currently unavailable.", 409)

        unit_price = Decimal(str(item.effective_price))
        line_total = (unit_price * qty).quantize(Decimal("0.01"))
        subtotal += line_total

        order_item_models.append(
            OrderItem(
                menu_item_id=item.id,
                item_name_snapshot=item.name,
                unit_price_snapshot=unit_price,
                quantity=qty,
                line_total=line_total,
                item_notes=(entry.get("notes") or "").strip()[:255] or None,
            )
        )

    tax_rate = Decimal(str(restaurant.tax_percent or 0)) / Decimal("100")
    tax_amount = (subtotal * tax_rate).quantize(Decimal("0.01"))
    delivery_fee = (
        Decimal(str(restaurant.delivery_fee or 0)).quantize(Decimal("0.01"))
        if order_type == "DELIVERY"
        else Decimal("0.00")
    )
    total_amount = (subtotal + tax_amount + delivery_fee).quantize(Decimal("0.01"))

    order = Order(
        order_code=f"ORD-{secrets.token_hex(4).upper()}",
        restaurant_id=restaurant.id,
        customer_id=customer_id,
        table_id=table_id,
        reservation_id=reservation_id,
        order_type=order_type,
        status="PLACED",
        payment_status="PENDING",
        subtotal=subtotal,
        discount_amount=Decimal("0.00"),
        tax_amount=tax_amount,
        delivery_fee=delivery_fee,
        total_amount=total_amount,
        delivery_address=(delivery_address or "").strip() or None,
        customer_notes=(customer_notes or "").strip() or None,
    )
    order.items = order_item_models
    db.session.add(order)
    db.session.flush()

    if customer_id:
        db.session.add(
            Notification(
                user_id=customer_id,
                restaurant_id=restaurant.id,
                title="Order Placed",
                message=f"{restaurant.name} — Order {order.order_code} total ₹{total_amount}.",
                notification_type="ORDER",
                reference_url="/orders/my",
            )
        )
    db.session.commit()

    _emit_order_event(
        restaurant.id,
        {"order_code": order.order_code, "status": order.status, "order_type": order.order_type},
    )
    return order


def transition_order_status(order: Order, new_status: str) -> Order:
    new_status = (new_status or "").upper()
    allowed = ORDER_TRANSITIONS.get(order.status, set())
    if new_status not in allowed:
        raise OrderError(
            f"Cannot transition order from {order.status} to {new_status}.", 400
        )
    if new_status == "OUT_FOR_DELIVERY" and order.order_type != "DELIVERY":
        raise OrderError("Only delivery orders can be marked Out for Delivery.", 400)

    order.status = new_status
    db.session.commit()
    _emit_order_event(
        order.restaurant_id,
        {"order_code": order.order_code, "status": order.status},
    )
    return order
