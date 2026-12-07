from sqlalchemy import select
from sqlalchemy.orm import Session
from src.data.models import DiningTable

def list_available_dining_tables(db: Session):
    stmt = select(DiningTable).where(DiningTable.status == "available")
    return db.scalars(stmt).all()

def count_available_dining_tables(db: Session):
    stmt = select(DiningTable).where(DiningTable.status == "available")
    return db.scalar(stmt)
