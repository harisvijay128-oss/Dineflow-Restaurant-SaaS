from functools import wraps

from flask import abort, g
from flask_login import current_user, login_required

from app.extensions import db
from app.models.restaurant import Restaurant
from app.models.user import RoleName


def role_required(*allowed_roles: str):
    """Enforce role-based access control on a route."""

    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def wrapped(*args, **kwargs):
            if not current_user.is_active:
                abort(403)
            if not current_user.has_role(*allowed_roles):
                abort(403)
            return view_func(*args, **kwargs)

        return wrapped

    return decorator


def resolve_user_restaurant() -> Restaurant | None:
    """Resolve the restaurant bound to the authenticated owner or staff member."""
    if not current_user.is_authenticated:
        return None
    if current_user.has_role(RoleName.RESTAURANT_OWNER):
        return Restaurant.query.filter_by(owner_id=current_user.id).first()
    if current_user.has_role(RoleName.RECEPTION_STAFF, RoleName.KITCHEN_STAFF):
        if current_user.staff_assignment and current_user.staff_assignment.is_active:
            return current_user.staff_assignment.restaurant
    return None


def tenant_required(require_approved: bool = False):
    """Bind g.current_restaurant strictly from the authenticated user's DB record."""

    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def wrapped(*args, **kwargs):
            if not current_user.is_active:
                abort(403)
            restaurant = resolve_user_restaurant()
            if not restaurant:
                abort(403)
            if require_approved and restaurant.approval_status != "APPROVED":
                abort(403)
            g.current_restaurant = restaurant
            return view_func(*args, **kwargs)

        return wrapped

    return decorator


def get_scoped_or_404(model, record_id: int, restaurant_id: int):
    """Fetch a tenant-owned record strictly scoped to restaurant_id."""
    record = db.session.query(model).filter_by(id=record_id, restaurant_id=restaurant_id).first()
    if not record:
        abort(404)
    return record
