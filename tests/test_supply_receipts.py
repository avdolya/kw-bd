from decimal import Decimal
from urllib.parse import urlencode
from uuid import uuid4

from sqlalchemy import text

from api_case import ApiTestCase


class SupplyReceiptTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        category = self.create("categories", {"name": self.prefix})
        self.warehouse = self.create("warehouses", {"name": self.prefix, "address": "Адрес склада"})
        self.supplier = self.create("suppliers", {
            "name": self.prefix, "inn": f"{uuid4().int % 10**10:010d}",
        })
        self.products = [self.create("products", {
            "category_id": category["id"], "sku": f"{self.prefix}-{number}",
            "name": f"Товар {number}", "price": "100.00",
        }) for number in (1, 2)]

    def create(self, resource, payload, **kwargs):
        status, result = self.request("POST", f"/{resource}/", payload, **kwargs)
        self.assertEqual(status, 201, result)
        return result

    def payload(self):
        return {
            "document_number": f"{self.prefix}-{uuid4().hex}",
            "supplier_id": self.supplier["id"],
            "warehouse_id": self.warehouse["id"],
            "items": [
                {"product_id": self.products[0]["id"], "quantity": 5, "unit_price": "70.30"},
                {"product_id": self.products[1]["id"], "quantity": 2, "unit_price": "80.25"},
            ],
        }

    def count_documents(self):
        return self.scalar(text("SELECT count(*) FROM supplies WHERE supplier_id = :id"), {"id": self.supplier["id"]})

    def count_lines(self):
        return self.scalar(text(
            "SELECT count(*) FROM supply_items si JOIN supplies s ON s.id = si.supply_id "
            "WHERE s.supplier_id = :id"
        ), {"id": self.supplier["id"]})

    def test_create_and_read_document_with_exact_purchase_prices(self):
        supply = self.create("supplies", self.payload() | {"supply_date": "2026-01-15"})
        self.assertEqual(supply["status"], "received")
        self.assertIsNotNone(supply["received_at"])
        self.assertEqual(supply["supply_date"], "2026-01-15")
        self.assertEqual(supply["supplier_id"], self.supplier["id"])
        self.assertEqual(supply["warehouse_id"], self.warehouse["id"])
        self.assertEqual([item["quantity"] for item in supply["items"]], [5, 2])
        self.assertEqual(Decimal(supply["items"][0]["unit_price"]), Decimal("70.30"))
        path = f"/supplies/{supply['id']}"
        self.assertEqual(self.request("GET", path), (200, supply))
        self.assertEqual(self.count_documents(), 1)
        self.assertEqual(self.count_lines(), 2)

        self.assertEqual(self.request("PATCH", f"/products/{self.products[0]['id']}", {"price": "200"})[0], 200)
        self.assertEqual(self.request("GET", path), (200, supply))
        self.assertEqual(self.request("GET", "/supplies/2147483647")[0], 404)

    def test_receipt_increases_stock_without_changing_reserved(self):
        self.run_async(self.connection.execute(text(
            "INSERT INTO stock (warehouse_id, product_id, quantity, reserved) VALUES (:warehouse, :product, 10, 3)"
        ), {"warehouse": self.warehouse["id"], "product": self.products[0]["id"]}))
        self.create("supplies", self.payload())
        result = self.run_async(self.connection.execute(text(
            "SELECT product_id, quantity, reserved FROM stock WHERE warehouse_id = :id ORDER BY product_id"
        ), {"id": self.warehouse["id"]}))
        self.assertEqual(result.all(), [(self.products[0]["id"], 15, 3), (self.products[1]["id"], 2, 0)])

    def test_nonempty_receipt_and_default_document_date(self):
        payload = self.payload()
        for items in (None, []):
            invalid = dict(payload)
            if items is None:
                invalid.pop("items")
            else:
                invalid["items"] = items
            self.assertEqual(self.request("POST", "/supplies/", invalid)[0], 422)
        supply = self.create("supplies", payload)
        self.assertEqual(supply["status"], "received")
        self.assertEqual(supply["supply_date"], str(self.scalar(text("SELECT CURRENT_DATE"))))
        self.assertEqual(self.request("GET", f"/supplies/{supply['id']}"), (200, supply))

    def test_invalid_second_product_rolls_back_document_and_all_lines(self):
        payload = self.payload()
        payload["items"][1]["product_id"] = 2147483647
        status, result = self.request("POST", "/supplies/", payload)
        self.assertEqual(status, 422, result)
        self.assertEqual(result["detail"], "Указанный товар не существует")
        self.assertEqual(self.count_documents(), 0)
        self.assertEqual(self.count_lines(), 0)
        for field in ("supplier_id", "warehouse_id"):
            with self.subTest(field=field):
                self.assertEqual(self.request("POST", "/supplies/", self.payload() | {field: 2147483647})[0], 422)
                self.assertEqual(self.count_documents(), 0)
        self.create("supplies", self.payload())
        self.assertEqual(self.count_documents(), 1)
        self.assertEqual(self.count_lines(), 2)

    def test_input_validation_and_no_client_side_receipt(self):
        for field, value in (("quantity", 0), ("quantity", -1), ("quantity", 2147483648),
                             ("unit_price", "-0.01"), ("unit_price", "1.001"),
                             ("unit_price", "NaN"), ("product_id", 0)):
            with self.subTest(field=field, value=value):
                payload = self.payload()
                payload["items"][0][field] = value
                self.assertEqual(self.request("POST", "/supplies/", payload)[0], 422)
        payload = self.payload()
        payload["items"].append(dict(payload["items"][0]))
        self.assertEqual(self.request("POST", "/supplies/", payload)[0], 422)
        for extra in ({"status": "received"}, {"received_at": "2026-01-01T10:00:00Z"},
                      {"supplier_id": None}, {"warehouse_id": 0}, {"items": None},
                      {"supply_date": "invalid-date"}):
            with self.subTest(extra=extra):
                self.assertEqual(self.request("POST", "/supplies/", self.payload() | extra)[0], 422)
        self.assertEqual(self.count_documents(), 0)

    def test_document_number_is_required_and_cannot_be_blank(self):
        for value in (None, "", "   ", "x" * 101):
            self.assertEqual(self.request("POST", "/supplies/", self.payload() | {"document_number": value})[0], 422)
        payload = self.payload()
        payload.pop("document_number")
        self.assertEqual(self.request("POST", "/supplies/", payload)[0], 422)

    def test_repeat_is_idempotent_and_changed_document_is_conflict(self):
        payload = self.payload()
        payload["document_number"] = f"  {payload['document_number']}  "
        supply = self.create("supplies", payload)
        self.assertEqual(supply["document_number"], payload["document_number"].strip())
        self.assertEqual(self.request("POST", "/supplies/", payload), (200, supply))
        reordered = payload | {"items": list(reversed(payload["items"]))}
        self.assertEqual(self.request("POST", "/supplies/", reordered), (200, supply))
        changed = payload | {"items": [dict(item) for item in payload["items"]]}
        changed["items"][0]["quantity"] += 1
        self.assertEqual(self.request("POST", "/supplies/", changed)[0], 409)
        self.assertEqual(self.request("POST", "/supplies/", payload | {"supply_date": "2000-01-01"})[0], 409)
        self.assertEqual(self.count_documents(), 1)
        self.assertEqual(self.count_lines(), 2)
        self.assertEqual(self.scalar(text(
            "SELECT quantity FROM stock WHERE warehouse_id = :warehouse AND product_id = :product"
        ), {"warehouse": self.warehouse["id"], "product": self.products[0]["id"]}), 5)

        other = self.create("suppliers", {"name": self.prefix, "inn": f"{uuid4().int % 10**10:010d}"})
        self.create("supplies", payload | {"supplier_id": other["id"]})
        self.assertEqual(self.scalar(text(
            "SELECT quantity FROM stock WHERE warehouse_id = :warehouse AND product_id = :product"
        ), {"warehouse": self.warehouse["id"], "product": self.products[0]["id"]}), 10)

    def test_error_after_first_stock_change_rolls_back_everything(self):
        parameters = {"warehouse": self.warehouse["id"], "product": self.products[1]["id"]}
        self.run_async(self.connection.execute(text(
            "INSERT INTO stock (warehouse_id, product_id, quantity, reserved) VALUES (:warehouse, :product, 2147483647, 0)"
        ), parameters))
        payload = self.payload()
        self.assertEqual(self.request("POST", "/supplies/", payload)[0], 422)
        self.assertEqual(self.count_documents(), 0)
        self.assertEqual(self.count_lines(), 0)
        result = self.run_async(self.connection.execute(text(
            "SELECT product_id, quantity FROM stock WHERE warehouse_id = :warehouse"
        ), {"warehouse": self.warehouse["id"]}))
        self.assertEqual(result.all(), [(self.products[1]["id"], 2147483647)])
        # После отката тот же номер можно корректно принять заново.
        self.run_async(self.connection.execute(text(
            "UPDATE stock SET quantity = 0 WHERE warehouse_id = :warehouse AND product_id = :product"
        ), parameters))
        self.create("supplies", payload)

    def test_list_filters_sorting_and_pagination(self):
        supplies = [self.create("supplies", self.payload() | {"supply_date": f"2026-01-0{day}"}) for day in (1, 2, 3)]
        other_warehouse = self.create("warehouses", {"name": f"{self.prefix}-other", "address": "Другой адрес"})
        self.create("supplies", self.payload() | {"warehouse_id": other_warehouse["id"], "supply_date": "2026-01-02"})
        other_supplier = self.create("suppliers", {"name": self.prefix, "inn": f"{uuid4().int % 10**10:010d}"})
        self.create("supplies", self.payload() | {"supplier_id": other_supplier["id"], "supply_date": "2026-01-02"})

        query = urlencode({
            "supplier_id": self.supplier["id"], "warehouse_id": self.warehouse["id"],
            "status": "received", "date_from": "2026-01-01", "date_to": "2026-01-03",
            "sort_by": "supply_date", "sort_order": "desc", "limit": 1, "offset": 1,
        })
        status, result = self.request("GET", f"/supplies/?{query}")
        self.assertEqual(status, 200)
        self.assertEqual(result, [{key: value for key, value in supplies[1].items() if key != "items"}])
        query = urlencode({"supplier_id": self.supplier["id"], "status": "draft"})
        self.assertEqual(self.request("GET", f"/supplies/?{query}"), (200, []))
        for query in ("date_from=2026-02-01&date_to=2026-01-01", "status=unknown",
                      "supplier_id=0", "warehouse_id=0", "limit=101", "offset=-1", "sort_by=items"):
            with self.subTest(query=query):
                self.assertEqual(self.request("GET", f"/supplies/?{query}")[0], 422)

    def test_access_for_admin_staff_customer_courier_and_anonymous(self):
        supply = self.create("supplies", self.payload())
        email = f"{self.prefix}-staff@example.com"
        status, user = self.request("POST", "/auth/register", {"email": email, "password": self.password}, token=None)
        self.assertEqual(status, 201)
        status, login = self.request("POST", "/auth/login", {
            "username": email, "password": self.password,
        }, token=None, form=True)
        self.assertEqual(status, 200)
        token = login["access_token"]
        for method, path, body in (("GET", "/supplies/", None),
                                   ("GET", f"/supplies/{supply['id']}", None),
                                   ("POST", "/supplies/", self.payload())):
            self.assertEqual(self.request(method, path, body, token=None)[0], 401)
            self.assertEqual(self.request(method, path, body, token=token)[0], 403)

        role_path = f"/users/{user['id']}/roles"
        self.assertEqual(self.request("PUT", role_path, {"roles": ["warehouse_staff"]})[0], 200)
        self.create("supplies", self.payload(), token=token)
        self.assertEqual(self.request("GET", "/supplies/", token=token)[0], 200)
        self.assertEqual(self.request("GET", f"/supplies/{supply['id']}", token=token)[0], 200)
        self.assertEqual(self.request("PUT", role_path, {"roles": ["courier"]})[0], 200)
        self.assertEqual(self.request("GET", "/supplies/", token=token)[0], 403)
        self.assertEqual(self.request("POST", "/supplies/", self.payload(), token=token)[0], 403)
