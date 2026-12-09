from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from src.data.models.dining_table import Base, DiningTable

DATABASE_URL = "sqlite:///./test.db"

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def seed_dining_tables():
    db = SessionLocal()
    sample_tables = [
        DiningTable(table_number="A01", zone="A", seats=4),
        DiningTable(table_number="A02", zone="A", seats=6),
        DiningTable(table_number="B01", zone="B", seats=2),
        DiningTable(table_number="B02", zone="B", seats=8),
    ]
    db.add_all(sample_tables)
    db.commit()
    db.close()

if __name__ == "__main__":
    Base.metadata.create_all(bind=engine)
    seed_dining_tables()
