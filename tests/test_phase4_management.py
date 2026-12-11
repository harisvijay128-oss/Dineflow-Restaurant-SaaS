from app.extensions import db
from app.models.menu import FoodCategory, MenuItem
from app.models.restaurant import Restaurant
from app.models.table import DiningTable
from app.models.user import RoleName, User
from app.services.auth_service import ensure_roles, register_owner


def _create_admin():
    roles = ensure_roles()
    admin = User(
        role_id=roles[RoleName.SUPER_ADMIN].id,
        full_name="Super Admin",
        email="superadmin@example.com",
        is_active=True,
        is_verified=True,
    )
    admin.set_password("AdminPass1!")
    db.session.add(admin)
    db.session.commit()
    return admin


def _login(client, email, password):
    return client.post(
        "/auth/login",
        data={"email": email, "password": password},
        follow_redirects=False,
    )


def test_admin_can_approve_pending_restaurant(app, client):
    with app.app_context():
        _create_admin()
        _, rest = register_owner(
            "Owner X", "ox@example.com", "OwnerPass1!", "+919111111111", "Olive Cafe", "Chennai", "10 Street"
        )
        rest_id = rest.id

    _login(client, "superadmin@example.com", "AdminPass1!")
    res = client.post(
        f"/admin/restaurants/{rest_id}/status",
        data={"status": "APPROVED"},
        follow_redirects=True,
    )
    assert res.status_code == 200
    with app.app_context():
        assert db.session.get(Restaurant, rest_id).approval_status == "APPROVED"


def test_owner_cannot_access_admin_dashboard(app, client):
    with app.app_context():
        register_owner(
            "Owner Y", "oy@example.com", "OwnerPass1!", "+919222222222", "Mint Hub", "Chennai", "20 Street"
        )
    _login(client, "oy@example.com", "OwnerPass1!")
    res = client.get("/admin/")
    assert res.status_code == 403


def test_owner_menu_and_table_crud_with_qr_and_isolation(app, client):
    with app.app_context():
        register_owner(
            "Owner A", "oa@example.com", "OwnerPass1!", "+919333333333", "Rest A", "Chennai", "Addr A"
        )
        register_owner(
            "Owner B", "ob@example.com", "OwnerPass1!", "+919444444444", "Rest B", "Chennai", "Addr B"
        )

    # Owner A creates category, menu item, and table
    _login(client, "oa@example.com", "OwnerPass1!")
    client.post("/owner/menu/categories", data={"name": "Starters"})
    with app.app_context():
        cat = FoodCategory.query.filter_by(name="Starters").first()
        cat_id = cat.id

    client.post(
        "/owner/menu/items",
        data={"name": "Crispy Paneer", "category_id": cat_id, "price": "240.00", "veg_type": "VEG"},
    )
    client.post(
        "/owner/tables/create",
        data={"table_number": "T1", "capacity": 4, "table_type": "WINDOW"},
    )

    with app.app_context():
        item_a = MenuItem.query.filter_by(name="Crispy Paneer").first()
        table_a = DiningTable.query.filter_by(table_number="T1").first()
        assert item_a is not None
        assert table_a is not None
        item_a_id, table_a_id = item_a.id, table_a.id

    # QR code returns PNG
    qr_res = client.get(f"/owner/tables/{table_a_id}/qr")
    assert qr_res.status_code == 200
    assert qr_res.mimetype == "image/png"

    # Switch to Owner B — MUST get 404 when attempting to modify Owner A's dish or table
    client.post("/auth/logout")
    _login(client, "ob@example.com", "OwnerPass1!")
    assert client.post(f"/owner/menu/items/{item_a_id}/edit", data={"name": "Hack", "price": "10"}).status_code == 404
    assert client.post(f"/owner/menu/items/{item_a_id}/toggle").status_code == 404
    assert client.post(f"/owner/menu/items/{item_a_id}/delete").status_code == 404
    assert client.get(f"/owner/tables/{table_a_id}/qr").status_code == 404
    assert (
        client.post(f"/owner/tables/{table_a_id}/status", data={"status": "OCCUPIED"}).status_code
        == 404
    )


def test_owner_can_edit_menu_price_and_discount(app, client):
    with app.app_context():
        register_owner(
            "Owner P", "op@example.com", "OwnerPass1!", "+919555511111", "Price Rest", "Chennai", "Addr P"
        )

    _login(client, "op@example.com", "OwnerPass1!")
    client.post("/owner/menu/categories", data={"name": "Mains"})
    with app.app_context():
        cat_id = FoodCategory.query.filter_by(name="Mains").first().id

    client.post("/owner/menu/items", data={"name": "Dosa", "category_id": cat_id, "price": "200.00"})
    with app.app_context():
        item_id = MenuItem.query.filter_by(name="Dosa").first().id

    # Edit price with 20% discount -> 250 -> 200
    client.post(
        f"/owner/menu/items/{item_id}/edit",
        data={"name": "Ghee Roast Dosa", "price": "250.00", "discount_percent": "20"},
    )
    with app.app_context():
        item = db.session.get(MenuItem, item_id)
        assert item.name == "Ghee Roast Dosa"
        assert float(item.price) == 250.0
        assert float(item.discount_price) == 200.0

    # Invalid offer price (>= regular price) must not overwrite
    client.post(
        f"/owner/menu/items/{item_id}/edit",
        data={"name": "Ghee Roast Dosa", "price": "250.00", "discount_price": "300.00"},
    )
    with app.app_context():
        item = db.session.get(MenuItem, item_id)
        assert float(item.discount_price) == 200.0
