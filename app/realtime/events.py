from flask_login import current_user
from flask_socketio import emit, join_room, leave_room

from app.extensions import socketio
from app.models.restaurant import Restaurant
from app.models.user import RoleName


@socketio.on("join_restaurant_public")
def handle_join_public(data):
    """Allow anyone to subscribe to anonymized table availability updates for one restaurant."""
    restaurant_id = (data or {}).get("restaurant_id")
    if not isinstance(restaurant_id, int):
        return
    join_room(f"restaurant_public_{restaurant_id}")
    emit("joined_room", {"room": f"restaurant_public_{restaurant_id}"})


@socketio.on("leave_restaurant_public")
def handle_leave_public(data):
    restaurant_id = (data or {}).get("restaurant_id")
    if isinstance(restaurant_id, int):
        leave_room(f"restaurant_public_{restaurant_id}")


@socketio.on("join_restaurant_admin")
def handle_join_admin(data):
    """Only allow the verified owner (or Super Admin) to join private restaurant room."""
    if not current_user.is_authenticated:
        emit("error", {"message": "Authentication required."})
        return
    restaurant_id = (data or {}).get("restaurant_id")
    if not isinstance(restaurant_id, int):
        return

    if current_user.has_role(RoleName.SUPER_ADMIN):
        join_room(f"restaurant_admin_{restaurant_id}")
        emit("joined_room", {"room": f"restaurant_admin_{restaurant_id}"})
        return

    if current_user.has_role(RoleName.RESTAURANT_OWNER):
        owned = Restaurant.query.filter_by(id=restaurant_id, owner_id=current_user.id).first()
        if owned:
            join_room(f"restaurant_admin_{restaurant_id}")
            emit("joined_room", {"room": f"restaurant_admin_{restaurant_id}"})
            return

    emit("error", {"message": "Unauthorized room access."})
