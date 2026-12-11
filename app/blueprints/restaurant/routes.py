from datetime import time

from flask import flash, g, redirect, render_template, request, url_for
from flask_login import current_user

from app.blueprints.restaurant import restaurant_bp
from app.extensions import db
from app.forms.restaurant_forms import RestaurantProfileForm
from app.models.menu import FoodCategory, MenuItem
from app.models.restaurant import RestaurantImage, RestaurantOperatingHours
from app.models.table import DiningTable
from app.models.user import RoleName
from app.services.auth_service import log_audit
from app.services.tenant_service import role_required, tenant_required

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


@restaurant_bp.route("/")
@role_required(RoleName.RESTAURANT_OWNER)
@tenant_required(require_approved=False)
def dashboard():
    rest = g.current_restaurant
    stats = {
        "categories": FoodCategory.query.filter_by(restaurant_id=rest.id).count(),
        "menu_items": MenuItem.query.filter_by(restaurant_id=rest.id).count(),
        "tables": DiningTable.query.filter_by(restaurant_id=rest.id, is_active=True).count(),
        "seats": db.session.query(db.func.coalesce(db.func.sum(DiningTable.capacity), 0))
        .filter_by(restaurant_id=rest.id, is_active=True)
        .scalar(),
    }
    return render_template("restaurant/dashboard.html", restaurant=rest, stats=stats)


@restaurant_bp.route("/profile", methods=["GET", "POST"])
@role_required(RoleName.RESTAURANT_OWNER)
@tenant_required(require_approved=False)
def profile():
    rest = g.current_restaurant
    form = RestaurantProfileForm(obj=rest)
    if request.method == "GET" and rest.cuisine_tags:
        form.cuisine_tags.data = ", ".join(rest.cuisine_tags)

    if form.validate_on_submit():
        rest.name = form.name.data.strip()
        rest.description = form.description.data
        rest.address = form.address.data.strip()
        rest.city = form.city.data.strip()
        rest.state = form.state.data
        rest.postal_code = form.postal_code.data
        rest.phone = form.phone.data.strip()
        rest.cuisine_tags = [
            tag.strip() for tag in (form.cuisine_tags.data or "").split(",") if tag.strip()
        ]
        rest.latitude = form.latitude.data
        rest.longitude = form.longitude.data
        rest.auto_confirm_reservations = form.auto_confirm_reservations.data
        rest.default_reservation_duration_min = form.default_reservation_duration_min.data
        rest.buffer_time_min = form.buffer_time_min.data
        rest.min_guests = form.min_guests.data
        rest.max_guests = form.max_guests.data
        rest.tax_percent = form.tax_percent.data
        rest.delivery_fee = form.delivery_fee.data
        rest.supports_dine_in = form.supports_dine_in.data
        rest.supports_takeaway = form.supports_takeaway.data
        rest.supports_delivery = form.supports_delivery.data

        cover_file = request.files.get("cover_image")
        if cover_file and cover_file.filename:
            from app.services.storage_service import StorageError, save_image

            try:
                img_url, pub_id = save_image(cover_file, subfolder="restaurants")
                RestaurantImage.query.filter_by(restaurant_id=rest.id, is_cover=True).update(
                    {"is_cover": False}
                )
                db.session.add(
                    RestaurantImage(
                        restaurant_id=rest.id,
                        image_url=img_url,
                        public_id=pub_id,
                        is_cover=True,
                    )
                )
            except StorageError as exc:
                flash(str(exc), "error")
                return redirect(url_for("restaurant.profile"))

        log_audit(
            "RESTAURANT_PROFILE_UPDATED",
            user_id=current_user.id,
            restaurant_id=rest.id,
            entity_type="Restaurant",
            entity_id=rest.id,
        )
        db.session.commit()
        flash("Restaurant profile and settings saved.", "success")
        return redirect(url_for("restaurant.profile"))

    return render_template("restaurant/profile.html", restaurant=rest, form=form)


@restaurant_bp.route("/hours", methods=["GET", "POST"])
@role_required(RoleName.RESTAURANT_OWNER)
@tenant_required(require_approved=False)
def hours():
    rest = g.current_restaurant
    if request.method == "POST":
        for day_idx in range(7):
            is_closed = request.form.get(f"closed_{day_idx}") == "on"
            open_raw = request.form.get(f"open_{day_idx}", "11:00")
            close_raw = request.form.get(f"close_{day_idx}", "23:00")
            open_t = time.fromisoformat(open_raw)
            close_t = time.fromisoformat(close_raw)

            row = RestaurantOperatingHours.query.filter_by(
                restaurant_id=rest.id, day_of_week=day_idx
            ).first()
            if not row:
                row = RestaurantOperatingHours(
                    restaurant_id=rest.id,
                    day_of_week=day_idx,
                    open_time=open_t,
                    close_time=close_t,
                    is_closed=is_closed,
                )
                db.session.add(row)
            else:
                row.open_time = open_t
                row.close_time = close_t
                row.is_closed = is_closed

        db.session.commit()
        flash("Operating hours updated.", "success")
        return redirect(url_for("restaurant.hours"))

    existing = {
        h.day_of_week: h
        for h in RestaurantOperatingHours.query.filter_by(restaurant_id=rest.id).all()
    }
    return render_template("restaurant/hours.html", restaurant=rest, days=DAYS, existing=existing)
