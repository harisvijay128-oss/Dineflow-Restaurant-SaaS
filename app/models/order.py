from app.extensions import db
from app.models.user import utcnow


class Order(db.Model):
    __tablename__ = "orders"

    id = db.Column(db.Integer, primary_key=True)
    order_code = db.Column(db.String(32), unique=True, nullable=False, index=True)
    restaurant_id = db.Column(
        db.Integer, db.ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False
    )
    customer_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    table_id = db.Column(db.Integer, db.ForeignKey("dining_tables.id"), nullable=True)
    reservation_id = db.Column(db.Integer, db.ForeignKey("reservations.id"), nullable=True)

    order_type = db.Column(
        db.Enum("DINE_IN", "TAKEAWAY", "DELIVERY", name="order_type_enum"), nullable=False
    )
    status = db.Column(
        db.Enum(
            "PLACED",
            "CONFIRMED",
            "PREPARING",
            "READY",
            "OUT_FOR_DELIVERY",
            "COMPLETED",
            "CANCELLED",
            name="order_status_enum",
        ),
        default="PLACED",
        nullable=False,
    )
    payment_status = db.Column(
        db.Enum("PENDING", "PAID", "FAILED", "REFUNDED", name="order_payment_status_enum"),
        default="PENDING",
        nullable=False,
    )

    subtotal = db.Column(db.Numeric(10, 2), nullable=False)
    discount_amount = db.Column(db.Numeric(10, 2), default=0, nullable=False)
    tax_amount = db.Column(db.Numeric(10, 2), default=0, nullable=False)
    delivery_fee = db.Column(db.Numeric(10, 2), default=0, nullable=False)
    total_amount = db.Column(db.Numeric(10, 2), nullable=False)

    delivery_address = db.Column(db.Text, nullable=True)
    customer_notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    items = db.relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")

    __table_args__ = (
        db.Index("ix_orders_rest_status_created", "restaurant_id", "status", "created_at"),
        db.Index("ix_orders_customer_created", "customer_id", "created_at"),
    )


class OrderItem(db.Model):
    __tablename__ = "order_items"

    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(
        db.Integer, db.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    menu_item_id = db.Column(db.Integer, db.ForeignKey("menu_items.id"), nullable=False)
    item_name_snapshot = db.Column(db.String(140), nullable=False)
    unit_price_snapshot = db.Column(db.Numeric(10, 2), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    line_total = db.Column(db.Numeric(10, 2), nullable=False)
    item_notes = db.Column(db.String(255), nullable=True)

    order = db.relationship("Order", back_populates="items")
