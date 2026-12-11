from datetime import date, datetime, time, timedelta, timezone

from app.models.reservation import BookingHold, Reservation, ReservationTable
from app.models.restaurant import (
    Restaurant,
    RestaurantOperatingHours,
    RestaurantSpecialClosure,
)
from app.models.table import DiningTable

ACTIVE_RESERVATION_STATUSES = ("PENDING", "CONFIRMED", "CHECKED_IN")


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def check_operating_hours(
    restaurant: Restaurant, target_date: date, start_dt: datetime, end_dt: datetime
) -> tuple[bool, str | None]:
    """Validate booking date & time against special closures and weekly operating hours."""
    closure = RestaurantSpecialClosure.query.filter_by(
        restaurant_id=restaurant.id, date=target_date
    ).first()
    if closure:
        if closure.is_closed:
            reason = f" ({closure.reason})" if closure.reason else ""
            return False, f"Restaurant is closed on {target_date.isoformat()}{reason}."
        open_t = closure.special_open_time
        close_t = closure.special_close_time
    else:
        day_hours = RestaurantOperatingHours.query.filter_by(
            restaurant_id=restaurant.id, day_of_week=target_date.weekday()
        ).first()
        if not day_hours:
            return True, None
        if day_hours.is_closed:
            return False, "Restaurant is closed on the selected day."
        open_t = day_hours.open_time
        close_t = day_hours.close_time

    if open_t and close_t:
        req_open = start_dt.time()
        req_close = end_dt.time()
        # Handle standard same-day hours
        if close_t > open_t:
            if req_open < open_t or req_close > close_t or end_dt.date() != start_dt.date():
                return (
                    False,
                    f"Bookings must fit within operating hours ({open_t.strftime('%H:%M')}–{close_t.strftime('%H:%M')}).",
                )
    return True, None


def get_conflicting_table_ids(
    restaurant_id: int,
    start_dt: datetime,
    end_dt: datetime,
    buffer_min: int = 0,
    exclude_customer_id: int | None = None,
) -> set[int]:
    """Return IDs of tables occupied by overlapping active reservations or unexpired holds."""
    win_start = start_dt - timedelta(minutes=buffer_min)
    win_end = end_dt + timedelta(minutes=buffer_min)
    now = utcnow()

    res_rows = (
        ReservationTable.query.join(Reservation, Reservation.id == ReservationTable.reservation_id)
        .filter(
            ReservationTable.restaurant_id == restaurant_id,
            Reservation.status.in_(ACTIVE_RESERVATION_STATUSES),
            Reservation.start_time < win_end,
            Reservation.end_time > win_start,
        )
        .with_entities(ReservationTable.table_id)
        .all()
    )
    busy = {row[0] for row in res_rows}

    hold_query = BookingHold.query.filter(
        BookingHold.restaurant_id == restaurant_id,
        BookingHold.is_consumed.is_(False),
        BookingHold.expires_at > now,
        BookingHold.start_time < win_end,
        BookingHold.end_time > win_start,
    )
    if exclude_customer_id is not None:
        hold_query = hold_query.filter(BookingHold.customer_id != exclude_customer_id)

    for row in hold_query.with_entities(BookingHold.table_id).all():
        busy.add(row[0])

    return busy


def find_available_tables(
    restaurant: Restaurant,
    start_dt: datetime,
    end_dt: datetime,
    guest_count: int,
    exclude_customer_id: int | None = None,
) -> list[DiningTable]:
    """Return active tables that fit guest_count and have no overlapping reservation/hold."""
    busy_ids = get_conflicting_table_ids(
        restaurant.id,
        start_dt,
        end_dt,
        buffer_min=restaurant.buffer_time_min,
        exclude_customer_id=exclude_customer_id,
    )
    candidates = (
        DiningTable.query.filter(
            DiningTable.restaurant_id == restaurant.id,
            DiningTable.is_active.is_(True),
            DiningTable.operational_status != "INACTIVE",
            DiningTable.capacity >= guest_count,
        )
        .all()
    )
    free = [t for t in candidates if t.id not in busy_ids]
    # Best-fit ordering: fewest wasted seats first, then capacity, then table_number
    free.sort(key=lambda t: (t.capacity - guest_count, t.capacity, t.table_number))
    return free


def auto_allocate_table(
    restaurant: Restaurant,
    start_dt: datetime,
    end_dt: datetime,
    guest_count: int,
    exclude_customer_id: int | None = None,
) -> DiningTable | None:
    """Select the single most suitable available table minimizing unused seats."""
    free = find_available_tables(
        restaurant, start_dt, end_dt, guest_count, exclude_customer_id=exclude_customer_id
    )
    return free[0] if free else None


def parse_booking_window(
    restaurant: Restaurant, booking_date_str: str, start_time_str: str
) -> tuple[date, datetime, datetime]:
    target_date = date.fromisoformat(booking_date_str)
    start_t = time.fromisoformat(start_time_str)
    start_dt = datetime.combine(target_date, start_t)
    end_dt = start_dt + timedelta(minutes=restaurant.default_reservation_duration_min)
    return target_date, start_dt, end_dt
