from flask import request

from app.extensions import db
from app.models.restaurant import Restaurant
from app.models.user import AuditLog, CustomerProfile, Role, RoleName, User


def ensure_roles() -> dict[str, Role]:
    """Ensure all standard DineFlow roles exist in the database."""
    descriptions = {
        RoleName.SUPER_ADMIN: "Platform administrator with full system control",
        RoleName.RESTAURANT_OWNER: "Owner managing their isolated restaurant workspace",
        RoleName.CUSTOMER: "Customer discovering, reserving, and ordering food",
        RoleName.RECEPTION_STAFF: "Front-desk staff handling check-ins and table status",
        RoleName.KITCHEN_STAFF: "Kitchen staff managing incoming order preparation",
    }
    roles = {}
    for name in RoleName.ALL:
        role = Role.query.filter_by(name=name).first()
        if not role:
            role = Role(name=name, description=descriptions[name])
            db.session.add(role)
        roles[name] = role
    db.session.commit()
    return roles


def log_audit(
    action: str,
    user_id: int | None = None,
    restaurant_id: int | None = None,
    entity_type: str | None = None,
    entity_id: str | int | None = None,
    metadata: dict | None = None,
) -> None:
    ip = None
    try:
        ip = request.headers.get("X-Forwarded-For", request.remote_addr)
    except RuntimeError:
        pass
    entry = AuditLog(
        user_id=user_id,
        restaurant_id=restaurant_id,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        metadata_json=metadata,
        ip_address=ip,
    )
    db.session.add(entry)


def register_customer(full_name: str, email: str, password: str, phone: str | None = None) -> User:
    roles = ensure_roles()
    user = User(
        role_id=roles[RoleName.CUSTOMER].id,
        full_name=full_name.strip(),
        email=email.strip().lower(),
        phone=phone.strip() if phone else None,
        is_active=True,
    )
    user.set_password(password)
    db.session.add(user)
    db.session.flush()
    db.session.add(CustomerProfile(user_id=user.id))
    log_audit("CUSTOMER_REGISTERED", user_id=user.id, entity_type="User", entity_id=user.id)
    db.session.commit()
    return user


def register_owner(
    full_name: str,
    email: str,
    password: str,
    phone: str,
    restaurant_name: str,
    city: str,
    address: str,
) -> tuple[User, Restaurant]:
    import re
    import secrets

    roles = ensure_roles()
    user = User(
        role_id=roles[RoleName.RESTAURANT_OWNER].id,
        full_name=full_name.strip(),
        email=email.strip().lower(),
        phone=phone.strip(),
        is_active=True,
    )
    user.set_password(password)
    db.session.add(user)
    db.session.flush()

    base_slug = re.sub(r"[^a-z0-9]+", "-", restaurant_name.lower()).strip("-") or "restaurant"
    slug = f"{base_slug}-{secrets.token_hex(3)}"

    restaurant = Restaurant(
        owner_id=user.id,
        name=restaurant_name.strip(),
        slug=slug,
        address=address.strip(),
        city=city.strip(),
        phone=phone.strip(),
        email=email.strip().lower(),
        approval_status="PENDING",
    )
    db.session.add(restaurant)
    db.session.flush()
    log_audit(
        "OWNER_RESTAURANT_REGISTERED",
        user_id=user.id,
        restaurant_id=restaurant.id,
        entity_type="Restaurant",
        entity_id=restaurant.id,
    )
    db.session.commit()
    return user, restaurant
