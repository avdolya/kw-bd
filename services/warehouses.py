from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from api.schemas.warehouse import WarehouseCreate, WarehouseUpdate
from core.models.warehouse import Warehouse
from crud import warehouses as crud


class WarehouseNotFoundError(Exception):
    pass


class WarehouseConflictError(Exception):
    pass


async def get_warehouse(session: AsyncSession, warehouse_id: int) -> Warehouse:
    warehouse = await crud.get_warehouse(session, warehouse_id)
    if warehouse is None:
        raise WarehouseNotFoundError("Склад не найден")
    return warehouse


async def create_warehouse(session: AsyncSession, warehouse_in: WarehouseCreate) -> Warehouse:
    try:
        async with session.begin():
            warehouse = await crud.create_warehouse(session, warehouse_in)
    except IntegrityError as error:
        if error.orig.sqlstate == "23505":
            raise WarehouseConflictError("Склад с таким названием уже существует") from error
        raise
    return warehouse


async def update_warehouse(
    session: AsyncSession,
    warehouse_id: int,
    warehouse_in: WarehouseUpdate,
) -> Warehouse:
    try:
        async with session.begin():
            warehouse = await get_warehouse(session, warehouse_id)
            await crud.update_warehouse(session, warehouse, warehouse_in)
    except IntegrityError as error:
        if error.orig.sqlstate == "23505":
            raise WarehouseConflictError("Склад с таким названием уже существует") from error
        raise
    return warehouse


async def delete_warehouse(session: AsyncSession, warehouse_id: int) -> None:
    try:
        async with session.begin():
            warehouse = await get_warehouse(session, warehouse_id)
            await crud.delete_warehouse(session, warehouse)
    except IntegrityError as error:
        if error.orig.sqlstate == "23503":
            raise WarehouseConflictError(
                "Склад используется другими записями и не может быть удалён"
            ) from error
        raise
