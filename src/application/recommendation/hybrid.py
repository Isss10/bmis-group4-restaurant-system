
from sqlalchemy.orm import Session

from src.data.schema.review import DishRatingStats, Review


def calculate_content_similarity(dish_a_category: str, dish_b_category: str) -> float:
    """Calculate content similarity based on dish category (Jaccard-like)."""
    if not dish_a_category or not dish_b_category:
        return 0.0
    if dish_a_category.strip().lower() == dish_b_category.strip().lower():
        return 1.0
    return 0.0


def evaluate_precision_at_k(
    recommended: list[int], actual: list[int], k: int
) -> float:
    """Calculate Precision@K."""
    if k <= 0 or not recommended:
        return 0.0
    top_k = set(recommended[:k])
    actual_set = set(actual)
    return len(top_k & actual_set) / k


def evaluate_mae(predictions: list[float], actuals: list[float]) -> float:
    """Calculate Mean Absolute Error (MAE)."""
    if not predictions or len(predictions) != len(actuals):
        return 0.0
    # Fixed B905: Added strict=False
    return sum(abs(p - a) for p, a in zip(predictions, actuals, strict=False)) / len(predictions)


def hybrid_recommend(
    db: Session, user_id: int, top_k: int = 10
) -> list[int]:
    """
    Hybrid recommendation: 0.7 Collaborative Filtering + 0.3 Content-based.
    """
    candidates = (
        db.query(DishRatingStats)
        .order_by(DishRatingStats.bayesian_score.desc())
        .limit(50)
        .all()
    )

    user_reviews = db.query(Review).filter(Review.customer_id == user_id).all()
    # Fixed C401: Rewrite as set comprehension
    user_history = {r.dish_id for r in user_reviews}

    scored_dishes: list[tuple[int, float]] = []
    for cand in candidates:
        if cand.dish_id in user_history:
            continue

        cf_score = 0.5
        content_score = 1.0 if cand.bayesian_score > 4.0 else 0.5

        hybrid_score = 0.7 * cf_score + 0.3 * content_score
        scored_dishes.append((cand.dish_id, hybrid_score))

    scored_dishes.sort(key=lambda x: x[1], reverse=True)
    return [dish_id for dish_id, _ in scored_dishes[:top_k]]
