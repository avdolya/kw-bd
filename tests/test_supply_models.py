from datetime import date, datetime, timezone
from decimal import Decimal
import unittest
from uuid import uuid4

from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core.models import Category, Product, Stock, Supplier, Supply, SupplyItem, Warehouse
from core.models.db_helper import db_helper


class SupplyModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Прямые проверки ограничений БД не проходят через HTTP-приложение.
        cls.engine = create_engine(db_helper.engine.url)

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()

    def setUp(self):
        connection = self.engine.connect()
        transaction = connection.begin()
        self.addCleanup(connection.close)
        self.addCleanup(transaction.rollback)
        self.session = Session(
            bind=connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
        )
        self.addCleanup(self.session.close)

        prefix = f"test-{uuid4().hex}"
        self.category = Category(name=prefix)
        self.warehouse = Warehouse(name=prefix, address="Адрес склада")
        self.supplier = Supplier(name=prefix, inn=f"{uuid4().int % 10**10:010d}")
        self.session.add_all([self.category, self.warehouse, self.supplier])
        self.session.flush()
        self.product = Product(category_id=self.category.id, sku=prefix, name=prefix, price=Decimal("100"))
        self.session.add(self.product)
        self.session.flush()
        self.supply = Supply(document_number=prefix, supplier_id=self.supplier.id, warehouse_id=self.warehouse.id)
        self.session.add(self.supply)
        self.session.flush()

    def assert_rejected(self, statement, parameters, sqlstate):
        with self.assertRaises(IntegrityError) as error:
            with self.session.begin_nested():
                self.session.execute(text(statement), parameters)
        self.assertEqual(error.exception.orig.sqlstate, sqlstate)

    def test_defaults_and_exact_purchase_price(self):
        stock = Stock(warehouse_id=self.warehouse.id, product_id=self.product.id)
        item = SupplyItem(
            supply_id=self.supply.id, product_id=self.product.id,
            quantity=5, unit_price=Decimal("75.30"),
        )
        self.session.add_all([stock, item])
        self.session.flush()
        self.assertEqual((stock.quantity, stock.reserved), (0, 0))
        self.assertEqual(self.supply.status, "draft")
        self.assertIsNone(self.supply.received_at)
        self.assertIsInstance(self.supply.supply_date, date)
        self.assertIsNotNone(self.supply.created_at.tzinfo)
        self.assertEqual(item.unit_price, Decimal("75.30"))
        self.assertEqual(self.product.price, Decimal("100"))

    def test_stock_invariants_and_unique_warehouse_product_pair(self):
        parameters = {"warehouse": self.warehouse.id, "product": self.product.id}
        insert = (
            "INSERT INTO stock (warehouse_id, product_id, quantity, reserved) "
            "VALUES (:warehouse, :product, :quantity, :reserved)"
        )
        for quantity, reserved in ((-1, 0), (1, -1), (1, 2)):
            with self.subTest(quantity=quantity, reserved=reserved):
                self.assert_rejected(insert, parameters | {"quantity": quantity, "reserved": reserved}, "23514")
        self.session.execute(text(insert), parameters | {"quantity": 10, "reserved": 3})
        stock = self.session.get(Stock, (self.warehouse.id, self.product.id))
        self.assertEqual(stock.quantity - stock.reserved, 7)
        self.assert_rejected(insert, parameters | {"quantity": 1, "reserved": 0}, "23505")

        other = Warehouse(name=f"other-{uuid4().hex}", address="Другой адрес")
        self.session.add(other)
        self.session.flush()
        self.session.add(Stock(warehouse_id=other.id, product_id=self.product.id, quantity=2))
        self.session.flush()

    def test_supply_line_quantities_prices_and_duplicate_products(self):
        insert = (
            "INSERT INTO supply_items (supply_id, product_id, quantity, unit_price) "
            "VALUES (:supply, :product, :quantity, :price)"
        )
        parameters = {"supply": self.supply.id, "product": self.product.id}
        for quantity, price in ((0, "1"), (-1, "1"), (1, "-0.01"), (1, "NaN")):
            with self.subTest(quantity=quantity, price=price):
                self.assert_rejected(insert, parameters | {"quantity": quantity, "price": Decimal(price)}, "23514")
        self.session.execute(text(insert), parameters | {"quantity": 1, "price": Decimal("0")})
        self.assert_rejected(insert, parameters | {"quantity": 2, "price": Decimal("1")}, "23505")
        other = Supply(document_number="other", supplier_id=self.supplier.id, warehouse_id=self.warehouse.id)
        self.session.add(other)
        self.session.flush()
        self.session.execute(text(insert), parameters | {"supply": other.id, "quantity": 2, "price": Decimal("1")})

    def test_status_matches_receipt_timestamp(self):
        update = "UPDATE supplies SET status = :status, received_at = :received WHERE id = :id"
        now = datetime.now(timezone.utc)
        for status, received in (("unknown", None), ("received", None), ("draft", now)):
            with self.subTest(status=status, received=received):
                self.assert_rejected(update, {"status": status, "received": received, "id": self.supply.id}, "23514")
        self.session.execute(text(update), {"status": "received", "received": now, "id": self.supply.id})
        self.session.refresh(self.supply)
        self.assertEqual(self.supply.status, "received")
        self.assertEqual(self.supply.received_at, now)

    def test_foreign_keys_and_protection_of_referenced_records(self):
        self.assert_rejected(
            "INSERT INTO stock (warehouse_id, product_id) VALUES (:warehouse, -1)",
            {"warehouse": self.warehouse.id}, "23503",
        )
        self.assert_rejected(
            "INSERT INTO supplies (document_number, supplier_id, warehouse_id) VALUES ('unknown', -1, :warehouse)",
            {"warehouse": self.warehouse.id}, "23503",
        )
        self.assert_rejected(
            "INSERT INTO supply_items (supply_id, product_id, quantity, unit_price) "
            "VALUES (-1, :product, 1, 1)",
            {"product": self.product.id}, "23503",
        )
        self.session.add_all([
            Stock(warehouse_id=self.warehouse.id, product_id=self.product.id, quantity=5),
            SupplyItem(supply_id=self.supply.id, product_id=self.product.id, quantity=5, unit_price=Decimal("75")),
        ])
        self.session.flush()
        for table, record_id in (
            ("warehouses", self.warehouse.id), ("suppliers", self.supplier.id),
            ("products", self.product.id), ("supplies", self.supply.id),
        ):
            with self.subTest(table=table):
                self.assert_rejected(f"DELETE FROM {table} WHERE id = :id", {"id": record_id}, "23503")


if __name__ == "__main__":
    unittest.main()
