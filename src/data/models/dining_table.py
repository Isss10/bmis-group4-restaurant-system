from sqlalchemy import Column, Integer, String, Boolean
from sqlalchemy.orm import declarative_base

Base = declarative_base()

class DiningTable(Base):
    __tablename__ = "dining_tables"

    id = Column(Integer, primary_key=True, index=True)
    table_number = Column(String, nullable=False, unique=True)
    zone = Column(String, nullable=False)
    seats = Column(Integer, nullable=False)
    is_active = Column(Boolean, default=True)
