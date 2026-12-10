"""The physical table catalogue shared by reservation and analytics."""

from sqlalchemy import CheckConstraint, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column

from src.data.database import Base


class DiningTable(Base):
    __tablename__ = "dining_tables"
    __table_args__ = (
        CheckConstraint("seats > 0", name="seats_positive"),
        CheckConstraint(
            "status IN ('available', 'occupied', 'inactive')", name="status_valid"
        ),
        {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4"},
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    table_no: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)
    zone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    seats: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="available", server_default=text("'available'")
    )
