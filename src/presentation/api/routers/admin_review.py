from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from src.application.review.schemas import ModerationListResponse, ModerationUpdateRequest
from src.application.review.service import get_pending_moderations, update_moderation_status
from src.data.database import get_db
from src.data.schema.review import ReviewModeration

# 修改前缀，满足 M4 测试的路径要求
router = APIRouter(prefix="/reviews", tags=["Admin Reviews"])


# 临时权限依赖
def get_current_staff_id() -> int:
    return 1  # Mock Staff ID

def get_current_staff_role() -> str:
    return "ADMIN"  # Mock Staff Role


@router.get("/moderation", response_model=list[ModerationListResponse])
def list_pending_moderations(
    db: Annotated[Session, Depends(get_db)],
    skip: int = 0,
    limit: int = 50,
) -> list[ReviewModeration]:
    return get_pending_moderations(db, skip, limit)


@router.patch("/moderation/{review_id}", response_model=ModerationListResponse)
def moderate_review(
    review_id: int,
    payload: ModerationUpdateRequest,
    db: Annotated[Session, Depends(get_db)],
    staff_id: Annotated[int, Depends(get_current_staff_id)],
    staff_role: Annotated[str, Depends(get_current_staff_role)],
) -> ReviewModeration:
    # 调用 service 时传入 actor_role，满足 M4 审计测试的要求
    moderation = update_moderation_status(
        db, review_id, payload.status, staff_id, payload.reason, actor_role=staff_role
    )
    if not moderation:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review not found")
    return moderation
