"""Pydantic schemas for Manager Dashboard analytics payloads.

These models describe the inner data payload returned by the analytics
service. The API router is responsible for wrapping payloads in the shared
response envelope. Optional metrics are None while their owning modules have
not yet exposed the required source data.
"""

from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class DashboardStats(BaseModel):
    """Summary KPIs displayed at the top of the manager dashboard."""

    model_config = ConfigDict(extra="forbid")

    total_revenue: float | None = Field(
        default=None, ge=0, description="Total revenue for the selected period"
    )
    total_orders: int | None = Field(default=None, ge=0, description="Number of completed orders")
    total_reservations: int | None = Field(
        default=None, ge=0, description="All reservations in the selected period"
    )
    avg_turnover: float | None = Field(
        default=None, ge=0, description="Average table turnover rate"
    )
    noshow_rate: float | None = Field(
        default=None,
        ge=0,
        le=1,
        description="No-show reservations divided by eligible reservations",
    )
    availability: dict[str, bool] = Field(default_factory=dict)


class RevenueTrendItem(BaseModel):
    """Revenue and completed-order count aggregated for one calendar date."""

    model_config = ConfigDict(extra="forbid")

    date: date
    revenue: float = Field(ge=0)
    order_count: int = Field(default=0, ge=0)


class TableTurnoverItem(BaseModel):
    """Average table turnover and seating count for one calendar date."""

    model_config = ConfigDict(extra="forbid")

    date: date
    turnover: float = Field(ge=0)
    seatings: int = Field(default=0, ge=0)


class DemandHeatmapItem(BaseModel):
    """Demand count for one weekday/hour cell in the heat map."""

    model_config = ConfigDict(extra="forbid")

    weekday: int = Field(ge=1, le=7, description="ISO weekday: Monday=1, Sunday=7")
    hour: int = Field(ge=0, le=23, description="Hour of day in 24-hour format")
    demand: int = Field(ge=0, description="Number of reservations in this cell")


class NoShowStats(BaseModel):
    """Reservation attendance statistics for the selected period."""

    model_config = ConfigDict(extra="forbid")

    total_reservations: int | None = Field(default=None, ge=0)
    noshow_count: int | None = Field(default=None, ge=0)
    noshow_rate: float | None = Field(default=None, ge=0, le=1)
    data_available: bool = False


class RecommendationResponse(BaseModel):
    """Dish recommendation returned by the existing recommendation endpoint."""

    dish_id: int
    dish_name: str
    score: float
    reason: str
