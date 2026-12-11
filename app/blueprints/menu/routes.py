from decimal import Decimal, InvalidOperation

from flask import flash, g, redirect, render_template, request, url_for

from app.blueprints.menu import menu_bp
from app.extensions import db
from app.models.menu import FoodCategory, MenuItem
from app.models.user import RoleName
from app.services.tenant_service import get_scoped_or_404, role_required, tenant_required


@menu_bp.route("/")
@role_required(RoleName.RESTAURANT_OWNER)
@tenant_required(require_approved=False)
def index():
    rest = g.current_restaurant
    categories = (
        FoodCategory.query.filter_by(restaurant_id=rest.id)
        .order_by(FoodCategory.sort_order.asc(), FoodCategory.name.asc())
        .all()
    )
    items = (
        MenuItem.query.filter_by(restaurant_id=rest.id)
        .order_by(MenuItem.category_id.asc(), MenuItem.name.asc())
        .all()
    )
    return render_template(
        "restaurant/menu.html", restaurant=rest, categories=categories, items=items
    )


@menu_bp.route("/categories", methods=["POST"])
@role_required(RoleName.RESTAURANT_OWNER)
@tenant_required(require_approved=False)
def create_category():
    rest = g.current_restaurant
    name = (request.form.get("name") or "").strip()
    if not name:
        flash("Category name is required.", "error")
        return redirect(url_for("menu.index"))

    exists = FoodCategory.query.filter_by(restaurant_id=rest.id, name=name).first()
    if exists:
        flash(f"Category '{name}' already exists.", "warning")
        return redirect(url_for("menu.index"))

    db.session.add(
        FoodCategory(
            restaurant_id=rest.id,
            name=name,
            description=(request.form.get("description") or "").strip() or None,
        )
    )
    db.session.commit()
    flash(f"Category '{name}' added.", "success")
    return redirect(url_for("menu.index"))


@menu_bp.route("/items", methods=["POST"])
@role_required(RoleName.RESTAURANT_OWNER)
@tenant_required(require_approved=False)
def create_item():
    rest = g.current_restaurant
    name = (request.form.get("name") or "").strip()
    category_id = request.form.get("category_id", type=int)
    if not name or not category_id:
        flash("Item name and category are required.", "error")
        return redirect(url_for("menu.index"))

    category = get_scoped_or_404(FoodCategory, category_id, rest.id)
    try:
        price = Decimal(request.form.get("price", "0"))
        if price <= 0:
            raise InvalidOperation
    except InvalidOperation:
        flash("Please provide a valid positive price.", "error")
        return redirect(url_for("menu.index"))

    discount_raw = (request.form.get("discount_price") or "").strip()
    discount_price = None
    if discount_raw:
        try:
            d_val = Decimal(discount_raw)
            if 0 < d_val < price:
                discount_price = d_val
        except InvalidOperation:
            pass

    veg_type = (request.form.get("veg_type") or "VEG").upper()
    if veg_type not in {"VEG", "NON_VEG", "EGG", "VEGAN"}:
        veg_type = "VEG"

    image_url = None
    image_public_id = None
    uploaded_file = request.files.get("image")
    if uploaded_file and uploaded_file.filename:
        from app.services.storage_service import StorageError, save_image

        try:
            image_url, image_public_id = save_image(uploaded_file, subfolder="menu")
        except StorageError as exc:
            flash(str(exc), "error")
            return redirect(url_for("menu.index"))

    item = MenuItem(
        restaurant_id=rest.id,
        category_id=category.id,
        name=name,
        description=(request.form.get("description") or "").strip() or None,
        price=price,
        discount_price=discount_price,
        veg_type=veg_type,
        cuisine=(request.form.get("cuisine") or "").strip() or None,
        prep_time_min=request.form.get("prep_time_min", type=int) or 15,
        image_url=image_url,
        image_public_id=image_public_id,
        is_featured=request.form.get("is_featured") == "on",
        is_available=True,
    )
    db.session.add(item)
    db.session.commit()
    flash(f"Dish '{name}' added to {category.name}.", "success")
    return redirect(url_for("menu.index"))


@menu_bp.route("/items/<int:item_id>/edit", methods=["POST"])
@role_required(RoleName.RESTAURANT_OWNER)
@tenant_required(require_approved=False)
def edit_item(item_id: int):
    item = get_scoped_or_404(MenuItem, item_id, g.current_restaurant.id)

    name = (request.form.get("name") or "").strip()
    if name:
        item.name = name

    try:
        price = Decimal(request.form.get("price", ""))
        if price <= 0:
            raise InvalidOperation
    except InvalidOperation:
        flash("Please provide a valid positive price.", "error")
        return redirect(url_for("menu.index"))

    discount_raw = (request.form.get("discount_price") or "").strip()
    discount_pct_raw = (request.form.get("discount_percent") or "").strip()
    discount_price = None

    if discount_raw:
        try:
            d_val = Decimal(discount_raw)
            if d_val <= 0 or d_val >= price:
                flash("Offer price must be greater than 0 and less than the regular price.", "error")
                return redirect(url_for("menu.index"))
            discount_price = d_val.quantize(Decimal("0.01"))
        except InvalidOperation:
            flash("Invalid offer price format.", "error")
            return redirect(url_for("menu.index"))
    elif discount_pct_raw:
        try:
            pct = Decimal(discount_pct_raw)
            if pct <= 0 or pct >= 95:
                flash("Discount % must be between 1 and 94.", "error")
                return redirect(url_for("menu.index"))
            discount_price = (price * (Decimal("1") - pct / Decimal("100"))).quantize(Decimal("0.01"))
        except InvalidOperation:
            flash("Invalid discount percentage.", "error")
            return redirect(url_for("menu.index"))

    item.price = price.quantize(Decimal("0.01"))
    item.discount_price = discount_price
    db.session.commit()
    flash(f"Updated pricing for '{item.name}'.", "success")
    return redirect(url_for("menu.index"))


@menu_bp.route("/items/<int:item_id>/toggle", methods=["POST"])
@role_required(RoleName.RESTAURANT_OWNER)
@tenant_required(require_approved=False)
def toggle_item(item_id: int):
    item = get_scoped_or_404(MenuItem, item_id, g.current_restaurant.id)
    item.is_available = not item.is_available
    db.session.commit()
    flash(
        f"'{item.name}' marked {'available' if item.is_available else 'unavailable'}.",
        "info",
    )
    return redirect(url_for("menu.index"))


@menu_bp.route("/items/<int:item_id>/delete", methods=["POST"])
@role_required(RoleName.RESTAURANT_OWNER)
@tenant_required(require_approved=False)
def delete_item(item_id: int):
    item = get_scoped_or_404(MenuItem, item_id, g.current_restaurant.id)
    name = item.name
    db.session.delete(item)
    db.session.commit()
    flash(f"'{name}' deleted.", "info")
    return redirect(url_for("menu.index"))
