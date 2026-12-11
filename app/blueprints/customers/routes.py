from flask import flash, g, redirect, render_template, url_for
from flask_login import current_user, login_required

from app.blueprints.customers import customers_bp
from app.extensions import db
from app.models.order import Order
from app.models.reservation import Reservation
from app.models.review import Notification
from app.models.user import RoleName, User
from app.services.tenant_service import role_required, tenant_required


@customers_bp.route("/owner/customers")
@role_required(RoleName.RESTAURANT_OWNER)
@tenant_required(require_approved=False)
def owner_customers():
    rest = g.current_restaurant

    res_rows = (
        db.session.query(Reservation.customer_id, db.func.count(Reservation.id))
        .filter_by(restaurant_id=rest.id)
        .group_by(Reservation.customer_id)
        .all()
    )
    res_map = {r[0]: int(r[1]) for r in res_rows if r[0]}

    ord_rows = (
        db.session.query(
            Order.customer_id,
            db.func.count(Order.id),
            db.func.coalesce(db.func.sum(Order.total_amount), 0),
        )
        .filter(Order.restaurant_id == rest.id, Order.customer_id.isnot(None))
        .group_by(Order.customer_id)
        .all()
    )
    ord_map = {r[0]: (int(r[1]), float(r[2])) for r in ord_rows}

    customer_ids = set(res_map.keys()) | set(ord_map.keys())
    records = []
    if customer_ids:
        users = User.query.filter(User.id.in_(customer_ids)).all()
        for u in users:
            ord_count, spend = ord_map.get(u.id, (0, 0.0))
            visits = res_map.get(u.id, 0) + ord_count
            segment = "VIP" if (spend >= 2000 or visits >= 5) else ("Regular" if visits >= 2 else "New")
            records.append(
                {
                    "user": u,
                    "reservations": res_map.get(u.id, 0),
                    "orders": ord_count,
                    "spend": spend,
                    "segment": segment,
                }
            )
        records.sort(key=lambda x: x["spend"], reverse=True)

    return render_template("restaurant/customers.html", restaurant=rest, customers=records)


@customers_bp.route("/notifications")
@login_required
def my_notifications():
    items = (
        Notification.query.filter_by(user_id=current_user.id)
        .order_by(Notification.created_at.desc())
        .limit(50)
        .all()
    )
    return render_template("customer/notifications.html", notifications=items)


@customers_bp.route("/notifications/read-all", methods=["POST"])
@login_required
def mark_all_read():
    Notification.query.filter_by(user_id=current_user.id, is_read=False).update(
        {"is_read": True}
    )
    db.session.commit()
    flash("All notifications marked as read.", "success")
    return redirect(url_for("customers.my_notifications"))
