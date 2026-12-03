# src/data/models/dining_table.py
from typing import Optional
from sqlalchemy import Integer, String
from sqlalchemy.orm import Mapped, mapped_column
from src.data.database import Base


class DiningTable(Base):
    __tablename__ = "dining_tables"

    # 主键，M2 外键关联用
    id: Mapped[int] = mapped_column(primary_key=True)

    # 桌号，业务唯一标识（T001 / A01）
    table_no: Mapped[str] = mapped_column(String(20), unique=True, nullable=False)

    # 区域：main / terrace / private 这类；允许为空
    zone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    # 最大座位容量，M6 用来汇总区域容量
    seats: Mapped[int] = mapped_column(Integer, nullable=False)

    # 桌位状态：available / occupied / inactive
    # inactive = 停用，不计入翻台率分母
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="available")
