from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.schemas.warehouse import WarehouseCreate, WarehouseUpdate
from core.models.warehouse import Warehouse


async def create_warehouse(session: AsyncSession, warehouse_in: WarehouseCreate) -> Warehouse:
    warehouse = Warehouse(**warehouse_in.model_dump())
    session.add(warehouse)
    await session.flush()
    return warehouse


async def get_warehouses(
    session: AsyncSession,
    *,
    sort_by: str = "id",
    sort_order: str = "asc",
    limit: int = 20,
    offset: int = 0,
) -> list[Warehouse]:
    statement = select(Warehouse)

    column = {"id": Warehouse.id, "name": Warehouse.name}[sort_by]
    ordering = column.desc() if sort_order == "desc" else column.asc()
    statement = statement.order_by(ordering, Warehouse.id).limit(limit).offset(offset)
    return list((await session.execute(statement)).scalars().all())


async def get_warehouse(session: AsyncSession, warehouse_id: int) -> Warehouse | None:
    return await session.get(Warehouse, warehouse_id)


async def update_warehouse(
    session: AsyncSession,
    warehouse: Warehouse,
    warehouse_in: WarehouseUpdate,
) -> Warehouse:
    for field, value in warehouse_in.model_dump(exclude_unset=True).items():
        setattr(warehouse, field, value)
    await session.flush()
    return warehouse


async def delete_warehouse(session: AsyncSession, warehouse: Warehouse) -> None:
    await session.delete(warehouse)
    await session.flush()
