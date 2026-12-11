from flask import abort, jsonify, render_template, request

from app.blueprints.main import main_bp
from app.models.menu import FoodCategory, MenuItem
from app.models.restaurant import Restaurant, RestaurantOperatingHours
from app.models.review import Review


@main_bp.route("/")
def index():
    featured_restaurants = (
        Restaurant.query.filter_by(approval_status="APPROVED")
        .order_by(Restaurant.avg_rating.desc())
        .limit(6)
        .all()
    )
    return render_template("public/home.html", featured_restaurants=featured_restaurants)


@main_bp.route("/restaurants")
def restaurants():
    q = (request.args.get("q") or "").strip()
    city = (request.args.get("city") or "").strip()
    query = Restaurant.query.filter_by(approval_status="APPROVED")
    if q:
        like = f"%{q}%"
        query = query.filter(db_or_name_desc(like))
    if city:
        query = query.filter(Restaurant.city.ilike(f"%{city}%"))
    items = query.order_by(Restaurant.avg_rating.desc()).all()
    return render_template("public/restaurants.html", restaurants=items, q=q, city=city)


def db_or_name_desc(like_pattern: str):
    from sqlalchemy import or_

    return or_(
        Restaurant.name.ilike(like_pattern),
        Restaurant.description.ilike(like_pattern),
        Restaurant.city.ilike(like_pattern),
    )


@main_bp.route("/r/<slug>")
def restaurant_detail(slug: str):
    restaurant = Restaurant.query.filter_by(slug=slug, approval_status="APPROVED").first()
    if not restaurant:
        abort(404)
    categories = (
        FoodCategory.query.filter_by(restaurant_id=restaurant.id, is_active=True)
        .order_by(FoodCategory.sort_order.asc(), FoodCategory.name.asc())
        .all()
    )
    items = (
        MenuItem.query.filter_by(restaurant_id=restaurant.id, is_available=True)
        .order_by(MenuItem.category_id.asc(), MenuItem.name.asc())
        .all()
    )
    hours = (
        RestaurantOperatingHours.query.filter_by(restaurant_id=restaurant.id)
        .order_by(RestaurantOperatingHours.day_of_week.asc())
        .all()
    )
    reviews = (
        Review.query.filter_by(restaurant_id=restaurant.id, moderation_status="VISIBLE")
        .order_by(Review.created_at.desc())
        .limit(10)
        .all()
    )
    return render_template(
        "public/restaurant_detail.html",
        restaurant=restaurant,
        categories=categories,
        items=items,
        hours=hours,
        reviews=reviews,
    )


@main_bp.route("/health")
def health():
    return jsonify({"status": "ok", "service": "DineFlow"}), 200
