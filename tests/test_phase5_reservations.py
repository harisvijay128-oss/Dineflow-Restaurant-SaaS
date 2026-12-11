from datetime import date, datetime, time, timedelta

import pytest

from app.extensions import db
from app.models.restaurant import (
    RestaurantOperatingHours,
    RestaurantSpecialClosure,
)
from app.models.table import DiningTable
from app.services.allocation_service import parse_booking_window
from app.services.auth_service import register_customer, register_owner
from app.services.reservation_service import (
    ReservationError,
    create_booking_hold,
    create_reservation,
    transition_reservation_status,
)


def _setup_approved_restaurant():
    owner, rest = register_owner(
        "Chef", "chef@example.com", "ChefPass1!", "+919555500001", "Ember Room", "Chennai", "1 Road"
    )
    rest.approval_status = "APPROVED"
    rest.default_reservation_duration_min = 90
    rest.buffer_time_min = 15
    for d in range(7):
        db.session.add(
            RestaurantOperatingHours(
                restaurant_id=rest.id,
                day_of_week=d,
                open_time=time(11, 0),
                close_time=time(23, 0),
                is_closed=False,
            )
        )
    t2 = DiningTable(restaurant_id=rest.id, table_number="T1", capacity=2, qr_token="qr-t1")
    t4 = DiningTable(restaurant_id=rest.id, table_number="T2", capacity=4, qr_token="qr-t2")
    t6 = DiningTable(restaurant_id=rest.id, table_number="T3", capacity=6, qr_token="qr-t3")
    db.session.add_all([t2, t4, t6])
    db.session.commit()
    return rest, [t2, t4, t6]


def test_auto_allocation_picks_best_fit_table(app):
    with app.app_context():
        rest, [t2, t4, t6] = _setup_approved_restaurant()
        c1 = register_customer("Alice", "alice@example.com", "Pass1234!")
        target = (date.today() + timedelta(days=1)).isoformat()
        td, sdt, edt = parse_booking_window(rest, target, "19:00")

        res = create_reservation(rest, c1.id, td, sdt, edt, guest_count=3, allocation_method="AUTO")
        assert res.status == "CONFIRMED"
        assert res.tables[0].table_id == t4.id  # Best fit for 3 guests is 4-seater, not 6-seater


def test_overlapping_and_buffer_booking_prevented(app):
    with app.app_context():
        rest, [t2, t4, t6] = _setup_approved_restaurant()
        c1 = register_customer("Bob", "bob@example.com", "Pass1234!")
        c2 = register_customer("Carol", "carol@example.com", "Pass1234!")
        target = (date.today() + timedelta(days=1)).isoformat()
        td, sdt, edt = parse_booking_window(rest, target, "19:00")

        create_reservation(rest, c1.id, td, sdt, edt, 2, allocation_method="SPECIFIC", table_id=t2.id)

        # Exact overlap rejected with 409
        with pytest.raises(ReservationError) as exc:
            create_reservation(rest, c2.id, td, sdt, edt, 2, allocation_method="SPECIFIC", table_id=t2.id)
        assert exc.value.status_code == 409

        # Within 15-min buffer (ends 20:30, next starts 20:40) rejected
        td2, sdt2, edt2 = parse_booking_window(rest, target, "20:40")
        with pytest.raises(ReservationError) as exc2:
            create_reservation(rest, c2.id, td2, sdt2, edt2, 2, allocation_method="SPECIFIC", table_id=t2.id)
        assert exc2.value.status_code == 409


def test_outside_hours_and_closed_day_rejected(app):
    with app.app_context():
        rest, _ = _setup_approved_restaurant()
        c1 = register_customer("Dan", "dan@example.com", "Pass1234!")
        tomorrow = date.today() + timedelta(days=1)

        # Outside operating hours (09:00 < 11:00)
        td, sdt, edt = parse_booking_window(rest, tomorrow.isoformat(), "09:00")
        with pytest.raises(ReservationError):
            create_reservation(rest, c1.id, td, sdt, edt, 2)

        # Special closure holiday
        db.session.add(
            RestaurantSpecialClosure(restaurant_id=rest.id, date=tomorrow, is_closed=True, reason="Maintenance")
        )
        db.session.commit()
        td2, sdt2, edt2 = parse_booking_window(rest, tomorrow.isoformat(), "19:00")
        with pytest.raises(ReservationError) as exc:
            create_reservation(rest, c1.id, td2, sdt2, edt2, 2)
        assert "closed" in exc.value.message.lower()


def test_hold_blocks_other_user_and_transition_lifecycle(app):
    with app.app_context():
        rest, [t2, _, _] = _setup_approved_restaurant()
        c1 = register_customer("Eve", "eve@example.com", "Pass1234!")
        c2 = register_customer("Frank", "frank@example.com", "Pass1234!")
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        td, sdt, edt = parse_booking_window(rest, tomorrow, "18:00")

        hold = create_booking_hold(rest, c1.id, td, sdt, edt, 2, table_id=t2.id, hold_minutes=10)
        # Another user cannot reserve held table
        with pytest.raises(ReservationError) as exc:
            create_reservation(rest, c2.id, td, sdt, edt, 2, allocation_method="SPECIFIC", table_id=t2.id)
        assert exc.value.status_code == 409

        # Hold owner confirms using hold_token
        res = create_reservation(rest, c1.id, td, sdt, edt, 2, hold_token=hold.hold_token)
        assert res.status == "CONFIRMED"

        # Valid transitions: CONFIRMED -> CHECKED_IN -> COMPLETED
        transition_reservation_status(res, "CHECKED_IN")
        assert res.status == "CHECKED_IN"
        transition_reservation_status(res, "COMPLETED")
        assert res.status == "COMPLETED"

        # Invalid transition: COMPLETED -> CANCELLED rejected
        with pytest.raises(ReservationError):
            transition_reservation_status(res, "CANCELLED")


def test_reservation_qr_access_control(app, client):
    with app.app_context():
        rest, _ = _setup_approved_restaurant()
        c1 = register_customer("Gina", "gina@example.com", "Pass1234!")
        register_customer("Hank", "hank@example.com", "Pass1234!")
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        td, sdt, edt = parse_booking_window(rest, tomorrow, "19:00")
        res = create_reservation(rest, c1.id, td, sdt, edt, 2)
        res_id = res.id

    client.post("/auth/login", data={"email": "gina@example.com", "password": "Pass1234!"})
    ok = client.get(f"/reservations/{res_id}/qr")
    assert ok.status_code == 200
    assert ok.mimetype == "image/png"

    client.post("/auth/logout")
    client.post("/auth/login", data={"email": "hank@example.com", "password": "Pass1234!"})
    blocked = client.get(f"/reservations/{res_id}/qr")
    assert blocked.status_code == 403
