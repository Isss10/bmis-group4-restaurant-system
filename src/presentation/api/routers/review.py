Set-Content -Path "src\presentation\api\routers\review.py" -Encoding utf8 -Value @'
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.encoders import jsonable_encoder
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy.orm import Session

from src.application.review.exceptions import DishNotInOrderError
from src.application.review.schemas import (
    ModerationListResponse,
    ModerationUpdateRequest,
    ReviewCreate,
)
from src.application.review.service import (
    get_pending_moderations,
    submit_review,
    update_moderation_status,
)
from src.common.config import get_settings
from src.common.security import Role, get_current_token
from src.data.database import get_db
from src.data.schema.review import DishRatingStats, ReviewModeration

router = APIRouter()
settings = get_settings()

limiter = Limiter(
    key_func=get_remote_address,
    enabled=settings.rate_limit_enabled and settings.environment != "testing",
)
review_rate_limit = settings.rate_limit_review


@router.post("/", status_code=status.HTTP_201_CREATED)
@limiter.limit(review_rate_limit)
def create_review(
    request: Request,
    payload: ReviewCreate,
    db: Annotated[Session, Depends(get_db)],
    token_payload: Annotated[Any, Depends(get_current_token)],
) -> dict[str, Any]:
    user_role = token_payload.role
    user_id_str = token_payload.sub
    user_id = int(user_id_str) if user_id_str else None

    if user_role != Role.CUSTOMER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only customers can review",
        )
    if user_id != payload.customer_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot spoof identity",
        )

    try:
        review = submit_review(db, payload)
        return {
            "code": 0,
            "message": "Success",
            "data": {
                **jsonable_encoder(review),
                "timestamp": datetime.utcnow().isoformat() + "Z",
            },
            "request_id": getattr(request.state, "request_id", ""),
        }
    except DishNotInOrderError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e


@router.get("/dishes/ranking")
def get_dish_bayesian_ranking(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    limit: int = 10,
) -> dict[str, Any]:
    stats = (
        db.query(DishRatingStats).order_by(DishRatingStats.bayesian_score.desc()).limit(limit).all()
    )
    return {
        "code": 0,
        "message": "Success",
        "data": {
            "rankings": jsonable_encoder(stats),
            "timestamp": datetime.utcnow().isoformat() + "Z",
        },
        "request_id": getattr(request.state, "request_id", ""),
    }


# --- Moderation Endpoints ---
@router.get("/moderation", response_model=list[ModerationListResponse])
def list_pending_moderations(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    token_payload: Annotated[Any, Depends(get_current_token)],
    skip: int = 0,
    limit: int = 50,
) -> list[ReviewModeration]:
    if token_payload.role == Role.CUSTOMER:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Staff only")
    return get_pending_moderations(db, skip, limit)


@router.patch("/moderation/{review_id}", response_model=ModerationListResponse)
def moderate_review(
    request: Request,
    review_id: int,
    payload: ModerationUpdateRequest,
    db: Annotated[Session, Depends(get_db)],
    token_payload: Annotated[Any, Depends(get_current_token)],
) -> ReviewModeration:
    if token_payload.role == Role.CUSTOMER:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Staff only")

    staff_id = int(token_payload.sub) if token_payload.sub else 1
    staff_role = token_payload.role
    req_id = getattr(request.state, "request_id", "")

    moderation = update_moderation_status(
        db,
        review_id,
        payload.status,
        staff_id,
        payload.reason,
        actor_role=str(staff_role),
        request_id=req_id,
    )
    if not moderation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review not found")
    return moderation
'@