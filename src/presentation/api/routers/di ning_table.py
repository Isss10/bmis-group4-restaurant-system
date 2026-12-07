from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from src.data.database import get_db
from src.application.dining_table_service import list_available_dining_tables, count_available_dining_tables
from src.common.schemas.dining_table import DiningTableOut

router = APIRouter(
    prefix="/dining-tables",
    tags=["dining table"]
)

@router.get("/available", response_model=list[DiningTableOut])
def get_available_tables(db: Session = Depends(get_db)):
    return list_available_dining_tables(db)

@router.get("/available-count")
def get_available_table_count(db: Session = Depends(get_db)):
    return {"available_count": count_available_dining_tables(db)}
