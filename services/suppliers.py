from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from api.schemas.supplier import SupplierCreate, SupplierUpdate
from core.models.supplier import Supplier
from crud import suppliers as crud


class SupplierNotFoundError(Exception):
    pass


class SupplierConflictError(Exception):
    pass


async def get_supplier(session: AsyncSession, supplier_id: int) -> Supplier:
    supplier = await crud.get_supplier(session, supplier_id)
    if supplier is None:
        raise SupplierNotFoundError("Поставщик не найден")
    return supplier


async def create_supplier(session: AsyncSession, supplier_in: SupplierCreate) -> Supplier:
    try:
        async with session.begin():
            supplier = await crud.create_supplier(session, supplier_in)
    except IntegrityError as error:
        if error.orig.sqlstate == "23505":
            raise SupplierConflictError("Поставщик с таким ИНН уже существует") from error
        raise
    return supplier


async def update_supplier(
    session: AsyncSession,
    supplier_id: int,
    supplier_in: SupplierUpdate,
) -> Supplier:
    try:
        async with session.begin():
            supplier = await get_supplier(session, supplier_id)
            await crud.update_supplier(session, supplier, supplier_in)
    except IntegrityError as error:
        if error.orig.sqlstate == "23505":
            raise SupplierConflictError("Поставщик с таким ИНН уже существует") from error
        raise
    return supplier


async def delete_supplier(session: AsyncSession, supplier_id: int) -> None:
    try:
        async with session.begin():
            supplier = await get_supplier(session, supplier_id)
            await crud.delete_supplier(session, supplier)
    except IntegrityError as error:
        if error.orig.sqlstate == "23503":
            raise SupplierConflictError(
                "Поставщик используется другими записями и не может быть удалён"
            ) from error
        raise
