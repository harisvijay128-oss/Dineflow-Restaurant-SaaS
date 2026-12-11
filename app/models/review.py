from app.extensions import db
from app.models.user import utcnow


class Review(db.Model):
    __tablename__ = "reviews"

    id = db.Column(db.Integer, primary_key=True)
    restaurant_id = db.Column(
        db.Integer, db.ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False
    )
    customer_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    order_id = db.Column(db.Integer, db.ForeignKey("orders.id"), nullable=True)
    reservation_id = db.Column(db.Integer, db.ForeignKey("reservations.id"), nullable=True)
    menu_item_id = db.Column(db.Integer, db.ForeignKey("menu_items.id"), nullable=True)

    rating = db.Column(db.SmallInteger, nullable=False)
    comment = db.Column(db.Text, nullable=True)
    sentiment_label = db.Column(
        db.Enum("POSITIVE", "NEUTRAL", "NEGATIVE", name="sentiment_label_enum"), nullable=True
    )
    sentiment_score = db.Column(db.Numeric(4, 3), nullable=True)

    owner_reply = db.Column(db.Text, nullable=True)
    owner_replied_at = db.Column(db.DateTime, nullable=True)

    is_reported = db.Column(db.Boolean, default=False, nullable=False)
    moderation_status = db.Column(
        db.Enum("VISIBLE", "HIDDEN", "FLAGGED", name="moderation_status_enum"),
        default="VISIBLE",
        nullable=False,
    )
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    __table_args__ = (
        db.Index("ix_reviews_rest_mod_created", "restaurant_id", "moderation_status", "created_at"),
        db.CheckConstraint("rating >= 1 AND rating <= 5", name="ck_reviews_rating_range"),
    )


class Notification(db.Model):
    __tablename__ = "notifications"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    restaurant_id = db.Column(
        db.Integer, db.ForeignKey("restaurants.id", ondelete="SET NULL"), nullable=True
    )
    title = db.Column(db.String(140), nullable=False)
    message = db.Column(db.Text, nullable=False)
    notification_type = db.Column(db.String(50), nullable=False)
    reference_url = db.Column(db.String(255), nullable=True)
    is_read = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    __table_args__ = (
        db.Index("ix_notifications_user_read_created", "user_id", "is_read", "created_at"),
    )
