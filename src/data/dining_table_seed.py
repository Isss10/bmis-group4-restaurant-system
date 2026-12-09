from src.data.database import get_session_factory
from src.data.models.dining_table import DiningTable
from src.settings import get_settings

def seed_dining_tables():
    settings = get_settings()
    session_factory = get_session_factory(settings)
    db = session_factory()

    test_tables = [
        DiningTable(table_no="A01", zone="main", seats=2, status="available"),
        DiningTable(table_no="A02", zone="main", seats=4, status="available"),
        DiningTable(table_no="B01", zone="terrace", seats=6, status="available"),
        DiningTable(table_no="B02", zone="terrace", seats=8, status="occupied"),
        DiningTable(table_no="C01", zone="private", seats=10, status="inactive"),
    ]
    for table in test_tables:
        exist = db.query(DiningTable).filter_by(table_no=table.table_no).first()
        if not exist:
            db.add(table)
    db.commit()
    db.close()
    print("✅ dining_tables seed data inserted finished")

if __name__ == "__main__":
    seed_dining_tables()

