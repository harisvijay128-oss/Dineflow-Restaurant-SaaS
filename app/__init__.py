import os
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, render_template

from app.config import CONFIG_MAP
from app.extensions import csrf, db, limiter, login_manager, migrate, socketio

load_dotenv()


def create_app(config_name: str | None = None) -> Flask:
    if config_name is None:
        config_name = os.getenv("FLASK_ENV", "development")

    app = Flask(__name__)
    config_cls = CONFIG_MAP.get(config_name, CONFIG_MAP["development"])
    app.config.from_object(config_cls)

    Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)

    # Initialize extensions
    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    csrf.init_app(app)
    socketio.init_app(app, cors_allowed_origins="*")
    limiter.init_app(app)

    # Register models for migrations and login loader
    from app import models  # noqa: F401
    from app.models.user import User

    @login_manager.user_loader
    def load_user(user_id: str):
        try:
            return db.session.get(User, int(user_id))
        except (TypeError, ValueError):
            return None

    # Register blueprints
    from app.blueprints.admin import admin_bp
    from app.blueprints.analytics import analytics_bp
    from app.blueprints.auth import auth_bp
    from app.blueprints.customers import customers_bp
    from app.blueprints.main import main_bp
    from app.blueprints.menu import menu_bp
    from app.blueprints.orders import orders_bp
    from app.blueprints.payments import payments_bp
    from app.blueprints.reservations import reservations_bp
    from app.blueprints.restaurant import restaurant_bp
    from app.blueprints.reviews import reviews_bp
    from app.blueprints.tables import tables_bp
    from app.realtime import events as realtime_events  # noqa: F401

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp, url_prefix="/auth")
    app.register_blueprint(admin_bp, url_prefix="/admin")
    app.register_blueprint(restaurant_bp, url_prefix="/owner")
    app.register_blueprint(menu_bp, url_prefix="/owner/menu")
    app.register_blueprint(tables_bp, url_prefix="/owner/tables")
    app.register_blueprint(reservations_bp)
    app.register_blueprint(orders_bp)
    app.register_blueprint(payments_bp, url_prefix="/api/payments")
    app.register_blueprint(reviews_bp)
    app.register_blueprint(analytics_bp)
    app.register_blueprint(customers_bp)

    @app.context_processor
    def inject_unread_notifications():
        from flask_login import current_user
        from app.models.review import Notification

        if current_user.is_authenticated:
            count = Notification.query.filter_by(user_id=current_user.id, is_read=False).count()
            return {"unread_notifications_count": count}
        return {"unread_notifications_count": 0}

    # Register error handlers
    _register_error_handlers(app)

    return app


def _register_error_handlers(app: Flask) -> None:
    @app.errorhandler(403)
    def forbidden(error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def internal_error(error):
        db.session.rollback()
        return render_template("errors/500.html"), 500
