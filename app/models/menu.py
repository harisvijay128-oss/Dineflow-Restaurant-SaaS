from app.extensions import db
from app.models.user import utcnow


class FoodCategory(db.Model):
    __tablename__ = "food_categories"

    id = db.Column(db.Integer, primary_key=True)
    restaurant_id = db.Column(
        db.Integer, db.ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.String(255), nullable=True)
    sort_order = db.Column(db.Integer, default=0, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    items = db.relationship("MenuItem", back_populates="category", lazy="dynamic")

    __table_args__ = (
        db.UniqueConstraint("restaurant_id", "name", name="uq_category_restaurant_name"),
    )


class MenuItem(db.Model):
    __tablename__ = "menu_items"

    id = db.Column(db.Integer, primary_key=True)
    restaurant_id = db.Column(
        db.Integer, db.ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False
    )
    category_id = db.Column(
        db.Integer, db.ForeignKey("food_categories.id", ondelete="CASCADE"), nullable=False
    )
    name = db.Column(db.String(140), nullable=False)
    description = db.Column(db.Text, nullable=True)
    price = db.Column(db.Numeric(10, 2), nullable=False)
    discount_price = db.Column(db.Numeric(10, 2), nullable=True)
    veg_type = db.Column(
        db.Enum("VEG", "NON_VEG", "EGG", "VEGAN", name="veg_type_enum"),
        default="VEG",
        nullable=False,
    )
    cuisine = db.Column(db.String(80), nullable=True)
    prep_time_min = db.Column(db.Integer, default=15, nullable=False)
    image_url = db.Column(db.String(500), nullable=True)
    image_public_id = db.Column(db.String(200), nullable=True)
    is_available = db.Column(db.Boolean, default=True, nullable=False)
    is_featured = db.Column(db.Boolean, default=False, nullable=False)
    avg_rating = db.Column(db.Numeric(3, 2), default=0, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    category = db.relationship("FoodCategory", back_populates="items")

    __table_args__ = (
        db.Index("ix_menu_items_rest_cat_avail", "restaurant_id", "category_id", "is_available"),
    )

    @property
    def effective_price(self):
        return self.discount_price if self.discount_price is not None else self.price
