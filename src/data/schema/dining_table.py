"""Read-only dining-table API payloads."""

from typing import Literal

from pydantic import BaseModel, ConfigDict


class DiningTableOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    table_no: str
    zone: str | None
    seats: int
    status: Literal["available", "occupied", "inactive"]


class DiningTableCount(BaseModel):
    available_count: int
