from flask import g, jsonify, render_template

from app.blueprints.analytics import analytics_bp
from app.extensions import db
from app.models.order import Order, OrderItem
from app.models.reservation import Reservation
from app.models.review import Review
from app.models.user import RoleName
from app.services.tenant_service import role_required, tenant_required


def _compute_owner_summary(restaurant_id: int) -> dict:
    total_res = Reservation.query.filter_by(restaurant_id=restaurant_id).count()
    confirmed_res = Reservation.query.filter_by(
        restaurant_id=restaurant_id, status="CONFIRMED"
    ).count()
    completed_res = Reservation.query.filter_by(
        restaurant_id=restaurant_id, status="COMPLETED"
    ).count()
    cancelled_res = Reservation.query.filter_by(
        restaurant_id=restaurant_id, status="CANCELLED"
    ).count()

    total_orders = Order.query.filter_by(restaurant_id=restaurant_id).count()
    total_revenue = (
        db.session.query(db.func.coalesce(db.func.sum(Order.total_amount), 0))
        .filter(Order.restaurant_id == restaurant_id, Order.status != "CANCELLED")
        .scalar()
    )
    avg_order_value = float(total_revenue) / total_orders if total_orders > 0 else 0.0

    # Reservation status breakdown for Chart.js
    res_status_rows = (
        db.session.query(Reservation.status, db.func.count(Reservation.id))
        .filter_by(restaurant_id=restaurant_id)
        .group_by(Reservation.status)
        .all()
    )
    res_breakdown = {row[0]: int(row[1]) for row in res_status_rows}

    # Popular dishes
    top_dishes_rows = (
        db.session.query(
            OrderItem.item_name_snapshot,
            db.func.sum(OrderItem.quantity).label("qty"),
        )
        .join(Order, Order.id == OrderItem.order_id)
        .filter(Order.restaurant_id == restaurant_id, Order.status != "CANCELLED")
        .group_by(OrderItem.item_name_snapshot)
        .order_by(db.desc("qty"))
        .limit(5)
        .all()
    )

    # Sentiment breakdown
    sent_rows = (
        db.session.query(Review.sentiment_label, db.func.count(Review.id))
        .filter_by(restaurant_id=restaurant_id)
        .group_by(Review.sentiment_label)
        .all()
    )
    sentiment = {row[0] or "UNSCORED": int(row[1]) for row in sent_rows}

    return {
        "total_reservations": total_res,
        "confirmed_reservations": confirmed_res,
        "completed_reservations": completed_res,
        "cancelled_reservations": cancelled_res,
        "total_orders": total_orders,
        "total_revenue": round(float(total_revenue), 2),
        "avg_order_value": round(avg_order_value, 2),
        "reservation_status_breakdown": res_breakdown,
        "top_dishes": [{"name": r[0], "qty": int(r[1])} for r in top_dishes_rows],
        "sentiment": sentiment,
    }


@analytics_bp.route("/owner/analytics")
@role_required(RoleName.RESTAURANT_OWNER)
@tenant_required(require_approved=False)
def owner_analytics():
    rest = g.current_restaurant
    summary = _compute_owner_summary(rest.id)
    return render_template("restaurant/analytics.html", restaurant=rest, summary=summary)


@analytics_bp.route("/api/owner/analytics/summary")
@role_required(RoleName.RESTAURANT_OWNER)
@tenant_required(require_approved=False)
def api_owner_summary():
    return jsonify(_compute_owner_summary(g.current_restaurant.id))
