from app.extensions import db
from app.models.user import utcnow


class Payment(db.Model):
    __tablename__ = "payments"

    id = db.Column(db.Integer, primary_key=True)
    restaurant_id = db.Column(
        db.Integer, db.ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    customer_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    order_id = db.Column(db.Integer, db.ForeignKey("orders.id"), nullable=True)
    reservation_id = db.Column(db.Integer, db.ForeignKey("reservations.id"), nullable=True)

    provider = db.Column(db.String(30), default="RAZORPAY", nullable=False)
    provider_order_id = db.Column(db.String(100), unique=True, nullable=False, index=True)
    provider_payment_id = db.Column(db.String(100), unique=True, nullable=True)
    provider_signature = db.Column(db.String(255), nullable=True)

    amount = db.Column(db.Numeric(10, 2), nullable=False)
    currency = db.Column(db.String(3), default="INR", nullable=False)
    status = db.Column(
        db.Enum(
            "CREATED", "AUTHORIZED", "CAPTURED", "FAILED", "REFUNDED", name="payment_status_enum"
        ),
        default="CREATED",
        nullable=False,
    )
    idempotency_key = db.Column(db.String(80), unique=True, nullable=True)
    failure_reason = db.Column(db.Text, nullable=True)
    paid_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)


class WebhookEvent(db.Model):
    __tablename__ = "webhook_events"

    id = db.Column(db.Integer, primary_key=True)
    provider = db.Column(db.String(30), nullable=False)
    event_id = db.Column(db.String(120), unique=True, nullable=False, index=True)
    event_type = db.Column(db.String(80), nullable=False)
    payload_json = db.Column(db.JSON, nullable=True)
    processed = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
