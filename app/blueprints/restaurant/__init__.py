from flask import Blueprint

restaurant_bp = Blueprint("restaurant", __name__)

from app.blueprints.restaurant import routes  # noqa: E402, F401
