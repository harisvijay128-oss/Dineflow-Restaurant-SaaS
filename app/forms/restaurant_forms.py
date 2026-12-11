from flask_wtf import FlaskForm
from wtforms import (
    BooleanField,
    DecimalField,
    IntegerField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import DataRequired, Length, NumberRange, Optional


class RestaurantProfileForm(FlaskForm):
    name = StringField("Restaurant Name", validators=[DataRequired(), Length(max=160)])
    description = TextAreaField("Description", validators=[Optional(), Length(max=1000)])
    address = StringField("Street Address", validators=[DataRequired(), Length(max=255)])
    city = StringField("City", validators=[DataRequired(), Length(max=100)])
    state = StringField("State", validators=[Optional(), Length(max=100)])
    postal_code = StringField("Postal Code", validators=[Optional(), Length(max=20)])
    phone = StringField("Contact Phone", validators=[DataRequired(), Length(max=25)])
    cuisine_tags = StringField(
        "Cuisines (comma separated)", validators=[Optional(), Length(max=300)]
    )
    latitude = DecimalField("Latitude", places=6, validators=[Optional()])
    longitude = DecimalField("Longitude", places=6, validators=[Optional()])

    # Reservation rules
    auto_confirm_reservations = BooleanField("Auto-confirm table reservations")
    default_reservation_duration_min = IntegerField(
        "Dining Duration (min)", validators=[DataRequired(), NumberRange(min=30, max=240)]
    )
    buffer_time_min = IntegerField(
        "Buffer Between Bookings (min)", validators=[DataRequired(), NumberRange(min=0, max=60)]
    )
    min_guests = IntegerField("Min Guests", validators=[DataRequired(), NumberRange(min=1, max=20)])
    max_guests = IntegerField("Max Guests", validators=[DataRequired(), NumberRange(min=1, max=50)])
    tax_percent = DecimalField(
        "Tax (%)", places=2, validators=[DataRequired(), NumberRange(min=0, max=40)]
    )
    delivery_fee = DecimalField(
        "Delivery Fee", places=2, validators=[DataRequired(), NumberRange(min=0, max=500)]
    )
    supports_dine_in = BooleanField("Dine-in ordering")
    supports_takeaway = BooleanField("Takeaway ordering")
    supports_delivery = BooleanField("Delivery ordering")
    submit = SubmitField("Save Profile & Settings")
