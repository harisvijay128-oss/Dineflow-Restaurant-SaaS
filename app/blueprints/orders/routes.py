from flask import abort, flash, g, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.blueprints.orders import orders_bp
from app.extensions import db
from app.models.menu import FoodCategory, MenuItem
from app.models.order import Order
from app.models.restaurant import Restaurant
from app.models.table import DiningTable
from app.models.user import RoleName
from app.services.order_service import OrderError, create_order, transition_order_status
from app.services.tenant_service import get_scoped_or_404, role_required, tenant_required


@orders_bp.route("/r/<slug>/order")
def order_menu(slug: str):
    restaurant = Restaurant.query.filter_by(slug=slug, approval_status="APPROVED").first()
    if not restaurant:
        abort(404)
    categories = (
        FoodCategory.query.filter_by(restaurant_id=restaurant.id, is_active=True)
        .order_by(FoodCategory.sort_order.asc(), FoodCategory.name.asc())
        .all()
    )
    items = (
        MenuItem.query.filter_by(restaurant_id=restaurant.id, is_available=True)
        .order_by(MenuItem.category_id.asc(), MenuItem.name.asc())
        .all()
    )
    return render_template(
        "public/order.html",
        restaurant=restaurant,
        categories=categories,
        items=items,
        table=None,
    )


@orders_bp.route("/order/qr/<qr_token>")
def order_via_qr(qr_token: str):
    """Dine-in ordering route bound to a specific table QR token."""
    table = DiningTable.query.filter_by(qr_token=qr_token, is_active=True).first()
    if not table:
        abort(404)
    restaurant = db.session.get(Restaurant, table.restaurant_id)
    if not restaurant or restaurant.approval_status != "APPROVED":
        abort(404)
    categories = (
        FoodCategory.query.filter_by(restaurant_id=restaurant.id, is_active=True)
        .order_by(FoodCategory.sort_order.asc(), FoodCategory.name.asc())
        .all()
    )
    items = (
        MenuItem.query.filter_by(restaurant_id=restaurant.id, is_available=True)
        .order_by(MenuItem.category_id.asc(), MenuItem.name.asc())
        .all()
    )
    return render_template(
        "public/order.html",
        restaurant=restaurant,
        categories=categories,
        items=items,
        table=table,
    )


@orders_bp.route("/api/orders", methods=["POST"])
def api_create_order():
    data = request.get_json(silent=True) or {}
    restaurant = Restaurant.query.filter_by(
        id=data.get("restaurant_id"), approval_status="APPROVED"
    ).first()
    if not restaurant:
        return jsonify({"error": "Restaurant not found"}), 404

    order_type = (data.get("order_type") or "TAKEAWAY").upper()
    # Require login for takeaway/delivery; allow guest dine-in QR orders
    if order_type != "DINE_IN" and not current_user.is_authenticated:
        return jsonify({"error": "Please sign in to place takeaway or delivery orders."}), 401

    try:
        order = create_order(
            restaurant=restaurant,
            cart_items=data.get("items") or [],
            order_type=order_type,
            customer_id=current_user.id if current_user.is_authenticated else None,
            table_id=data.get("table_id"),
            delivery_address=data.get("delivery_address"),
            customer_notes=data.get("customer_notes"),
        )
        return (
            jsonify(
                {
                    "order_id": order.id,
                    "order_code": order.order_code,
                    "status": order.status,
                    "subtotal": str(order.subtotal),
                    "tax_amount": str(order.tax_amount),
                    "delivery_fee": str(order.delivery_fee),
                    "total_amount": str(order.total_amount),
                }
            ),
            201,
        )
    except OrderError as exc:
        return jsonify({"error": exc.message}), exc.status_code


@orders_bp.route("/orders/my")
@login_required
def my_orders():
    items = (
        Order.query.filter_by(customer_id=current_user.id)
        .order_by(Order.created_at.desc())
        .all()
    )
    return render_template("customer/orders.html", orders=items)


@orders_bp.route("/orders/<int:order_id>/cancel", methods=["POST"])
@login_required
def cancel_my_order(order_id: int):
    order = Order.query.filter_by(id=order_id, customer_id=current_user.id).first()
    if not order:
        abort(404)
    try:
        transition_order_status(order, "CANCELLED")
        flash(f"Order {order.order_code} cancelled.", "info")
    except OrderError as exc:
        flash(exc.message, "error")
    return redirect(url_for("orders.my_orders"))


@orders_bp.route("/owner/orders")
@role_required(RoleName.RESTAURANT_OWNER)
@tenant_required(require_approved=False)
def owner_orders():
    rest = g.current_restaurant
    status_filter = (request.args.get("status") or "").upper()
    query = Order.query.filter_by(restaurant_id=rest.id)
    if status_filter in {"PLACED", "CONFIRMED", "PREPARING", "READY", "OUT_FOR_DELIVERY", "COMPLETED", "CANCELLED"}:
        query = query.filter_by(status=status_filter)
    items = query.order_by(Order.created_at.desc()).all()
    return render_template(
        "restaurant/orders.html",
        restaurant=rest,
        orders=items,
        status_filter=status_filter,
    )


@orders_bp.route("/owner/orders/<int:order_id>/status", methods=["POST"])
@role_required(RoleName.RESTAURANT_OWNER)
@tenant_required(require_approved=False)
def owner_update_status(order_id: int):
    order = get_scoped_or_404(Order, order_id, g.current_restaurant.id)
    new_status = (request.form.get("status") or "").upper()
    try:
        transition_order_status(order, new_status)
        flash(f"Order {order.order_code} moved to {new_status}.", "success")
    except OrderError as exc:
        flash(exc.message, "error")
    return redirect(url_for("orders.owner_orders"))
