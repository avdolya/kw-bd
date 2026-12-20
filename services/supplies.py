from datetime import datetime, timezone

from sqlalchemy import text
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from api.schemas.supply import SupplyCreate
from core.models import Supply
from crud import supplies as crud


class SupplyNotFoundError(Exception):
    pass


class SupplyValidationError(Exception):
    pass


class SupplyConflictError(Exception):
    pass


def matches_document(supply: Supply, supply_in: SupplyCreate) -> bool:
    if supply.warehouse_id != supply_in.warehouse_id:
        return False
    if supply_in.supply_date is not None and supply.supply_date != supply_in.supply_date:
        return False
    stored = sorted((item.product_id, item.quantity, item.unit_price) for item in supply.items)
    requested = sorted((item.product_id, item.quantity, item.unit_price) for item in supply_in.items)
    return stored == requested


async def receive_supply(session: AsyncSession, supply_in: SupplyCreate, actor_id: int | None = None) -> tuple[Supply, bool]:
    """Принять проверенную накладную одной транзакцией. bool показывает создание новой записи."""
    try:
        async with session.begin():
            if actor_id is not None:
                await session.execute(text("SELECT set_config('shop.actor', :id, true)"), {"id": str(actor_id)})
            supply = await crud.insert_supply(session, supply_in)
            if supply is None:
                supply = await crud.get_supply_by_document(
                    session, supply_in.supplier_id, supply_in.document_number,
                )
                if supply is None or supply.status != "received" or not matches_document(supply, supply_in):
                    raise SupplyConflictError("Номер накладной уже занят другой поставкой")
                return supply, False

            # Единый порядок блокировок исключает взаимное ожидание двух поставок
            # с одинаковыми товарами, перечисленными в разном порядке.
            for item in sorted(supply.items, key=lambda item: item.product_id):
                await crud.add_stock(session, supply.warehouse_id, item.product_id, item.quantity)
            supply.status = "received"
            supply.received_at = datetime.now(timezone.utc)
            await session.flush()
    except DataError as error:
        if error.orig.sqlstate == "22003":
            raise SupplyValidationError("Количество на складе превышает допустимый диапазон") from error
        raise
    except IntegrityError as error:
        if error.orig.sqlstate == "23503":
            constraint = error.orig.diag.constraint_name
            messages = {
                "supplies_supplier_id_fkey": "Указанный поставщик не существует",
                "supplies_warehouse_id_fkey": "Указанный склад не существует",
                "supply_items_product_id_fkey": "Указанный товар не существует",
            }
            raise SupplyValidationError(
                messages.get(constraint, "Указана несуществующая связанная запись")
            ) from error
        if error.orig.sqlstate == "23505":
            raise SupplyConflictError("Накладная или товар в поставке уже существует") from error
        if error.orig.sqlstate == "23514":
            raise SupplyValidationError("Некорректные данные поставки") from error
        raise
    return supply, True


async def get_supply(session: AsyncSession, supply_id: int) -> Supply:
    supply = await crud.get_supply(session, supply_id)
    if supply is None:
        raise SupplyNotFoundError("Поставка не найдена")
    return supply
