from datetime import date

from flask import (
    Response,
    abort,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required

from app.blueprints.reservations import reservations_bp
from app.extensions import db
from app.models.reservation import Reservation
from app.models.restaurant import Restaurant
from app.models.user import RoleName
from app.services.allocation_service import (
    check_operating_hours,
    find_available_tables,
    parse_booking_window,
)
from app.services.qr_service import generate_qr_png_bytes
from app.services.reservation_service import (
    ReservationError,
    create_booking_hold,
    create_reservation,
    transition_reservation_status,
)
from app.services.tenant_service import get_scoped_or_404, role_required, tenant_required


@reservations_bp.route("/r/<slug>/reserve", methods=["GET", "POST"])
@login_required
def reserve_page(slug: str):
    restaurant = Restaurant.query.filter_by(slug=slug, approval_status="APPROVED").first()
    if not restaurant:
        abort(404)

    if request.method == "POST":
        booking_date_str = request.form.get("booking_date", "")
        start_time_str = request.form.get("start_time", "")
        guest_count = request.form.get("guest_count", type=int) or 2
        allocation_method = (request.form.get("allocation_method") or "AUTO").upper()
        table_id = request.form.get("table_id", type=int) if allocation_method == "SPECIFIC" else None
        special_requests = request.form.get("special_requests")

        try:
            target_date, start_dt, end_dt = parse_booking_window(
                restaurant, booking_date_str, start_time_str
            )
            res = create_reservation(
                restaurant=restaurant,
                customer_id=current_user.id,
                target_date=target_date,
                start_dt=start_dt,
                end_dt=end_dt,
                guest_count=guest_count,
                allocation_method=allocation_method,
                table_id=table_id,
                special_requests=special_requests,
            )
            flash(
                f"Reservation {res.reservation_code} is {res.status}!",
                "success",
            )
            return redirect(url_for("reservations.my_reservations"))
        except ValueError:
            flash("Invalid date or time format.", "error")
        except ReservationError as exc:
            flash(exc.message, "error")

    return render_template(
        "public/reserve.html",
        restaurant=restaurant,
        default_date=date.today().isoformat(),
    )


@reservations_bp.route("/api/restaurants/<int:restaurant_id>/availability")
def api_availability(restaurant_id: int):
    restaurant = Restaurant.query.filter_by(id=restaurant_id, approval_status="APPROVED").first()
    if not restaurant:
        return jsonify({"error": "Restaurant not found"}), 404

    date_str = request.args.get("date", "")
    time_str = request.args.get("time", "")
    guests = request.args.get("guests", type=int) or 2

    if not date_str or not time_str:
        return jsonify({"error": "date and time query parameters are required"}), 400

    try:
        target_date, start_dt, end_dt = parse_booking_window(restaurant, date_str, time_str)
    except ValueError:
        return jsonify({"error": "Invalid date or time format"}), 400

    ok, msg = check_operating_hours(restaurant, target_date, start_dt, end_dt)
    if not ok:
        return jsonify({"available": False, "message": msg, "tables": []}), 200

    uid = current_user.id if current_user.is_authenticated else None
    free_tables = find_available_tables(
        restaurant, start_dt, end_dt, guests, exclude_customer_id=uid
    )
    return jsonify(
        {
            "available": len(free_tables) > 0,
            "start_time": start_dt.strftime("%H:%M"),
            "end_time": end_dt.strftime("%H:%M"),
            "tables": [
                {
                    "id": t.id,
                    "table_number": t.table_number,
                    "capacity": t.capacity,
                    "table_type": t.table_type,
                    "section": t.section.name if t.section else "Main",
                }
                for t in free_tables
            ],
        }
    )


@reservations_bp.route("/api/reservations/hold", methods=["POST"])
@login_required
def api_create_hold():
    data = request.get_json(silent=True) or {}
    restaurant_id = data.get("restaurant_id")
    restaurant = Restaurant.query.filter_by(id=restaurant_id, approval_status="APPROVED").first()
    if not restaurant:
        return jsonify({"error": "Restaurant not found"}), 404

    try:
        target_date, start_dt, end_dt = parse_booking_window(
            restaurant, data.get("date", ""), data.get("time", "")
        )
        hold = create_booking_hold(
            restaurant=restaurant,
            customer_id=current_user.id,
            target_date=target_date,
            start_dt=start_dt,
            end_dt=end_dt,
            guest_count=int(data.get("guests", 2)),
            table_id=data.get("table_id"),
        )
        return (
            jsonify(
                {
                    "hold_token": hold.hold_token,
                    "table_id": hold.table_id,
                    "expires_at": hold.expires_at.isoformat(),
                }
            ),
            201,
        )
    except ValueError:
        return jsonify({"error": "Invalid date, time, or guest count"}), 400
    except ReservationError as exc:
        return jsonify({"error": exc.message}), exc.status_code


@reservations_bp.route("/reservations/my")
@login_required
def my_reservations():
    items = (
        Reservation.query.filter_by(customer_id=current_user.id)
        .order_by(Reservation.start_time.desc())
        .all()
    )
    return render_template("customer/reservations.html", reservations=items)


@reservations_bp.route("/reservations/<int:reservation_id>/cancel", methods=["POST"])
@login_required
def cancel_my_reservation(reservation_id: int):
    res = Reservation.query.filter_by(id=reservation_id, customer_id=current_user.id).first()
    if not res:
        abort(404)
    try:
        transition_reservation_status(
            res, "CANCELLED", reason=(request.form.get("reason") or "Cancelled by customer")
        )
        flash(f"Reservation {res.reservation_code} cancelled.", "info")
    except ReservationError as exc:
        flash(exc.message, "error")
    return redirect(url_for("reservations.my_reservations"))


@reservations_bp.route("/reservations/<int:reservation_id>/qr")
@login_required
def reservation_qr(reservation_id: int):
    res = db.session.get(Reservation, reservation_id)
    if not res:
        abort(404)
    # Only the owning customer, restaurant owner, or Super Admin can view the QR ticket
    is_owner = (
        current_user.has_role(RoleName.RESTAURANT_OWNER)
        and Restaurant.query.filter_by(id=res.restaurant_id, owner_id=current_user.id).first()
        is not None
    )
    if res.customer_id != current_user.id and not is_owner and not current_user.has_role(RoleName.SUPER_ADMIN):
        abort(403)
    png = generate_qr_png_bytes(f"dineflow://reservation/{res.qr_token}")
    return Response(png, mimetype="image/png")


@reservations_bp.route("/owner/reservations")
@role_required(RoleName.RESTAURANT_OWNER)
@tenant_required(require_approved=False)
def owner_reservations():
    rest = g.current_restaurant
    status_filter = (request.args.get("status") or "").upper()
    query = Reservation.query.filter_by(restaurant_id=rest.id)
    if status_filter in {"PENDING", "CONFIRMED", "CHECKED_IN", "COMPLETED", "CANCELLED", "NO_SHOW", "REJECTED"}:
        query = query.filter_by(status=status_filter)
    items = query.order_by(Reservation.start_time.desc()).all()
    return render_template(
        "restaurant/reservations.html",
        restaurant=rest,
        reservations=items,
        status_filter=status_filter,
    )


@reservations_bp.route("/owner/reservations/<int:reservation_id>/status", methods=["POST"])
@role_required(RoleName.RESTAURANT_OWNER)
@tenant_required(require_approved=False)
def owner_update_status(reservation_id: int):
    res = get_scoped_or_404(Reservation, reservation_id, g.current_restaurant.id)
    new_status = (request.form.get("status") or "").upper()
    try:
        transition_reservation_status(res, new_status)
        flash(f"Reservation {res.reservation_code} updated to {new_status}.", "success")
    except ReservationError as exc:
        flash(exc.message, "error")
    return redirect(url_for("reservations.owner_reservations"))
