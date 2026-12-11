from app.extensions import db
from app.models.user import utcnow


class Restaurant(db.Model):
    __tablename__ = "restaurants"

    id = db.Column(db.Integer, primary_key=True)
    owner_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    name = db.Column(db.String(160), nullable=False)
    slug = db.Column(db.String(180), unique=True, nullable=False, index=True)
    description = db.Column(db.Text, nullable=True)
    address = db.Column(db.String(255), nullable=False)
    city = db.Column(db.String(100), nullable=False, index=True)
    state = db.Column(db.String(100), nullable=True)
    postal_code = db.Column(db.String(20), nullable=True)
    phone = db.Column(db.String(25), nullable=False)
    email = db.Column(db.String(180), nullable=True)
    cuisine_tags = db.Column(db.JSON, nullable=True)
    latitude = db.Column(db.Numeric(9, 6), nullable=True)
    longitude = db.Column(db.Numeric(9, 6), nullable=True)

    approval_status = db.Column(
        db.Enum("PENDING", "APPROVED", "REJECTED", "SUSPENDED", name="approval_status_enum"),
        default="PENDING",
        nullable=False,
    )

    # Reservation & Billing Config
    auto_confirm_reservations = db.Column(db.Boolean, default=True, nullable=False)
    default_reservation_duration_min = db.Column(db.Integer, default=90, nullable=False)
    buffer_time_min = db.Column(db.Integer, default=15, nullable=False)
    advance_booking_days = db.Column(db.Integer, default=30, nullable=False)
    min_guests = db.Column(db.Integer, default=1, nullable=False)
    max_guests = db.Column(db.Integer, default=12, nullable=False)
    cancellation_cutoff_min = db.Column(db.Integer, default=60, nullable=False)
    reservation_fee = db.Column(db.Numeric(10, 2), default=0, nullable=False)
    tax_percent = db.Column(db.Numeric(5, 2), default=5.00, nullable=False)
    delivery_fee = db.Column(db.Numeric(10, 2), default=0, nullable=False)

    supports_delivery = db.Column(db.Boolean, default=True, nullable=False)
    supports_takeaway = db.Column(db.Boolean, default=True, nullable=False)
    supports_dine_in = db.Column(db.Boolean, default=True, nullable=False)

    avg_rating = db.Column(db.Numeric(3, 2), default=0, nullable=False)
    total_reviews = db.Column(db.Integer, default=0, nullable=False)

    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    owner = db.relationship("User", back_populates="owned_restaurants")
    images = db.relationship(
        "RestaurantImage", back_populates="restaurant", cascade="all, delete-orphan"
    )
    operating_hours = db.relationship(
        "RestaurantOperatingHours", back_populates="restaurant", cascade="all, delete-orphan"
    )
    special_closures = db.relationship(
        "RestaurantSpecialClosure", back_populates="restaurant", cascade="all, delete-orphan"
    )
    staff_members = db.relationship(
        "RestaurantStaff", back_populates="restaurant", cascade="all, delete-orphan"
    )

    __table_args__ = (
        db.Index("ix_restaurants_approval_city", "approval_status", "city"),
    )

    def __repr__(self) -> str:
        return f"<Restaurant {self.name} ({self.approval_status})>"


class RestaurantStaff(db.Model):
    __tablename__ = "restaurant_staff"

    id = db.Column(db.Integer, primary_key=True)
    restaurant_id = db.Column(
        db.Integer, db.ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    staff_role = db.Column(
        db.Enum("RECEPTION", "KITCHEN", name="staff_role_enum"), nullable=False
    )
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    restaurant = db.relationship("Restaurant", back_populates="staff_members")
    user = db.relationship("User", back_populates="staff_assignment")


class RestaurantImage(db.Model):
    __tablename__ = "restaurant_images"

    id = db.Column(db.Integer, primary_key=True)
    restaurant_id = db.Column(
        db.Integer, db.ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    image_url = db.Column(db.String(500), nullable=False)
    public_id = db.Column(db.String(200), nullable=True)
    is_cover = db.Column(db.Boolean, default=False, nullable=False)
    sort_order = db.Column(db.Integer, default=0, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)

    restaurant = db.relationship("Restaurant", back_populates="images")


class RestaurantOperatingHours(db.Model):
    __tablename__ = "restaurant_operating_hours"

    id = db.Column(db.Integer, primary_key=True)
    restaurant_id = db.Column(
        db.Integer, db.ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False
    )
    day_of_week = db.Column(db.SmallInteger, nullable=False)  # 0=Mon .. 6=Sun
    open_time = db.Column(db.Time, nullable=False)
    close_time = db.Column(db.Time, nullable=False)
    is_closed = db.Column(db.Boolean, default=False, nullable=False)

    restaurant = db.relationship("Restaurant", back_populates="operating_hours")

    __table_args__ = (
        db.UniqueConstraint("restaurant_id", "day_of_week", name="uq_restaurant_day"),
    )


class RestaurantSpecialClosure(db.Model):
    __tablename__ = "restaurant_special_closures"

    id = db.Column(db.Integer, primary_key=True)
    restaurant_id = db.Column(
        db.Integer, db.ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False
    )
    date = db.Column(db.Date, nullable=False)
    is_closed = db.Column(db.Boolean, default=True, nullable=False)
    special_open_time = db.Column(db.Time, nullable=True)
    special_close_time = db.Column(db.Time, nullable=True)
    reason = db.Column(db.String(200), nullable=True)

    restaurant = db.relationship("Restaurant", back_populates="special_closures")

    __table_args__ = (
        db.UniqueConstraint("restaurant_id", "date", name="uq_restaurant_special_date"),
    )
