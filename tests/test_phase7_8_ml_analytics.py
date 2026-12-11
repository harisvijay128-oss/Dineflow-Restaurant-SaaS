from decimal import Decimal

from app.extensions import db
from app.ml.recommender import recommend_restaurants
from app.ml.sentiment import analyze_sentiment
from app.models.menu import FoodCategory, MenuItem
from app.models.restaurant import Restaurant
from app.services.auth_service import register_customer, register_owner
from app.services.order_service import create_order


def test_sentiment_analysis_handles_pos_neg_and_negation():
    pos = analyze_sentiment("Amazing fresh food and friendly service!")
    neg = analyze_sentiment("Food was cold and terrible, very slow.")
    negated = analyze_sentiment("The dish was not good at all.")
    assert pos["label"] == "POSITIVE"
    assert neg["label"] == "NEGATIVE"
    assert negated["label"] == "NEGATIVE"


def test_hybrid_recommender_cold_start_and_content_similarity(app):
    with app.app_context():
        _, r1 = register_owner(
            "O1", "o1@example.com", "Pass1234!", "+919777700001", "Coastal Grill", "Chennai", "1 St"
        )
        _, r2 = register_owner(
            "O2", "o2@example.com", "Pass1234!", "+919777700002", "Malabar Coast", "Chennai", "2 St"
        )
        r1.approval_status = "APPROVED"
        r1.cuisine_tags = ["Coastal", "Seafood"]
        r1.avg_rating = Decimal("4.60")
        r1.total_reviews = 10

        r2.approval_status = "APPROVED"
        r2.cuisine_tags = ["Coastal", "Kerala", "Seafood"]
        r2.avg_rating = Decimal("4.40")
        r2.total_reviews = 5
        db.session.flush()

        cat = FoodCategory(restaurant_id=r1.id, name="Seafood")
        db.session.add(cat)
        db.session.flush()
        dish = MenuItem(restaurant_id=r1.id, category_id=cat.id, name="Fish Curry", price=Decimal("320.00"))
        db.session.add(dish)
        db.session.commit()

        # Cold-start user
        cold_recs = recommend_restaurants(user_id=None, limit=5)
        assert len(cold_recs) == 2
        assert cold_recs[0]["strategy"] == "POPULAR_COLD_START"

        # User with order history gets CONTENT_BASED / HYBRID
        cust = register_customer("Rec User", "rec@example.com", "Pass1234!")
        create_order(r1, [{"menu_item_id": dish.id, "quantity": 1}], "TAKEAWAY", customer_id=cust.id)

        recs = recommend_restaurants(user_id=cust.id, limit=5)
        assert len(recs) == 2
        assert recs[0]["strategy"] in {"CONTENT_BASED", "HYBRID"}


def test_review_submission_updates_rating_and_owner_analytics_scoped(app, client):
    with app.app_context():
        _, rest = register_owner(
            "Owner A", "ana@example.com", "Pass1234!", "+919888800001", "Analytics Rest", "Chennai", "1 St"
        )
        rest.approval_status = "APPROVED"
        slug = rest.slug
        rest_id = rest.id
        register_customer("Reviewer", "rev@example.com", "Pass1234!")
        db.session.commit()

    # Customer submits a positive review
    client.post("/auth/login", data={"email": "rev@example.com", "password": "Pass1234!"})
    res = client.post(
        f"/r/{slug}/reviews",
        data={"rating": 5, "comment": "Delicious crispy dosa and clean ambiance!"},
        follow_redirects=True,
    )
    assert res.status_code == 200
    with app.app_context():
        r = db.session.get(Restaurant, rest_id)
        assert r.total_reviews == 1
        assert float(r.avg_rating) == 5.0

    # Owner checks analytics JSON API
    client.post("/auth/logout")
    client.post("/auth/login", data={"email": "ana@example.com", "password": "Pass1234!"})
    api_res = client.get("/api/owner/analytics/summary")
    assert api_res.status_code == 200
    data = api_res.get_json()
    assert data["sentiment"].get("POSITIVE") == 1
