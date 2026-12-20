import asyncio
from decimal import Decimal
import unittest
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy import bindparam, delete, func, select, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from api.schemas.supply import SupplyCreate
from core.models import Address, Category, Customer, Order, OrderItem, Product, Stock, Supplier, Supply, SupplyItem, User, Warehouse
from core.models.db_helper import db_helper
from crud import supplies as crud
from services.supplies import SupplyConflictError, receive_supply


class SupplyConcurrencyTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.engine = create_async_engine(
            db_helper.engine.url, poolclass=NullPool,
            connect_args={"options": "-c statement_timeout=5000"},
        )
        self.addAsyncCleanup(self.engine.dispose)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        self.prefix = f"parallel-{uuid4().hex}"
        async with self.sessions() as session:
            async with session.begin():
                category = Category(name=self.prefix)
                warehouse = Warehouse(name=self.prefix, address="Тест конкурентного доступа")
                supplier = Supplier(name=self.prefix, inn=f"{uuid4().int % 10**10:010d}")
                session.add_all([category, warehouse, supplier])
                await session.flush()
                products = [Product(
                    category_id=category.id, sku=f"{self.prefix}-{number}",
                    name=self.prefix, price=Decimal("100"),
                ) for number in (1, 2)]
                session.add_all(products)
                await session.flush()
                self.category_id, self.warehouse_id, self.supplier_id = category.id, warehouse.id, supplier.id
                self.product_ids = [product.id for product in products]
                session.add(Stock(
                    warehouse_id=warehouse.id, product_id=products[0].id, quantity=10, reserved=2,
                ))
        self.addAsyncCleanup(self.remove_test_records)

    async def remove_test_records(self):
        # Конкурентным подключениям нужны зафиксированные исходные данные.
        # Удаляем только собственные записи теста, в порядке внешних ключей.
        async with self.sessions() as session:
            async with session.begin():
                supply_ids = select(Supply.id).where(Supply.warehouse_id == self.warehouse_id)
                await session.execute(delete(SupplyItem).where(SupplyItem.supply_id.in_(supply_ids)))
                ids = list((await session.scalars(supply_ids)).all())
                await session.execute(delete(Supply).where(Supply.warehouse_id == self.warehouse_id))
                await session.execute(text(
                    "DELETE FROM audit_log WHERE entity = 'supplies' AND row_id = ANY(:ids)"
                ), {"ids": ids})
                await session.execute(delete(Stock).where(Stock.warehouse_id == self.warehouse_id))
                await session.execute(delete(Product).where(Product.id.in_(self.product_ids)))
                await session.execute(delete(Supplier).where(Supplier.id == self.supplier_id))
                await session.execute(delete(Warehouse).where(Warehouse.id == self.warehouse_id))
                await session.execute(delete(Category).where(Category.id == self.category_id))

    def payload(self, document_number):
        return SupplyCreate(
            document_number=document_number, supplier_id=self.supplier_id, warehouse_id=self.warehouse_id,
            items=[
                {"product_id": self.product_ids[0], "quantity": 3, "unit_price": "10.00"},
                {"product_id": self.product_ids[1], "quantity": 2, "unit_price": "20.00"},
            ],
        )

    async def run_pair(self, first_payload, second_payload):
        locked = asyncio.Event()
        release = asyncio.Event()
        original_add_stock = crud.add_stock
        first_call = True

        async def hold_first_stock_lock(*arguments):
            nonlocal first_call
            await original_add_stock(*arguments)
            if first_call:
                first_call = False
                locked.set()
                await release.wait()

        async with self.engine.connect() as left, self.engine.connect() as right:
            left_pid = await left.scalar(text("SELECT pg_backend_pid()"))
            right_pid = await right.scalar(text("SELECT pg_backend_pid()"))
            self.assertNotEqual(left_pid, right_pid)
            await left.rollback()
            await right.rollback()
            async with AsyncSession(bind=left, expire_on_commit=False) as first_session:
                async with AsyncSession(bind=right, expire_on_commit=False) as second_session:
                    with patch.object(crud, "add_stock", hold_first_stock_lock):
                        first = asyncio.create_task(receive_supply(first_session, first_payload))
                        second = None
                        try:
                            await asyncio.wait_for(locked.wait(), timeout=5)
                            second = asyncio.create_task(receive_supply(second_session, second_payload))
                            async with self.engine.connect() as observer:
                                for _ in range(50):
                                    wait_type = await observer.scalar(text(
                                        "SELECT wait_event_type FROM pg_stat_activity WHERE pid = :pid"
                                    ), {"pid": right_pid})
                                    await observer.rollback()
                                    if wait_type == "Lock":
                                        break
                                    await asyncio.sleep(0.01)
                            self.assertEqual(wait_type, "Lock")
                            # Первый держит реальную блокировку в PostgreSQL,
                            # второй запрос ещё не может завершиться.
                            self.assertFalse(second.done())
                        finally:
                            release.set()
                            tasks = [first] + ([second] if second is not None else [])
                            results = await asyncio.wait_for(
                                asyncio.gather(*tasks, return_exceptions=True), timeout=10,
                            )
                    return results

    async def stock_state(self):
        async with self.sessions() as session:
            return (await session.execute(select(
                Stock.product_id, Stock.quantity, Stock.reserved,
            ).where(Stock.warehouse_id == self.warehouse_id).order_by(Stock.product_id))).all()

    async def test_same_document_is_received_exactly_once(self):
        payload = self.payload("same")
        results = await self.run_pair(payload, payload)
        self.assertTrue(all(isinstance(result, tuple) for result in results), results)
        self.assertEqual([created for supply, created in results], [True, False])
        self.assertEqual(results[0][0].id, results[1][0].id)
        self.assertEqual(await self.stock_state(), [
            (self.product_ids[0], 13, 2), (self.product_ids[1], 2, 0),
        ])
        async with self.sessions() as session:
            self.assertEqual(await session.scalar(select(func.count()).select_from(Supply).where(
                Supply.warehouse_id == self.warehouse_id,
            )), 1)

    async def test_different_documents_do_not_lose_stock_updates(self):
        first = self.payload("first")
        second = self.payload("second")
        second.items.reverse()
        results = await self.run_pair(first, second)
        self.assertTrue(all(isinstance(result, tuple) for result in results), results)
        self.assertEqual([created for supply, created in results], [True, True])
        self.assertEqual(await self.stock_state(), [
            (self.product_ids[0], 16, 2), (self.product_ids[1], 4, 0),
        ])

    async def test_same_number_with_changed_contents_returns_conflict(self):
        first = self.payload("conflict")
        second = self.payload("conflict")
        second.items[0].quantity = 9
        results = await self.run_pair(first, second)
        self.assertIsInstance(results[0], tuple)
        self.assertIsInstance(results[1], SupplyConflictError)
        self.assertEqual(await self.stock_state(), [
            (self.product_ids[0], 13, 2), (self.product_ids[1], 2, 0),
        ])

    async def test_only_one_connection_reserves_last_unit(self):
        async with self.sessions.begin() as session:
            buyer = User(email=f"{self.prefix}@example.com", hashed_password="!", is_active=False)
            session.add(buyer)
            await session.flush()
            customer_id = buyer.id
            session.add(Customer(user_id=customer_id, full_name="Покупатель"))
            await session.flush()
            address = Address(customer_id=customer_id, address="Тестовый адрес")
            session.add(address)
            stock = await session.get(Stock, (self.warehouse_id, self.product_ids[0]))
            stock.quantity, stock.reserved = 1, 0
            await session.flush()
            address_id = address.id

        async def cleanup():
            async with self.sessions.begin() as session:
                ids = list((await session.scalars(select(Order.id).where(Order.customer_id == customer_id))).all())
                await session.execute(delete(OrderItem).where(OrderItem.order_id.in_(ids)))
                await session.execute(delete(Order).where(Order.id.in_(ids)))
                await session.execute(text("DELETE FROM audit_log WHERE entity='orders' AND row_id=ANY(:ids)"), {"ids": ids})
                await session.execute(delete(Address).where(Address.id == address_id))
                await session.execute(delete(Customer).where(Customer.user_id == customer_id))
                await session.execute(delete(User).where(User.id == customer_id))
        self.addAsyncCleanup(cleanup)

        query = text("SELECT reserve_order(:customer, :address, :items)").bindparams(bindparam("items", type_=JSONB))
        params = dict(customer=customer_id, address=address_id,
                      items=[{"product_id": self.product_ids[0], "quantity": 1}])

        async def reserve(connection):
            async with connection.begin():
                return await connection.scalar(query, params)

        async with self.engine.connect() as first, self.engine.connect() as second:
            second_pid = await second.scalar(text("SELECT pg_backend_pid()"))
            await second.rollback()
            async with first.begin():
                self.assertNotEqual(await first.scalar(text("SELECT pg_backend_pid()")), second_pid)
                await first.scalar(query, params)
                task = asyncio.create_task(reserve(second))
                waiting = False
                try:
                    async with self.engine.connect() as observer:
                        for _ in range(100):
                            waiting = await observer.scalar(text(
                                "SELECT wait_event_type = 'Lock' FROM pg_stat_activity WHERE pid=:pid"
                            ), {"pid": second_pid})
                            await observer.rollback()
                            if waiting:
                                break
                            await asyncio.sleep(0.01)
                finally:
                    if not waiting:
                        task.cancel()
                        await asyncio.gather(task, return_exceptions=True)
                self.assertTrue(waiting)
            with self.assertRaises(DBAPIError) as error:
                await task
            self.assertEqual(error.exception.orig.sqlstate, "P1002")

        self.assertEqual(await self.stock_state(), [(self.product_ids[0], 1, 1)])
        async with self.sessions() as session:
            self.assertEqual(await session.scalar(select(func.count()).select_from(Order).where(
                Order.customer_id == customer_id
            )), 1)
