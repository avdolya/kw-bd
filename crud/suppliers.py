from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.schemas.supplier import SupplierCreate, SupplierUpdate
from core.models.supplier import Supplier


async def create_supplier(session: AsyncSession, supplier_in: SupplierCreate) -> Supplier:
    supplier = Supplier(**supplier_in.model_dump())
    session.add(supplier)
    await session.flush()
    return supplier


async def get_suppliers(
    session: AsyncSession,
    *,
    inn: str | None = None,
    sort_by: str = "id",
    sort_order: str = "asc",
    limit: int = 20,
    offset: int = 0,
) -> list[Supplier]:
    statement = select(Supplier)
    if inn is not None:
        statement = statement.where(Supplier.inn == inn)

    column = {"id": Supplier.id, "name": Supplier.name, "inn": Supplier.inn}[sort_by]
    ordering = column.desc() if sort_order == "desc" else column.asc()
    statement = statement.order_by(ordering, Supplier.id).limit(limit).offset(offset)
    return list((await session.execute(statement)).scalars().all())


async def get_supplier(session: AsyncSession, supplier_id: int) -> Supplier | None:
    return await session.get(Supplier, supplier_id)


async def update_supplier(
    session: AsyncSession,
    supplier: Supplier,
    supplier_in: SupplierUpdate,
) -> Supplier:
    for field, value in supplier_in.model_dump(exclude_unset=True).items():
        setattr(supplier, field, value)
    await session.flush()
    return supplier


async def delete_supplier(session: AsyncSession, supplier: Supplier) -> None:
    await session.delete(supplier)
    await session.flush()
