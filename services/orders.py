from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import bindparam, or_, select, text
from sqlalchemy.dialects.postgresql import JSONB

from api.schemas.order import OrderRead
from core.models import Delivery, Order, OrderItem, Payment, User
from core.models.stock import Stock


class OrderConflict(ValueError):
    pass


class OrderMissing(ValueError):
    pass


async def actor(session, user_id):
    await session.execute(text("SELECT set_config('shop.actor', :actor, true)"), {"actor": str(user_id)})


async def reserve(session, user_id, payload):
    async with session.begin():
        await actor(session, user_id)
        return await session.scalar(
            text("SELECT reserve_order(:customer, :address, :items)").bindparams(
                bindparam("items", type_=JSONB)
            ),
            {"customer": user_id, "address": payload.address_id,
             "items": [line.model_dump() for line in payload.items]},
        )


async def cancel(session, order_id, user_id):
    async with session.begin():
        await actor(session, user_id)
        await session.execute(text("SELECT cancel_order(:id, :customer)"), {"id": order_id, "customer": user_id})


def visible_orders(user):
    statement = select(Order)
    if {"warehouse_staff", "admin"}.intersection(user.role_codes):
        return statement
    if "courier" in user.role_codes:
        return statement.where(or_(Order.customer_id == user.id, Order.id.in_(
            select(Delivery.order_id).where(Delivery.courier_id == user.id)
        )))
    return statement.where(Order.customer_id == user.id)


async def order_details(session, order_id, user):
    order = await session.scalar(visible_orders(user).where(Order.id == order_id))
    if order is None:
        raise OrderMissing("Заказ не найден")
    lines = (await session.scalars(select(OrderItem).where(OrderItem.order_id == order.id)
                                   .order_by(OrderItem.product_id))).all()
    payment = await session.get(Payment, order.id)
    delivery = await session.get(Delivery, order.id)
    return OrderRead(
        id=order.id, warehouse_id=order.warehouse_id, status=order.status, created_at=order.created_at,
        address_id=order.address_id, shipping_address=order.shipping_address, items=lines,
        total=sum((line.quantity * line.unit_price for line in lines), Decimal("0.00")),
        paid_at=payment.paid_at if payment else None, delivery=delivery,
    )


async def transition(session, order_id, user, action, courier_id=None, payment_success=True):
    async with session.begin():
        await actor(session, user.id)
        order = await session.get(Order, order_id, with_for_update=True)
        if order is None or (action == "pay" and order.customer_id != user.id):
            raise OrderMissing("Заказ не найден")
        delivery = await session.get(Delivery, order_id)
        if action == "pay":
            if await session.get(Payment, order_id) is not None:
                return
            if order.status != "awaiting_payment":
                raise OrderConflict("Оплатить можно только заказ, ожидающий оплаты")
            if not payment_success:
                return
            session.add(Payment(order_id=order_id))
            order.status = "paid"
        elif action == "assign":
            if delivery is not None and delivery.courier_id == courier_id:
                return
            if order.status != "paid":
                raise OrderConflict("Назначение возможно после оплаты и до выдачи")
            courier = await session.get(User, courier_id)
            if courier is None or not courier.is_active or "courier" not in courier.role_codes:
                raise OrderConflict("Нужен действующий пользователь с ролью курьера")
            if delivery is None:
                session.add(Delivery(order_id=order_id, courier_id=courier_id))
            else:
                delivery.courier_id = courier_id
        elif action == "hand":
            if delivery and delivery.handed_at is not None:
                return
            if order.status != "paid" or delivery is None:
                raise OrderConflict("Для выдачи нужны оплата и назначенный курьер")
            lines = (await session.scalars(select(OrderItem).where(OrderItem.order_id == order_id)
                                           .order_by(OrderItem.product_id))).all()
            for line in lines:
                stock = await session.get(Stock, (order.warehouse_id, line.product_id), with_for_update=True)
                if stock is None or stock.reserved < line.quantity:
                    raise OrderConflict("Резерв заказа не найден")
                stock.quantity -= line.quantity
                stock.reserved -= line.quantity
            delivery.handed_at = datetime.now(timezone.utc)
            order.status = "in_delivery"
        elif action == "deliver":
            if delivery is None or delivery.courier_id != user.id:
                raise OrderMissing("Доставка не найдена")
            if delivery.delivered_at is not None:
                return
            if order.status != "in_delivery":
                raise OrderConflict("Заказ ещё не выдан курьеру")
            delivery.delivered_at = datetime.now(timezone.utc)
            order.status = "delivered"
