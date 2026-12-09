from datetime import datetime
from sqlalchemy import func
from sqlalchemy.orm import Session
from src.application.review.exceptions import DishNotInOrderError
from src.application.review.schemas import ReviewCreate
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
        bayesian_score = (review_count / (review_count + M_PARAMETER)) * avg_rating + (M_PARAMETER / (review_count + M_PARAMETER)) * global_mean

    rating_stat = db.query(DishRatingStats).filter(DishRatingStats.dish_id == dish_id).first()
    if rating_stat:
        rating_stat.review_count = review_count
        rating_stat.bayesian_score = round(bayesian_score, 4)
        rating_stat.global_mean = round(global_mean, 4)
        rating_stat.updated_at = datetime.utcnow()
    else:
        rating_stat = DishRatingStats(dish_id=dish_id, review_count=review_count, bayesian_score=round(bayesian_score, 4), global_mean=round(global_mean, 4))
        db.add(rating_stat)
    db.commit()

def submit_review(db: Session, payload: ReviewCreate) -> Review:
    order_exists = (
        db.query(Order)
        .join(OrderItem, Order.id == OrderItem.order_id)
        .filter(Order.id == payload.order_id, Order.customer_id == payload.customer_id, OrderItem.dish_id == payload.dish_id)
        .first()
    )
    if not order_exists:
        raise DishNotInOrderError("Dish not found in customer's order history.")

    new_review = Review(
        customer_id=payload.customer_id, dish_id=payload.dish_id, order_id=payload.order_id, rating=payload.rating, content=payload.content
    )
    db.add(new_review)
    db.flush()
    moderation = ReviewModeration(review_id=new_review.id, status="pending")
    db.add(moderation)
    db.commit()
    db.refresh(new_review)
    return new_review
