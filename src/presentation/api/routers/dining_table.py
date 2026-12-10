"""Versioned dining-table availability endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from src.application.dining_table_service import (
    count_available_dining_tables,
    list_available_dining_tables,
)
from src.common.envelope import Envelope
from src.common.middleware import REQUEST_ID_ATTR
from src.common.security import CurrentUser
from src.data.database import get_db
from src.data.schema.dining_table import DiningTableCount, DiningTableOut

router = APIRouter()
Database = Annotated[Session, Depends(get_db)]


@router.get("/available", response_model=Envelope[list[DiningTableOut]])
def get_available_tables(
    request: Request, _user: CurrentUser, db: Database
) -> Envelope[list[DiningTableOut]]:
    return Envelope(
        data=[DiningTableOut.model_validate(row) for row in list_available_dining_tables(db)],
        request_id=getattr(request.state, REQUEST_ID_ATTR, None),
    )


@router.get("/available-count", response_model=Envelope[DiningTableCount])
def get_available_table_count(
    request: Request, _user: CurrentUser, db: Database
) -> Envelope[DiningTableCount]:
    return Envelope(
        data=DiningTableCount(available_count=count_available_dining_tables(db)),
        request_id=getattr(request.state, REQUEST_ID_ATTR, None),
    )
