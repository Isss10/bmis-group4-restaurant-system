"""Review moderation queue (Objective c) — nested under the reviews module.

Paths: ``/api/v1/reviews/moderation`` and ``/api/v1/reviews/moderation/{review_id}``.

Two things were wrong with the previous shape of this feature, and they
cancelled each other out in a way that hid both:

* it lived in its own module, ``admin_review.py``, which was never mounted;
* its actor was a hardcoded ``staff_id = 1`` with no token check at all.

So it was simultaneously unreachable *and* unauthenticated — mounting it as-is
would have credited every moderation decision to user #1. Instead the queue is
declared as a nested resource of the reviews module (the router-registration
contract pins one base path per module, so a seventh top-level entry would be a
contract change for three frontends), guarded by ``require_review_moderator()``
(waiter / manager / admin), and every state change writes an audit row through
``update_moderation_status()``.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from src.application.review.schemas import ModerationListResponse, ModerationUpdateRequest
from src.application.review.service import get_pending_moderations, update_moderation_status
from src.common.envelope import success
from src.common.errors import not_found
from src.common.middleware import REQUEST_ID_ATTR
from src.common.security import TokenPayload, require_review_moderator
from src.data.database import get_db

# The moderation queue is a back-office view: waiters, managers and admins.
Moderator = Annotated[TokenPayload, Depends(require_review_moderator())]

router = APIRouter(tags=["review"])


@router.get("/moderation")
def list_pending_moderations(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    _moderator: Moderator,
    skip: int = 0,
    limit: int = 50,
) -> dict[str, Any]:
    """Reviews awaiting a decision, oldest first."""
    rows = get_pending_moderations(db, skip, limit)
    return success(
        [ModerationListResponse.model_validate(row).model_dump(mode="json") for row in rows],
        request_id=getattr(request.state, REQUEST_ID_ATTR, None),
    )


@router.patch("/moderation/{review_id}")
def moderate_review(
    review_id: int,
    payload: ModerationUpdateRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    moderator: Moderator,
) -> dict[str, Any]:
    """Approve or hide a review; the audit row commits with the change."""
    moderation = update_moderation_status(
        db,
        review_id,
        payload.status,
        int(moderator.sub),
        payload.reason,
        actor_role=moderator.role.value,
        request_id=getattr(request.state, REQUEST_ID_ATTR, None),
    )
    if moderation is None:
        raise not_found(f"Review {review_id} not found")
    return success(
        ModerationListResponse.model_validate(moderation).model_dump(mode="json"),
        message="Review moderation updated",
        request_id=getattr(request.state, REQUEST_ID_ATTR, None),
    )
