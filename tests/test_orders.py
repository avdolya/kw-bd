from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import text

from api_case import ApiTestCase


class OrderTests(ApiTestCase):
    def create(self, resource, **payload):
        status, value = self.request("POST", f"/{resource}/", payload)
        self.assertEqual(status, 201, value)
        return value

    def account(self, role=None):
        email = f"{uuid4().hex}@example.com"
        status, user = self.request("POST", "/auth/register", {
            "email": email, "password": self.password,
        }, token=None)
        self.assertEqual(status, 201, user)
        if role:
            self.assertEqual(self.request("PUT", f"/users/{user['id']}/roles", {"roles": [role]})[0], 200)
        status, login = self.request("POST", "/auth/login", {
            "username": email, "password": self.password,
        }, form=True, token=None)
        self.assertEqual(status, 200, login)
        return user["id"], login["access_token"]

    def address(self, token):
        self.assertEqual(self.request("PUT", "/customers/me", {"full_name": "Покупатель"}, token=token)[0], 200)
        status, address = self.request("POST", "/addresses/", {"address": "Москва, 1"}, token=token)
        self.assertEqual(status, 201, address)
        return address["id"]

    def setUp(self):
        super().setUp()
        self.category = self.create("categories", name=self.prefix)
        self.product = self.create("products", name="Чай", sku=self.prefix,
                                   category_id=self.category["id"], price="120.50")
        self.warehouse = self.create("warehouses", name=self.prefix, address="Склад")
        self.supplier = self.create("suppliers", name=self.prefix, inn=f"{uuid4().int % 10**10:010d}")
        self.supply = self.create("supplies", document_number=self.prefix,
                                  supplier_id=self.supplier["id"], warehouse_id=self.warehouse["id"],
                                  items=[{"product_id": self.product["id"], "quantity": 3, "unit_price": "10"}])
        self.customer, self.buyer = self.account()
        self.address_id = self.address(self.buyer)

    def checkout(self, quantity=2, token=None, address_id=None):
        return self.request("POST", "/orders/", {
            "address_id": address_id or self.address_id,
            "items": [{"product_id": self.product["id"], "quantity": quantity}],
        }, token=token or self.buyer)

    def stock(self):
        result = self.run_async(self.connection.execute(text(
            "SELECT quantity,reserved FROM stock WHERE warehouse_id=:warehouse AND product_id=:product"
        ), {"warehouse": self.warehouse["id"], "product": self.product["id"]}))
        return tuple(result.one())

    def test_delivery_lifecycle_prices_permissions_and_audit(self):
        code, order = self.checkout()
        self.assertEqual(code, 201, order)
        self.assertEqual(order["total"], "241.00")
        self.assertEqual(self.stock(), (3, 2))
        path = f"/orders/{order['id']}"
        self.assertEqual(self.request("PATCH", f"/products/{self.product['id']}", {"price": "800"})[0], 200)
        self.assertEqual(self.request("GET", path, token=self.buyer)[1]["total"], "241.00")
        self.assertEqual(self.request("PATCH", f"/addresses/{self.address_id}", {"address": "Москва, 2"}, token=self.buyer)[0], 200)
        self.assertEqual(self.request("GET", path, token=self.buyer)[1]["shipping_address"], "Москва, 1")
        self.assertEqual(self.request("DELETE", f"/addresses/{self.address_id}", token=self.buyer)[0], 409)
        self.assertEqual(self.request("POST", path + "/hand")[0], 409)
        self.assertEqual(self.request("POST", path + "/pay", {"success": False}, token=self.buyer)[1]["status"], "awaiting_payment")
        self.assertEqual(self.request("POST", path + "/pay", token=self.buyer)[1]["status"], "paid")
        self.assertEqual(self.request("POST", path + "/cancel", token=self.buyer)[0], 409)
        courier_id, courier = self.account("courier")
        _, other = self.account("courier")
        self.assertEqual(self.request("PUT", path + "/courier", {"courier_id": courier_id})[0], 200)
        self.assertEqual(self.request("POST", path + "/hand")[1]["status"], "in_delivery")
        self.assertEqual(self.request("POST", path + "/hand")[0], 200)
        self.assertEqual(self.stock(), (1, 0))
        self.assertEqual(self.request("POST", path + "/deliver", token=other)[0], 404)
        code, delivered = self.request("POST", path + "/deliver", token=courier)
        self.assertEqual(code, 200, delivered)
        self.assertEqual(delivered["status"], "delivered")
        self.assertEqual(self.request("POST", path + "/deliver", token=courier), (200, delivered))
        self.assertEqual(self.scalar(text(
            "SELECT actor_id FROM audit_log WHERE entity='orders' AND row_id=:id ORDER BY id DESC LIMIT 1"
        ), {"id": order["id"]}), courier_id)
        self.assertEqual(self.scalar(text(
            "SELECT actor_id FROM audit_log WHERE entity='supplies' AND row_id=:id ORDER BY id DESC LIMIT 1"
        ), {"id": self.supply["id"]}), self.admin_id)

    def test_cancel_releases_stock_and_failed_checkout_saves_nothing(self):
        _, other = self.account()
        self.assertEqual(self.checkout(token=other)[0], 404)
        self.assertEqual(self.checkout(quantity=4)[0], 409)
        self.assertEqual(self.stock(), (3, 0))
        self.assertEqual(self.request("GET", "/orders/", token=self.buyer), (200, []))
        code, order = self.checkout()
        self.assertEqual(code, 201, order)
        path = f"/orders/{order['id']}/cancel"
        self.assertEqual(self.request("POST", path, token=self.buyer)[1]["status"], "cancelled")
        self.assertEqual(self.request("POST", path, token=self.buyer)[0], 200)
        self.assertEqual(self.stock(), (3, 0))

    def test_reports_use_controlled_values(self):
        code, order = self.checkout()
        self.assertEqual(code, 201, order)
        self.assertEqual(self.request("POST", f"/orders/{order['id']}/pay", token=self.buyer)[0], 200)
        day = datetime.now(timezone.utc).date()
        period = f"start_date={day}&end_date={day}"
        self.assertEqual(self.request("GET", f"/reports/availability?ref_id={self.category['id']}")[1][0]["available"], 1)
        code, rows = self.request("GET", f"/reports/supplier_receipts?{period}&limit=100")
        self.assertEqual(code, 200, rows)
        row = next(r for r in rows if r["id"] == self.supplier["id"])
        self.assertEqual((row["units"], Decimal(str(row["cost"]))), (3, Decimal(30)))
        code, series = self.request("GET", f"/reports/daily_sales?{period}")
        self.assertEqual(code, 200, series)
        # Compare the report with all paid orders for the UTC day in this database.
        total = self.scalar(text(
            "SELECT SUM(quantity*unit_price) FROM order_items JOIN payments USING (order_id) "
            "WHERE (paid_at AT TIME ZONE 'UTC')::date=:day"
        ), {"day": day})
        self.assertEqual(Decimal(str(series[0]["running_revenue"])), total)
        for report in ("customer_orders", "courier_workload", "unsold_products", "awaiting_dispatch", "stock_coverage"):
            code, rows = self.request("GET", f"/reports/{report}?{period}&ref_id={self.customer}")
            self.assertEqual(code, 200, (report, rows))
        self.assertEqual(self.request("POST", "/reports/daily-sales/refresh")[0], 204)
        code, snapshot = self.request("GET", "/reports/daily-sales/snapshot")
        self.assertEqual(code, 200, snapshot)
        self.assertEqual(Decimal(str(next(r for r in snapshot if r["day"] == str(day))["revenue"])), total)
