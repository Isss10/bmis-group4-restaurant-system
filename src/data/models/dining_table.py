import enum
from sqlalchemy import Column, Integer, String, Boolean, Enum
from src.data.database import Base


class ZoneEnum(enum.Enum):
    main_hall = "main_hall"
    outdoor = "outdoor"
    private_room = "private_room"


class DiningTable(Base):
    __tablename__ = "dining_tables"

    id = Column(Integer, primary_key=True, index=True)
    label = Column(String, nullable=False)
    seats = Column(Integer, nullable=False)
    zone = Column(Enum(ZoneEnum), nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
