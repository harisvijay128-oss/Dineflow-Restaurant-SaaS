from datetime import datetime, timezone
from decimal import Decimal

from flask import abort, flash, g, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.blueprints.reviews import reviews_bp
from app.extensions import db
from app.ml.recommender import recommend_popular_dishes, recommend_restaurants
from app.ml.sentiment import analyze_sentiment
from app.models.restaurant import Restaurant
from app.models.review import Review
from app.models.user import RoleName
from app.services.tenant_service import get_scoped_or_404, role_required, tenant_required


def _refresh_restaurant_rating(restaurant_id: int) -> None:
    stats = (
        db.session.query(db.func.count(Review.id), db.func.avg(Review.rating))
        .filter_by(restaurant_id=restaurant_id, moderation_status="VISIBLE")
        .first()
    )
    rest = db.session.get(Restaurant, restaurant_id)
    if rest:
        rest.total_reviews = int(stats[0] or 0)
        rest.avg_rating = Decimal(str(round(float(stats[1] or 0), 2)))


@reviews_bp.route("/r/<slug>/reviews", methods=["POST"])
@login_required
def submit_review(slug: str):
    restaurant = Restaurant.query.filter_by(slug=slug, approval_status="APPROVED").first()
    if not restaurant:
        abort(404)

    rating = request.form.get("rating", type=int)
    comment = (request.form.get("comment") or "").strip()
    if not rating or rating < 1 or rating > 5:
        flash("Please choose a rating between 1 and 5 stars.", "error")
        return redirect(url_for("main.restaurant_detail", slug=slug))

    sentiment = analyze_sentiment(comment)
    review = Review(
        restaurant_id=restaurant.id,
        customer_id=current_user.id,
        rating=rating,
        comment=comment or None,
        sentiment_label=sentiment["label"],
        sentiment_score=Decimal(str(sentiment["score"])),
        moderation_status="VISIBLE",
    )
    db.session.add(review)
    db.session.flush()
    _refresh_restaurant_rating(restaurant.id)
    db.session.commit()
    flash(f"Thank you for your review! (Detected sentiment: {sentiment['label']})", "success")
    return redirect(url_for("main.restaurant_detail", slug=slug))


@reviews_bp.route("/owner/reviews")
@role_required(RoleName.RESTAURANT_OWNER)
@tenant_required(require_approved=False)
def owner_reviews():
    rest = g.current_restaurant
    items = (
        Review.query.filter_by(restaurant_id=rest.id)
        .order_by(Review.created_at.desc())
        .all()
    )
    sentiment_counts = {"POSITIVE": 0, "NEUTRAL": 0, "NEGATIVE": 0}
    for r in items:
        if r.sentiment_label in sentiment_counts:
            sentiment_counts[r.sentiment_label] += 1
    return render_template(
        "restaurant/reviews.html",
        restaurant=rest,
        reviews=items,
        sentiment_counts=sentiment_counts,
    )


@reviews_bp.route("/owner/reviews/<int:review_id>/reply", methods=["POST"])
@role_required(RoleName.RESTAURANT_OWNER)
@tenant_required(require_approved=False)
def owner_reply(review_id: int):
    review = get_scoped_or_404(Review, review_id, g.current_restaurant.id)
    reply = (request.form.get("owner_reply") or "").strip()
    if not reply:
        flash("Reply cannot be empty.", "error")
        return redirect(url_for("reviews.owner_reviews"))
    review.owner_reply = reply
    review.owner_replied_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.session.commit()
    flash("Reply posted.", "success")
    return redirect(url_for("reviews.owner_reviews"))


@reviews_bp.route("/api/recommendations/restaurants")
def api_recommend_restaurants():
    uid = current_user.id if current_user.is_authenticated else None
    recs = recommend_restaurants(user_id=uid, limit=6)
    return jsonify(
        [
            {
                "id": item["restaurant"].id,
                "name": item["restaurant"].name,
                "slug": item["restaurant"].slug,
                "city": item["restaurant"].city,
                "avg_rating": float(item["restaurant"].avg_rating or 0),
                "score": item["score"],
                "strategy": item["strategy"],
            }
            for item in recs
        ]
    )


@reviews_bp.route("/api/recommendations/dishes")
def api_recommend_dishes():
    dishes = recommend_popular_dishes(limit=6)
    return jsonify(
        [
            {
                "id": d.id,
                "name": d.name,
                "price": float(d.effective_price),
                "veg_type": d.veg_type,
                "restaurant_id": d.restaurant_id,
            }
            for d in dishes
        ]
    )
