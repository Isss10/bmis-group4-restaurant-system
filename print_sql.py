from sqlalchemy import create_engine
from sqlalchemy.schema import CreateTable
from src.data.database import Base
from src.data.models.dining_table import DiningTable

engine = create_engine("sqlite:///:memory:")
print("--- 建表 SQL ---")
print(CreateTable(DiningTable.__table__))

# 示例 seed，你可以按你定义的字段自行增删
print("\n--- Seed 示例 INSERT ---")
print("""
INSERT INTO dining_tables (zone, table_no, seats, status)
VALUES
('A', 'A01', 4, 'available'),
('A', 'A02', 6, 'available'),
('B', 'B01', 2, 'available');
""")
