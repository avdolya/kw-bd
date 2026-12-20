from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from api.dependencies.authentication import current_active_user, require_admin, require_warehouse_access
from api.schemas.order import AddressInput, AddressRead, CourierInput, Id, OrderInput, OrderRead, OrderStatus, OrderSummary, PaymentInput, ProfileInput
from core.models import Address, Customer, Order, User
from core.models.db_helper import db_helper
from services import orders

router = APIRouter(tags=["Orders"])
Session = Annotated[AsyncSession, Depends(db_helper.session_getter)]
Active = Annotated[User, Depends(current_active_user)]


async def require_customer(user: Active):
    if "customer" not in user.role_codes:
        raise HTTPException(403, "Требуется роль покупателя")
    return user


async def require_courier(user: Active):
    if "courier" not in user.role_codes:
        raise HTTPException(403, "Требуется роль курьера")
    return user


Buyer = Annotated[User, Depends(require_customer)]
Courier = Annotated[User, Depends(require_courier)]
Admin = Annotated[User, Depends(require_admin)]
WarehouseStaff = Annotated[User, Depends(require_warehouse_access)]


@router.put("/customers/me", response_model=ProfileInput)
async def save_profile(payload: ProfileInput, session: Session, user: Buyer):
    statement = insert(Customer).values(user_id=user.id, full_name=payload.full_name)
    async with session.begin():
        await session.execute(statement.on_conflict_do_update(
            index_elements=[Customer.user_id], set_={"full_name": statement.excluded.full_name}
        ))
    return payload


@router.get("/customers/me", response_model=ProfileInput)
async def read_profile(session: Session, user: Buyer):
    profile = await session.get(Customer, user.id)
    if profile is None:
        raise HTTPException(404, "Профиль не найден")
    return ProfileInput(full_name=profile.full_name)


@router.post("/addresses/", response_model=AddressRead, status_code=201)
async def add_address(payload: AddressInput, session: Session, user: Buyer):
    async with session.begin():
        if await session.get(Customer, user.id) is None:
            raise HTTPException(409, "Сначала заполните профиль покупателя")
        address = Address(customer_id=user.id, address=payload.address)
        session.add(address)
    return address


@router.get("/addresses/", response_model=list[AddressRead])
async def list_addresses(session: Session, user: Buyer, limit: Annotated[int, Query(ge=1, le=100)] = 20,
                         offset: Annotated[int, Query(ge=0)] = 0):
    return (await session.scalars(select(Address).where(Address.customer_id == user.id)
                                  .order_by(Address.id).limit(limit).offset(offset))).all()



@router.patch("/addresses/{address_id}", response_model=AddressRead)
async def change_address(address_id: Id, payload: AddressInput, session: Session, user: Buyer):
    async with session.begin():
        entry = await session.scalar(select(Address).where(
            Address.id == address_id, Address.customer_id == user.id
        ).with_for_update())
        if entry is None:
            raise HTTPException(404, "Адрес не найден")
        entry.address = payload.address
    return entry


@router.delete("/addresses/{address_id}", status_code=204)
async def remove_address(address_id: Id, session: Session, user: Buyer):
    try:
        async with session.begin():
            entry = await session.scalar(select(Address).where(
                Address.id == address_id, Address.customer_id == user.id
            ).with_for_update())
            if entry is None:
                raise HTTPException(404, "Адрес не найден")
            await session.delete(entry)
    except IntegrityError as error:
        if error.orig.sqlstate == "23503":
            raise HTTPException(409, "Адрес используется в заказе") from None
        raise translate_error(error) from None


def translate_error(error):
    if isinstance(error, orders.OrderMissing):
        return HTTPException(404, str(error))
    if isinstance(error, orders.OrderConflict):
        return HTTPException(409, str(error))
    status = {"P1001": 404, "P1002": 409, "P1003": 422, "P1004": 409}.get(error.orig.sqlstate)
    if status:
        return HTTPException(status, error.orig.diag.message_primary)
    return HTTPException(503, "Ошибка обращения к базе данных")


@router.post("/orders/", response_model=OrderRead, status_code=201)
async def place_order(payload: OrderInput, session: Session, user: Buyer):
    try:
        order_id = await orders.reserve(session, user.id, payload)
        return await orders.order_details(session, order_id, user)
    except (DBAPIError, orders.OrderMissing) as error:
        raise translate_error(error) from None


@router.get("/orders/", response_model=list[OrderSummary])
async def list_orders(session: Session, user: Active, status: OrderStatus | None = None,
                      descending: bool = True, limit: Annotated[int, Query(ge=1, le=100)] = 20,
                      offset: Annotated[int, Query(ge=0)] = 0):
    statement = orders.visible_orders(user)
    if status is not None:
        statement = statement.where(Order.status == status)
    return (await session.scalars(statement.order_by(Order.id.desc() if descending else Order.id)
                                  .limit(limit).offset(offset))).all()


@router.get("/orders/{order_id}", response_model=OrderRead)
async def read_order(order_id: Id, session: Session, user: Active):
    try:
        return await orders.order_details(session, order_id, user)
    except (DBAPIError, orders.OrderMissing) as error:
        raise translate_error(error) from None


@router.post("/orders/{order_id}/cancel", response_model=OrderRead)
async def cancel_order(order_id: Id, session: Session, user: Buyer):
    try:
        await orders.cancel(session, order_id, user.id)
        return await orders.order_details(session, order_id, user)
    except (DBAPIError, orders.OrderMissing) as error:
        raise translate_error(error) from None


async def run_transition(session, order_id, user, action, courier_id=None, payment_success=True):
    try:
        await orders.transition(session, order_id, user, action, courier_id, payment_success)
        return await orders.order_details(session, order_id, user)
    except (DBAPIError, orders.OrderMissing, orders.OrderConflict) as error:
        raise translate_error(error) from None


@router.post("/orders/{order_id}/pay", response_model=OrderRead)
async def pay(order_id: Id, session: Session, user: Buyer, payload: PaymentInput | None = None):
    return await run_transition(session, order_id, user, "pay", payment_success=payload is None or payload.success)


@router.put("/orders/{order_id}/courier", response_model=OrderRead)
async def assign(order_id: Id, payload: CourierInput, session: Session, user: Admin):
    return await run_transition(session, order_id, user, "assign", payload.courier_id)


@router.post("/orders/{order_id}/hand", response_model=OrderRead)
async def hand(order_id: Id, session: Session, user: WarehouseStaff):
    return await run_transition(session, order_id, user, "hand")


@router.post("/orders/{order_id}/deliver", response_model=OrderRead)
async def deliver(order_id: Id, session: Session, user: Courier):
    return await run_transition(session, order_id, user, "deliver")
