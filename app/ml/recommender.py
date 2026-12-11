"""Hybrid Restaurant & Dish Recommendation Engine.

Combines:
1. Content-Based Filtering (TF-IDF cosine similarity over cuisines, descriptions, city)
2. Collaborative Filtering (implicit order + explicit rating affinity)
3. Cold-Start Fallback (Bayesian-weighted rating & popularity score)
"""
from collections import Counter

from app.models.menu import MenuItem
from app.models.order import Order
from app.models.restaurant import Restaurant
from app.models.review import Review


def _restaurant_text(r: Restaurant) -> str:
    cuisines = " ".join(r.cuisine_tags) if isinstance(r.cuisine_tags, list) else ""
    return f"{r.name} {cuisines} {r.description or ''} {r.city}".strip().lower()


def _popularity_score(r: Restaurant) -> float:
    rating = float(r.avg_rating or 0)
    reviews = int(r.total_reviews or 0)
    # Bayesian smoothing toward 3.5 with prior weight 5
    return ((reviews * rating) + (5 * 3.5)) / (reviews + 5)


def recommend_restaurants(user_id: int | None = None, limit: int = 6) -> list[dict]:
    approved = Restaurant.query.filter_by(approval_status="APPROVED").all()
    if not approved:
        return []

    if not user_id:
        ranked = sorted(approved, key=_popularity_score, reverse=True)[:limit]
        return [
            {
                "restaurant": r,
                "score": round(_popularity_score(r), 3),
                "strategy": "POPULAR_COLD_START",
            }
            for r in ranked
        ]

    # Gather user interaction history
    past_orders = Order.query.filter_by(customer_id=user_id).all()
    past_reviews = Review.query.filter_by(customer_id=user_id).all()
    ordered_rest_ids = [o.restaurant_id for o in past_orders]
    high_rated_ids = [rv.restaurant_id for rv in past_reviews if rv.rating >= 4]
    interacted = Counter(ordered_rest_ids + high_rated_ids)

    if not interacted:
        ranked = sorted(approved, key=_popularity_score, reverse=True)[:limit]
        return [
            {
                "restaurant": r,
                "score": round(_popularity_score(r), 3),
                "strategy": "POPULAR_COLD_START",
            }
            for r in ranked
        ]

    # Content-based TF-IDF similarity vs liked/ordered restaurants
    corpus = [_restaurant_text(r) for r in approved]
    id_to_idx = {r.id: idx for idx, r in enumerate(approved)}

    content_scores = [0.0] * len(approved)
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
        from sklearn.metrics.pairwise import cosine_similarity

        vec = TfidfVectorizer(stop_words="english")
        matrix = vec.fit_transform(corpus)
        sim_matrix = cosine_similarity(matrix)

        for rid, weight in interacted.items():
            if rid in id_to_idx:
                src_idx = id_to_idx[rid]
                for target_idx in range(len(approved)):
                    content_scores[target_idx] += float(sim_matrix[src_idx][target_idx]) * weight
    except Exception:
        pass

    # Collaborative boost: restaurants frequented by other users who ordered from the same places
    peer_counts = Counter()
    if ordered_rest_ids:
        peer_orders = (
            Order.query.filter(
                Order.restaurant_id.in_(set(ordered_rest_ids)),
                Order.customer_id.isnot(None),
                Order.customer_id != user_id,
            )
            .with_entities(Order.customer_id)
            .distinct()
            .all()
        )
        peer_ids = [row[0] for row in peer_orders]
        if peer_ids:
            for row in (
                Order.query.filter(Order.customer_id.in_(peer_ids))
                .with_entities(Order.restaurant_id)
                .all()
            ):
                peer_counts[row[0]] += 1

    max_content = max(content_scores) if content_scores and max(content_scores) > 0 else 1.0
    max_collab = max(peer_counts.values()) if peer_counts else 1.0

    results = []
    for idx, r in enumerate(approved):
        c_norm = content_scores[idx] / max_content
        cf_norm = peer_counts.get(r.id, 0) / max_collab
        pop_norm = _popularity_score(r) / 5.0
        hybrid = 0.5 * c_norm + 0.3 * cf_norm + 0.2 * pop_norm
        results.append(
            {
                "restaurant": r,
                "score": round(hybrid, 3),
                "strategy": "HYBRID" if peer_counts else "CONTENT_BASED",
            }
        )

    results.sort(key=lambda x: x["score"], reverse=True)
    return results[:limit]


def recommend_popular_dishes(limit: int = 6) -> list[MenuItem]:
    return (
        MenuItem.query.filter_by(is_available=True)
        .join(Restaurant, Restaurant.id == MenuItem.restaurant_id)
        .filter(Restaurant.approval_status == "APPROVED")
        .order_by(MenuItem.is_featured.desc(), MenuItem.avg_rating.desc())
        .limit(limit)
        .all()
    )
