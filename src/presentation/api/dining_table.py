from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/dining-tables", tags=["dining tables"])

# 在这里写你的接口，例如列表、查询单条
@router.get("")
async def list_dining_tables():
    return []
