import secrets
from datetime import date, datetime, timedelta

from app.extensions import db, socketio
from app.models.reservation import BookingHold, Reservation, ReservationTable
from app.models.restaurant import Restaurant
from app.models.review import Notification
from app.models.table import DiningTable
from app.services.allocation_service import (
    auto_allocate_table,
    check_operating_hours,
    get_conflicting_table_ids,
    utcnow,
)

VALID_TRANSITIONS = {
    "PENDING": {"CONFIRMED", "REJECTED", "CANCELLED", "EXPIRED"},
    "CONFIRMED": {"CHECKED_IN", "CANCELLED", "NO_SHOW"},
    "CHECKED_IN": {"COMPLETED"},
    "REJECTED": set(),
    "CANCELLED": set(),
    "COMPLETED": set(),
    "NO_SHOW": set(),
    "EXPIRED": set(),
}


class ReservationError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _emit_availability_update(restaurant_id: int, event_name: str, payload: dict) -> None:
    try:
        socketio.emit(event_name, payload, to=f"restaurant_public_{restaurant_id}")
        socketio.emit(event_name, payload, to=f"restaurant_admin_{restaurant_id}")
    except Exception:
        # Realtime push must never break a committed DB transaction
        pass


def _validate_request(
    restaurant: Restaurant, target_date: date, start_dt: datetime, end_dt: datetime, guest_count: int
) -> None:
    if restaurant.approval_status != "APPROVED":
        raise ReservationError("This restaurant is not currently accepting reservations.", 403)
    if guest_count < restaurant.min_guests or guest_count > restaurant.max_guests:
        raise ReservationError(
            f"Guest count must be between {restaurant.min_guests} and {restaurant.max_guests}.",
            400,
        )
    max_date = utcnow().date() + timedelta(days=restaurant.advance_booking_days)
    if target_date > max_date:
        raise ReservationError(
            f"Bookings are allowed up to {restaurant.advance_booking_days} days in advance.", 400
        )
    ok, msg = check_operating_hours(restaurant, target_date, start_dt, end_dt)
    if not ok:
        raise ReservationError(msg or "Selected time is outside operating hours.", 400)


def create_booking_hold(
    restaurant: Restaurant,
    customer_id: int,
    target_date: date,
    start_dt: datetime,
    end_dt: datetime,
    guest_count: int,
    table_id: int | None = None,
    hold_minutes: int = 10,
) -> BookingHold:
    _validate_request(restaurant, target_date, start_dt, end_dt, guest_count)

    if table_id is not None:
        table = DiningTable.query.filter_by(
            id=table_id, restaurant_id=restaurant.id, is_active=True
        ).first()
        if not table:
            raise ReservationError("Selected table not found.", 404)
        if table.capacity < guest_count:
            raise ReservationError("Selected table cannot accommodate this guest count.", 400)
        busy = get_conflicting_table_ids(
            restaurant.id,
            start_dt,
            end_dt,
            buffer_min=restaurant.buffer_time_min,
            exclude_customer_id=customer_id,
        )
        if table.id in busy:
            raise ReservationError("Selected table is no longer available for this slot.", 409)
    else:
        table = auto_allocate_table(
            restaurant, start_dt, end_dt, guest_count, exclude_customer_id=customer_id
        )
        if not table:
            raise ReservationError("No suitable table available for the selected slot.", 409)

    hold = BookingHold(
        hold_token=secrets.token_urlsafe(20),
        restaurant_id=restaurant.id,
        table_id=table.id,
        customer_id=customer_id,
        start_time=start_dt,
        end_time=end_dt,
        guest_count=guest_count,
        expires_at=utcnow() + timedelta(minutes=hold_minutes),
        is_consumed=False,
    )
    db.session.add(hold)
    db.session.commit()
    return hold


def create_reservation(
    restaurant: Restaurant,
    customer_id: int,
    target_date: date,
    start_dt: datetime,
    end_dt: datetime,
    guest_count: int,
    allocation_method: str = "AUTO",
    table_id: int | None = None,
    hold_token: str | None = None,
    special_requests: str | None = None,
) -> Reservation:
    """Create a reservation inside a locked transaction preventing double booking."""
    _validate_request(restaurant, target_date, start_dt, end_dt, guest_count)
    allocation_method = allocation_method.upper()
    if allocation_method not in {"SPECIFIC", "AUTO"}:
        allocation_method = "AUTO"

    hold = None
    if hold_token:
        hold = BookingHold.query.filter_by(
            hold_token=hold_token,
            restaurant_id=restaurant.id,
            customer_id=customer_id,
            is_consumed=False,
        ).first()
        if not hold or hold.expires_at <= utcnow():
            raise ReservationError("Booking hold has expired. Please select a slot again.", 409)
        table_id = hold.table_id
        allocation_method = "SPECIFIC"

    try:
        # Resolve target table
        if table_id is not None:
            # Lock the dining_tables row (MySQL InnoDB SELECT ... FOR UPDATE)
            table = (
                db.session.query(DiningTable)
                .filter_by(id=table_id, restaurant_id=restaurant.id, is_active=True)
                .with_for_update()
                .first()
            )
            if not table:
                raise ReservationError("Selected table not found.", 404)
            if table.capacity < guest_count:
                raise ReservationError("Selected table capacity is insufficient.", 400)
        else:
            table = auto_allocate_table(
                restaurant, start_dt, end_dt, guest_count, exclude_customer_id=customer_id
            )
            if not table:
                raise ReservationError("No suitable table available for the selected slot.", 409)
            # Re-lock selected table row before final conflict check
            table = (
                db.session.query(DiningTable)
                .filter_by(id=table.id, restaurant_id=restaurant.id)
                .with_for_update()
                .first()
            )

        # Authoritative overlap re-check under row lock
        busy_ids = get_conflicting_table_ids(
            restaurant.id,
            start_dt,
            end_dt,
            buffer_min=restaurant.buffer_time_min,
            exclude_customer_id=customer_id,
        )
        if table.id in busy_ids:
            raise ReservationError(
                "This table was just booked for an overlapping time slot. Please choose another.",
                409,
            )

        initial_status = "CONFIRMED" if restaurant.auto_confirm_reservations else "PENDING"
        reservation = Reservation(
            reservation_code=f"DF-{target_date.strftime('%y%m%d')}-{secrets.token_hex(3).upper()}",
            restaurant_id=restaurant.id,
            customer_id=customer_id,
            booking_date=target_date,
            start_time=start_dt,
            end_time=end_dt,
            guest_count=guest_count,
            allocation_method=allocation_method,
            status=initial_status,
            payment_status="NOT_REQUIRED" if float(restaurant.reservation_fee or 0) == 0 else "PENDING",
            reservation_fee=restaurant.reservation_fee or 0,
            special_requests=(special_requests or "").strip() or None,
            qr_token=secrets.token_urlsafe(20),
        )
        db.session.add(reservation)
        db.session.flush()

        db.session.add(
            ReservationTable(
                reservation_id=reservation.id,
                table_id=table.id,
                restaurant_id=restaurant.id,
            )
        )
        if hold:
            hold.is_consumed = True

        db.session.add(
            Notification(
                user_id=customer_id,
                restaurant_id=restaurant.id,
                title=f"Reservation {initial_status.title()}",
                message=(
                    f"{restaurant.name} — Table {table.table_number} on "
                    f"{start_dt.strftime('%Y-%m-%d %H:%M')} ({reservation.reservation_code})."
                ),
                notification_type="RESERVATION",
                reference_url=f"/reservations/my",
            )
        )
        db.session.commit()
    except ReservationError:
        db.session.rollback()
        raise
    except Exception:
        db.session.rollback()
        raise

    _emit_availability_update(
        restaurant.id,
        "table_availability_updated",
        {
            "restaurant_id": restaurant.id,
            "table_id": table.id,
            "date": target_date.isoformat(),
            "status": initial_status,
        },
    )
    return reservation


def transition_reservation_status(
    reservation: Reservation, new_status: str, reason: str | None = None
) -> Reservation:
    new_status = new_status.upper()
    allowed = VALID_TRANSITIONS.get(reservation.status, set())
    if new_status not in allowed:
        raise ReservationError(
            f"Cannot transition reservation from {reservation.status} to {new_status}.", 400
        )

    reservation.status = new_status
    if new_status == "CHECKED_IN":
        reservation.checked_in_at = utcnow()
    elif new_status == "CANCELLED":
        reservation.cancelled_at = utcnow()
        reservation.cancellation_reason = reason

    db.session.commit()
    _emit_availability_update(
        reservation.restaurant_id,
        "table_availability_updated",
        {
            "restaurant_id": reservation.restaurant_id,
            "reservation_code": reservation.reservation_code,
            "status": new_status,
        },
    )
    return reservation
