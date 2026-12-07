from pydantic import BaseModel
from typing import Optional

class DiningTableOut(BaseModel):
    id: int
    table_no: str
    zone: Optional[str]
    seats: int
    status: str

    class Config:
        from_attributes = True
