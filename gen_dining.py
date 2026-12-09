# gen_dining.py
from src.data.database import Base
from src.data.models.dining_table import DiningTable
from alembic.config import Config
from alembic import command

cfg = Config("src/data/migration/alembic.ini")
command.revision(cfg, autogenerate=True, message="add dining_tables")


