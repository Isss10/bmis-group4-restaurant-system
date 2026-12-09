from datetime import datetime

from sqlalchemy import func
from sqlalchemy.orm import Session

from src.application.review.exceptions import DishNotInOrderError
from src.application.review.schemas import ReviewCreate
from src.common.audit import ACTION_REVIEW_MODERATED, record_audit
from src.data.models import Order, OrderItem
from src.data.schema.review import DishRatingStats, Review, ReviewModeration

M_PARAMETER = 15.0


def update_dish_bayesian_stats(db: Session, dish_id: int) -> None:
    stats = (
        db.query(func.count(Review.id), func.avg(Review.rating))
        .join(ReviewModeration, ReviewModeration.review_id == Review.id)
        .filter(Review.dish_id == dish_id, ReviewModeration.status == "approved")
        .first()
    )
    review_count = stats[0] or 0
    avg_rating = float(stats[1] or 0.0)

    global_avg = (
        db.query(func.avg(Review.rating))
        .join(ReviewModeration, ReviewModeration.review_id == Review.id)
        .filter(ReviewModeration.status == "approved")
        .scalar()
    )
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
    # FR-REV-01 Validation: Order must be valid and COMPLETED.
    valid_order = (
        db.query(Order)
        .join(OrderItem, Order.id == OrderItem.order_id)
        .filter(
            Order.id == payload.order_id,
            Order.user_id == str(payload.customer_id),
            Order.status == "COMPLETED",
            OrderItem.dish_id == payload.dish_id,
        )
        .first()
    )

    if not valid_order:
        raise DishNotInOrderError("Dish not found, order not completed, or invalid identity.")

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

    update_dish_bayesian_stats(db, payload.dish_id)
    return new_review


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
    actor_role: str | None = None,
    request_id: str | None = None,
) -> ReviewModeration | None:
    moderation = db.query(ReviewModeration).filter(ReviewModeration.review_id == review_id).first()

    if moderation:
        old_status = moderation.status
        old_reason = moderation.reason

        moderation.status = status
        moderation.moderated_by = staff_id
        moderation.moderated_at = func.now()
        moderation.reason = reason

        record_audit(
            db,
            action=ACTION_REVIEW_MODERATED,
            entity_type="ReviewModeration",
            entity_id=str(review_id),
            actor_id=str(staff_id),
            actor_role=str(actor_role) if actor_role else None,
            before={"status": old_status, "reason": old_reason},
            after={"status": status, "reason": reason},
            details={"reason": reason},
            request_id=request_id,
        )

        db.commit()
        db.refresh(moderation)

        review = db.query(Review).filter(Review.id == review_id).first()
        if review:
            update_dish_bayesian_stats(db, review.dish_id)

    return moderation
