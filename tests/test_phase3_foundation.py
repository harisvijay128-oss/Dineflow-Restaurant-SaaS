from app.models.restaurant import Restaurant
from app.models.table import DiningTable
from app.models.user import RoleName, User
from app.services.auth_service import register_customer, register_owner
from app.services.tenant_service import get_scoped_or_404
from werkzeug.exceptions import NotFound
import pytest


def test_health_endpoint(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.get_json()["status"] == "ok"


def test_home_page_renders(client):
    res = client.get("/")
    assert res.status_code == 200
    assert b"DineFlow" in res.data


def test_customer_register_and_login(app, client):
    with app.app_context():
        user = register_customer("Test Diner", "diner@example.com", "StrongPass1!")
        assert user.has_role(RoleName.CUSTOMER)

    res = client.post(
        "/auth/login",
        data={"email": "diner@example.com", "password": "StrongPass1!"},
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert b"Welcome back" in res.data


def test_invalid_login_rejected(app, client):
    with app.app_context():
        register_customer("Test Diner", "diner2@example.com", "StrongPass1!")

    res = client.post(
        "/auth/login",
        data={"email": "diner2@example.com", "password": "WrongPassword!"},
    )
    assert res.status_code == 401
    assert b"Invalid email or password" in res.data


def test_owner_registration_creates_pending_restaurant(app):
    with app.app_context():
        owner, rest = register_owner(
            full_name="Owner One",
            email="owner1@example.com",
            password="StrongPass1!",
            phone="+919999900001",
            restaurant_name="Bistro One",
            city="Chennai",
            address="12 Main Street",
        )
        assert owner.has_role(RoleName.RESTAURANT_OWNER)
        assert rest.approval_status == "PENDING"
        assert rest.owner_id == owner.id


def test_tenant_scoping_blocks_cross_restaurant_access(app):
    with app.app_context():
        from app.extensions import db

        _, rest_a = register_owner(
            "Owner A", "a@example.com", "StrongPass1!", "+919000000001", "Rest A", "Chennai", "Addr A"
        )
        _, rest_b = register_owner(
            "Owner B", "b@example.com", "StrongPass1!", "+919000000002", "Rest B", "Chennai", "Addr B"
        )
        table_b = DiningTable(
            restaurant_id=rest_b.id, table_number="T1", capacity=4, qr_token="rest-b-t1"
        )
        db.session.add(table_b)
        db.session.commit()

        # Owner A querying Owner B's table via tenant-scoped helper MUST raise 404
        with pytest.raises(NotFound):
            get_scoped_or_404(DiningTable, table_b.id, rest_a.id)

        # Owner B querying their own table succeeds
        found = get_scoped_or_404(DiningTable, table_b.id, rest_b.id)
        assert found.id == table_b.id
