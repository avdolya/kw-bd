from datetime import date

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from api.schemas.supply import SupplyCreate
from core.models import Stock, Supply, SupplyItem


async def insert_supply(session: AsyncSession, supply_in: SupplyCreate) -> Supply | None:
    """Занять номер накладной. При конкурентном повторе PostgreSQL ждёт исхода первого INSERT."""
    values = supply_in.model_dump(exclude={"items"}, exclude_none=True)
    statement = (
        insert(Supply).values(**values)
        .on_conflict_do_nothing(constraint="uq_supplies_supplier_document")
        .returning(Supply.id)
    )
    supply_id = await session.scalar(statement)
    if supply_id is None:
        return None
    supply = await get_supply(session, supply_id)
    supply.items = [SupplyItem(**item.model_dump()) for item in supply_in.items]
    await session.flush()
    return supply


async def get_supply_by_document(
    session: AsyncSession, supplier_id: int, document_number: str,
) -> Supply | None:
    statement = select(Supply).where(
        Supply.supplier_id == supplier_id, Supply.document_number == document_number,
    ).options(selectinload(Supply.items))
    return await session.scalar(statement)


async def add_stock(session: AsyncSession, warehouse_id: int, product_id: int, quantity: int) -> None:
    statement = insert(Stock).values(
        warehouse_id=warehouse_id, product_id=product_id, quantity=quantity, reserved=0,
    )
    statement = statement.on_conflict_do_update(
        index_elements=[Stock.warehouse_id, Stock.product_id],
        set_={"quantity": Stock.quantity + statement.excluded.quantity},
    )
    await session.execute(statement)


async def get_supply(session: AsyncSession, supply_id: int) -> Supply | None:
    statement = (
        select(Supply)
        .where(Supply.id == supply_id)
        .options(selectinload(Supply.items))
    )
    return await session.scalar(statement)


async def get_supplies(
    session: AsyncSession,
    *,
    supplier_id: int | None = None,
    warehouse_id: int | None = None,
    status: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    sort_by: str = "id",
    sort_order: str = "asc",
    limit: int = 20,
    offset: int = 0,
) -> list[Supply]:
    statement = select(Supply)
    if supplier_id is not None:
        statement = statement.where(Supply.supplier_id == supplier_id)
    if warehouse_id is not None:
        statement = statement.where(Supply.warehouse_id == warehouse_id)
    if status is not None:
        statement = statement.where(Supply.status == status)
    if date_from is not None:
        statement = statement.where(Supply.supply_date >= date_from)
    if date_to is not None:
        statement = statement.where(Supply.supply_date <= date_to)

    column = {"id": Supply.id, "supply_date": Supply.supply_date, "created_at": Supply.created_at}[sort_by]
    ordering = column.desc() if sort_order == "desc" else column.asc()
    statement = statement.order_by(ordering, Supply.id).limit(limit).offset(offset)
    return list((await session.scalars(statement)).all())
