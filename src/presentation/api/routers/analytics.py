"""HTTP endpoints for the Manager Dashboard analytics."""

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from src.application.analytics.schemas import RecommendationResponse
from src.application.analytics.service import (
    get_demand_heatmap,
    get_hybrid_recommendations,
    get_noshow_rate,
    get_revenue,
    get_summary,
    get_table_capacity_by_zone,
    get_table_turnover,
    resolve_date_range,
)
from src.common.envelope import success
from src.common.errors import validation_failed
from src.common.middleware import REQUEST_ID_ATTR
from src.common.security import TokenPayload, require_analytics_viewer
from src.data.database import get_db

router = APIRouter(tags=["Analytics"])

# Only managers and administrators may view business analytics. Waiters are
# intentionally excluded by the shared analytics RBAC dependency.
AnalyticsViewer = Annotated[TokenPayload, Depends(require_analytics_viewer())]
StartDateQuery = Annotated[
    date | None,
    Query(description="Inclusive start date (YYYY-MM-DD)"),
]
EndDateQuery = Annotated[
    date | None,
    Query(description="Inclusive end date (YYYY-MM-DD)"),
]


def _success_response(data: Any, request: Request, message: str) -> dict[str, Any]:
    """Wrap analytics payloads in the project's standard response envelope."""
    return success(
        data,
        message=message,
        request_id=getattr(request.state, REQUEST_ID_ATTR, None),
    )


def _validated_date_range(
    start_date: date | None,
    end_date: date | None,
) -> tuple[date, date]:
    try:
        return resolve_date_range(start_date, end_date)
    except ValueError as exc:
        raise validation_failed(message=str(exc)) from exc


@router.get("/recommendations/{customer_id}", response_model=list[RecommendationResponse])
def recommend_for_customer(
    customer_id: int,
    db: Annotated[Session, Depends(get_db)],
) -> list[RecommendationResponse]:
    # Customer-facing recommendation behavior is intentionally unchanged.
    return get_hybrid_recommendations(db, customer_id)


@router.get("/summary")
def api_get_summary(
    request: Request,
    _identity: AnalyticsViewer,
    db: Annotated[Session, Depends(get_db)],
    start_date: StartDateQuery = None,
    end_date: EndDateQuery = None,
) -> dict[str, Any]:
    period_start, period_end = _validated_date_range(start_date, end_date)
    return _success_response(
        get_summary(db, period_start, period_end),
        request,
        "Analytics summary retrieved",
    )


@router.get("/revenue")
def api_get_revenue(
    request: Request,
    _identity: AnalyticsViewer,
    db: Annotated[Session, Depends(get_db)],
    start_date: StartDateQuery = None,
    end_date: EndDateQuery = None,
) -> dict[str, Any]:
    period_start, period_end = _validated_date_range(start_date, end_date)
    return _success_response(
        get_revenue(db, period_start, period_end),
        request,
        "Revenue trends retrieved",
    )


@router.get("/table-capacity-by-zone")
def api_get_table_capacity_by_zone(
    request: Request,
    _identity: AnalyticsViewer,
    db: Annotated[Session, Depends(get_db)],
    start_date: StartDateQuery = None,
    end_date: EndDateQuery = None,
) -> dict[str, Any]:
    _validated_date_range(start_date, end_date)
    return _success_response(
        get_table_capacity_by_zone(db),
        request,
        "Table capacity by zone retrieved",
    )


@router.get("/table-turnover")
def api_get_table_turnover(
    request: Request,
    _identity: AnalyticsViewer,
    db: Annotated[Session, Depends(get_db)],
    start_date: StartDateQuery = None,
    end_date: EndDateQuery = None,
) -> dict[str, Any]:
    period_start, period_end = _validated_date_range(start_date, end_date)
    return _success_response(
        get_table_turnover(db, period_start, period_end),
        request,
        "Table turnover retrieved",
    )


@router.get("/demand-heatmap")
def api_get_demand_heatmap(
    request: Request,
    _identity: AnalyticsViewer,
    db: Annotated[Session, Depends(get_db)],
    start_date: StartDateQuery = None,
    end_date: EndDateQuery = None,
) -> dict[str, Any]:
    period_start, period_end = _validated_date_range(start_date, end_date)
    return _success_response(
        get_demand_heatmap(db, period_start, period_end),
        request,
        "Hourly demand retrieved",
    )


@router.get("/no-show-rate")
def api_get_noshow_rate(
    request: Request,
    _identity: AnalyticsViewer,
    db: Annotated[Session, Depends(get_db)],
    start_date: StartDateQuery = None,
    end_date: EndDateQuery = None,
) -> dict[str, Any]:
    period_start, period_end = _validated_date_range(start_date, end_date)
    return _success_response(
        get_noshow_rate(db, period_start, period_end),
        request,
        "No-show rate retrieved",
    )
