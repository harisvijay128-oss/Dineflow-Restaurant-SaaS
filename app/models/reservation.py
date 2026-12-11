from app.extensions import db
from app.models.user import utcnow


class Reservation(db.Model):
    __tablename__ = "reservations"

    id = db.Column(db.Integer, primary_key=True)
    reservation_code = db.Column(db.String(32), unique=True, nullable=False, index=True)
    restaurant_id = db.Column(
        db.Integer, db.ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False
    )
    customer_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    booking_date = db.Column(db.Date, nullable=False)
    start_time = db.Column(db.DateTime, nullable=False)
    end_time = db.Column(db.DateTime, nullable=False)
    guest_count = db.Column(db.Integer, nullable=False)
    allocation_method = db.Column(
        db.Enum("SPECIFIC", "AUTO", name="allocation_method_enum"),
        default="AUTO",
        nullable=False,
    )
    status = db.Column(
        db.Enum(
            "PENDING",
            "CONFIRMED",
            "REJECTED",
            "CANCELLED",
            "CHECKED_IN",
            "COMPLETED",
            "NO_SHOW",
            "EXPIRED",
            name="reservation_status_enum",
        ),
        default="PENDING",
        nullable=False,
    )
    payment_status = db.Column(
        db.Enum(
            "NOT_REQUIRED",
            "PENDING",
            "PAID",
            "FAILED",
            "REFUNDED",
            name="reservation_payment_status_enum",
        ),
        default="NOT_REQUIRED",
        nullable=False,
    )
    reservation_fee = db.Column(db.Numeric(10, 2), default=0, nullable=False)
    special_requests = db.Column(db.Text, nullable=True)
    qr_token = db.Column(db.String(64), unique=True, nullable=False, index=True)
    checked_in_at = db.Column(db.DateTime, nullable=True)
    cancelled_at = db.Column(db.DateTime, nullable=True)
    cancellation_reason = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    tables = db.relationship(
        "ReservationTable", back_populates="reservation", cascade="all, delete-orphan"
    )

    __table_args__ = (
        db.Index("ix_res_rest_time_status", "restaurant_id", "start_time", "end_time", "status"),
        db.Index("ix_res_customer_time", "customer_id", "start_time"),
    )


class ReservationTable(db.Model):
    __tablename__ = "reservation_tables"

    id = db.Column(db.Integer, primary_key=True)
    reservation_id = db.Column(
        db.Integer, db.ForeignKey("reservations.id", ondelete="CASCADE"), nullable=False
    )
    table_id = db.Column(
        db.Integer, db.ForeignKey("dining_tables.id", ondelete="CASCADE"), nullable=False
    )
    restaurant_id = db.Column(
        db.Integer, db.ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False
    )

    reservation = db.relationship("Reservation", back_populates="tables")
    table = db.relationship("DiningTable")

    __table_args__ = (
        db.UniqueConstraint("reservation_id", "table_id", name="uq_res_table"),
        db.Index("ix_res_tables_table_res", "table_id", "reservation_id"),
    )


class BookingHold(db.Model):
    __tablename__ = "booking_holds"

    id = db.Column(db.Integer, primary_key=True)
    hold_token = db.Column(db.String(64), unique=True, nullable=False, index=True)
    restaurant_id = db.Column(
        db.Integer, db.ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False
    )
    table_id = db.Column(
        db.Integer, db.ForeignKey("dining_tables.id", ondelete="CASCADE"), nullable=False
    )
    customer_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    start_time = db.Column(db.DateTime, nullable=False)
    end_time = db.Column(db.DateTime, nullable=False)
    guest_count = db.Column(db.Integer, nullable=False)
    expires_at = db.Column(db.DateTime, nullable=False)
    is_consumed = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    __table_args__ = (
        db.Index("ix_holds_table_window", "table_id", "start_time", "end_time", "expires_at"),
    )
