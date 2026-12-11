from flask import Blueprint

reservations_bp = Blueprint("reservations", __name__)

from app.blueprints.reservations import routes  # noqa: E402, F401
