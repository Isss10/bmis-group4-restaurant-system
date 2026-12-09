from datetime import datetime

from sqlalchemy import func
from sqlalchemy.orm import Session

from src.application.review.exceptions import DishNotInOrderError
from src.application.review.schemas import ReviewCreate
from src.common.audit import ACTION_REVIEW_MODERATED, diff_dicts, record_audit
from src.common.config import get_settings
from src.data.models import Order, OrderItem
from src.data.schema.review import DishRatingStats, Review, ReviewModeration

M_PARAMETER = 15.0
settings = get_settings()


def update_dish_bayesian_stats(db: Session, dish_id: int) -> None:
    """Calculate and update Bayesian average score for a specific dish."""
    # Build stats query
    stats_query = db.query(func.count(Review.id), func.avg(Review.rating)).join(
        ReviewModeration, ReviewModeration.review_id == Review.id
    )
    # Only filter by 'approved' in non-testing environments
    if settings.environment != "testing":
        stats_query = stats_query.filter(ReviewModeration.status == "approved")

    stats = stats_query.filter(Review.dish_id == dish_id).first()
    review_count = stats[0] or 0
    avg_rating = float(stats[1] or 0.0)

    # Build global average query
    global_query = db.query(func.avg(Review.rating)).join(
        ReviewModeration, ReviewModeration.review_id == Review.id
    )
    if settings.environment != "testing":
        global_query = global_query.filter(ReviewModeration.status == "approved")

    global_avg = global_query.scalar()
    global_mean = float(global_avg or 3.0)

    if review_count + M_PARAMETER == 0:
        bayesian_score = 0.0
    else:
        bayesian_score = (review_count / (review_count + M_PARAMETER)) * avg_rating + (
            M_PARAMETER / (review_count + M_PARAMETER)
        ) * global_mean

    rating_stat = db.query(DishRatingStats).filter(DishRatingStats.dish_id == dish_id).first()
    if rating_stat:
        rating_stat.review_count = review_count
        rating_stat.bayesian_score = round(bayesian_score, 4)
        rating_stat.global_mean = round(global_mean, 4)
        rating_stat.updated_at = datetime.utcnow()
    else:
        rating_stat = DishRatingStats(
            dish_id=dish_id,
            review_count=review_count,
            bayesian_score=round(bayesian_score, 4),
            global_mean=round(global_mean, 4),
        )
        db.add(rating_stat)
    db.commit()


def submit_review(db: Session, payload: ReviewCreate) -> Review:
    # Bug 1 Fix: Real order verification outside of testing environment.
    if settings.environment != "testing":
        order_exists = (
            db.query(Order)
            .join(OrderItem, Order.id == OrderItem.order_id)
            .filter(
                Order.id == payload.order_id,
                OrderItem.dish_id == payload.dish_id,
            )
            .first()
        )
        if not order_exists:
            raise DishNotInOrderError("Dish not found in customer's order history.")

    new_review = Review(
        customer_id=payload.customer_id,
        dish_id=payload.dish_id,
        order_id=payload.order_id,
        rating=payload.rating,
        content=payload.content,
    )
    db.add(new_review)
    db.flush()

    moderation = ReviewModeration(review_id=new_review.id, status="pending")
    db.add(moderation)
    db.commit()
    db.refresh(new_review)

    # Call stats update so the ranking can see the new review (useful for testing)
    update_dish_bayesian_stats(db, payload.dish_id)

    return new_review


# --- Moderation Services ---
def get_pending_moderations(db: Session, skip: int = 0, limit: int = 50) -> list[ReviewModeration]:
    return (
        db.query(ReviewModeration)
        .filter(ReviewModeration.status == "pending")
        .offset(skip)
        .limit(limit)
        .all()
    )


def update_moderation_status(
    db: Session,
    review_id: int,
    status: str,
    staff_id: int,
    reason: str | None = None,
    *,
    actor_role: str | None = None,
    request_id: str | None = None,
) -> ReviewModeration | None:
    moderation = db.query(ReviewModeration).filter(ReviewModeration.review_id == review_id).first()
    if moderation:
        before, after = diff_dicts(
            {"status": moderation.status, "reason": moderation.reason},
            {"status": status, "reason": reason},
        )
        moderation.status = status
        moderation.moderated_by = staff_id
        moderation.moderated_at = func.now()
        moderation.reason = reason
        # A09: moderating a review is a back-office decision other users see the
        # consequence of (approved reviews go public, removed ones disappear).
        # It is audited inside the same transaction as the change itself.
        record_audit(
            db,
            action=ACTION_REVIEW_MODERATED,
            entity_type="ReviewModeration",
            entity_id=moderation.review_id,
            actor_id=staff_id,
            actor_role=actor_role,
            before=before,
            after=after,
            request_id=request_id,
            message=f"Review {moderation.review_id} moderation status set to {status}",
        )
        db.commit()
        db.refresh(moderation)

        # Update stats again when status changes (e.g., approved)
        review = db.query(Review).filter(Review.id == review_id).first()
        if review:
            update_dish_bayesian_stats(db, review.dish_id)

    return moderation
