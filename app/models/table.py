from app.extensions import db
from app.models.user import utcnow


class TableSection(db.Model):
    __tablename__ = "table_sections"

    id = db.Column(db.Integer, primary_key=True)
    restaurant_id = db.Column(
        db.Integer, db.ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name = db.Column(db.String(80), nullable=False)
    description = db.Column(db.String(200), nullable=True)
    sort_order = db.Column(db.Integer, default=0, nullable=False)

    tables = db.relationship("DiningTable", back_populates="section", lazy="dynamic")

    __table_args__ = (
        db.UniqueConstraint("restaurant_id", "name", name="uq_section_restaurant_name"),
    )


class DiningTable(db.Model):
    __tablename__ = "dining_tables"

    id = db.Column(db.Integer, primary_key=True)
    restaurant_id = db.Column(
        db.Integer, db.ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    section_id = db.Column(
        db.Integer, db.ForeignKey("table_sections.id", ondelete="SET NULL"), nullable=True
    )
    table_number = db.Column(db.String(25), nullable=False)
    capacity = db.Column(db.Integer, nullable=False)
    table_type = db.Column(
        db.Enum("STANDARD", "BOOTH", "WINDOW", "OUTDOOR", "PRIVATE", name="table_type_enum"),
        default="STANDARD",
        nullable=False,
    )
    operational_status = db.Column(
        db.Enum("AVAILABLE", "OCCUPIED", "CLEANING", "INACTIVE", name="table_op_status_enum"),
        default="AVAILABLE",
        nullable=False,
    )
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    pos_x = db.Column(db.Integer, default=0, nullable=False)
    pos_y = db.Column(db.Integer, default=0, nullable=False)
    qr_token = db.Column(db.String(64), unique=True, nullable=False, index=True)
    created_at = db.Column(db.DateTime, default=utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    section = db.relationship("TableSection", back_populates="tables")

    __table_args__ = (
        db.UniqueConstraint("restaurant_id", "table_number", name="uq_restaurant_table_number"),
        db.CheckConstraint("capacity > 0", name="ck_dining_tables_capacity_positive"),
    )
