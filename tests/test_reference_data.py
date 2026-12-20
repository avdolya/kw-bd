from decimal import Decimal
from urllib.parse import urlencode
from uuid import uuid4

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from api_case import ApiTestCase


class ReferenceDataApiTests(ApiTestCase):
    def create(self, resource, payload):
        status, result = self.request("POST", f"/{resource}/", payload)
        self.assertEqual(status, 201, result)
        return result

    def category(self, suffix="category"):
        return self.create("categories", {"name": f"{self.prefix}-{suffix}"})

    def product(self, category_id, suffix="sku", price="123.45"):
        return self.create("products", {
            "category_id": category_id,
            "sku": f"{self.prefix}-{suffix}",
            "name": f"{self.prefix}-{suffix}",
            "description": "Описание товара",
            "price": price,
        })

    def inn(self):
        return f"{uuid4().int % 10**10:010d}"

    def test_product_crud_partial_update_and_category_restriction(self):
        category = self.category()
        product = self.product(category["id"])
        path = f"/products/{product['id']}"
        self.assertEqual(Decimal(product["price"]), Decimal("123.45"))
        self.assertEqual(self.request("GET", path), (200, product))

        status, updated = self.request("PATCH", path, {"description": None, "price": "987.65"})
        self.assertEqual(status, 200, updated)
        self.assertIsNone(updated["description"])
        self.assertEqual(updated["sku"], product["sku"])
        self.assertEqual(Decimal(updated["price"]), Decimal("987.65"))

        # Нельзя удалить категорию, пока на неё ссылается товар.
        self.assertEqual(self.request("DELETE", f"/categories/{category['id']}")[0], 409)
        self.assertEqual(self.request("GET", f"/categories/{category['id']}")[0], 200)
        self.assertEqual(self.request("DELETE", path), (204, None))
        self.assertEqual(self.request("GET", path)[0], 404)
        self.assertEqual(self.request("DELETE", path)[0], 404)
        self.assertEqual(self.request("PATCH", path, {"price": "1.00"})[0], 404)
        self.assertEqual(self.request("DELETE", f"/categories/{category['id']}")[0], 204)

    def test_product_conflicts_and_missing_category_rollback(self):
        category = self.category()
        first = self.product(category["id"], "first")
        second = self.product(category["id"], "second")
        payload = {key: value for key, value in first.items() if key != "id"}
        self.assertEqual(self.request("POST", "/products/", payload)[0], 409)

        path = f"/products/{second['id']}"
        self.assertEqual(self.request("PATCH", path, {"sku": first["sku"]})[0], 409)
        self.assertEqual(self.request("GET", path), (200, second))

        missing = self.category("deleted")
        self.assertEqual(self.request("DELETE", f"/categories/{missing['id']}")[0], 204)
        payload.update(category_id=missing["id"], sku=f"{self.prefix}-missing")
        self.assertEqual(self.request("POST", "/products/", payload)[0], 422)
        self.assertEqual(self.request("PATCH", path, {"category_id": missing["id"]})[0], 422)
        self.assertEqual(self.request("GET", path), (200, second))
        self.product(category["id"], "after-conflicts")

    def test_product_filters_sorting_and_pagination(self):
        category = self.category()
        other = self.category("other")
        products = [
            self.product(category["id"], suffix, price)
            for suffix, price in (("first", "100.10"), ("second", "200.20"), ("third", "300.30"))
        ]
        self.product(other["id"], "other", "200.20")
        query = urlencode({
            "category_id": category["id"], "min_price": "150.00", "max_price": "350.00",
            "sort_by": "price", "sort_order": "desc", "limit": 1, "offset": 1,
        })
        self.assertEqual(self.request("GET", f"/products/?{query}"), (200, [products[1]]))
        query = urlencode({"category_id": category["id"], "sort_by": "id", "limit": 2, "offset": 1})
        self.assertEqual(self.request("GET", f"/products/?{query}"), (200, products[1:]))
        for query in ("min_price=2&max_price=1", "min_price=-1", "min_price=NaN",
                      "category_id=0", "sort_by=sku", "limit=101", "offset=-1"):
            with self.subTest(query=query):
                self.assertEqual(self.request("GET", f"/products/?{query}")[0], 422)

    def test_product_rejects_invalid_values_without_changing_record(self):
        category = self.category()
        valid = {"category_id": category["id"], "sku": self.prefix, "name": "Товар", "price": "1.25"}
        for change in ({"sku": " "}, {"name": " "}, {"price": "-0.01"},
                       {"price": "0.001"}, {"price": "10000000000.00"},
                       {"price": "NaN"}, {"category_id": 0}, {"unknown": True}):
            with self.subTest(change=change):
                self.assertEqual(self.request("POST", "/products/", valid | change)[0], 422)

        product = self.product(category["id"])
        path = f"/products/{product['id']}"
        for change in ({}, {"name": None}, {"category_id": None}, {"price": None},
                       {"sku": None}, {"price": "-1"}, {"unknown": True}):
            with self.subTest(change=change):
                self.assertEqual(self.request("PATCH", path, change)[0], 422)
        self.assertEqual(self.request("GET", path), (200, product))

    def test_warehouse_crud_duplicate_and_partial_update(self):
        payload = {"name": f"{self.prefix}-warehouse", "address": "Москва, Складская, 1"}
        warehouse = self.create("warehouses", payload)
        other = self.create("warehouses", payload | {"name": f"{self.prefix}-other"})
        path = f"/warehouses/{warehouse['id']}"
        self.assertEqual(self.request("GET", path), (200, warehouse))
        self.assertEqual(self.request("POST", "/warehouses/", payload)[0], 409)
        self.assertEqual(self.request("PATCH", path, {"name": other["name"]})[0], 409)
        self.assertEqual(self.request("GET", path), (200, warehouse))

        status, updated = self.request("PATCH", path, {"address": "  Новый адрес  "})
        self.assertEqual(status, 200)
        self.assertEqual(updated["address"], "Новый адрес")
        self.assertEqual(updated["name"], warehouse["name"])
        self.assertEqual(self.request("DELETE", path), (204, None))
        self.assertEqual(self.request("GET", path)[0], 404)
        self.assertEqual(self.request("PATCH", path, {"name": "Новое имя"})[0], 404)
        self.assertEqual(self.request("DELETE", path)[0], 404)

        for invalid in ({}, payload | {"address": " "}, payload | {"name": " "}):
            self.assertEqual(self.request("POST", "/warehouses/", invalid)[0], 422)
        for invalid in ({}, {"address": None}, {"name": None}):
            self.assertEqual(self.request("PATCH", f"/warehouses/{other['id']}", invalid)[0], 422)

        query = urlencode({"sort_order": "desc", "limit": 1})
        self.assertEqual(self.request("GET", f"/warehouses/?{query}"), (200, [other]))
        self.assertEqual(self.request("GET", "/warehouses/?sort_by=address")[0], 422)

    def test_supplier_crud_filter_and_duplicate_inn(self):
        payload = {"name": f"{self.prefix}-supplier", "inn": self.inn(), "contact_info": "Телефон: 123"}
        supplier = self.create("suppliers", payload)
        other = self.create("suppliers", payload | {"inn": self.inn()})
        path = f"/suppliers/{supplier['id']}"
        self.assertEqual(self.request("GET", path), (200, supplier))
        self.assertEqual(self.request("POST", "/suppliers/", payload)[0], 409)
        self.assertEqual(self.request("PATCH", path, {"inn": other["inn"]})[0], 409)
        self.assertEqual(self.request("GET", path), (200, supplier))
        query = urlencode({"inn": supplier["inn"], "sort_by": "inn", "sort_order": "desc"})
        self.assertEqual(self.request("GET", f"/suppliers/?{query}"), (200, [supplier]))

        status, updated = self.request("PATCH", path, {"contact_info": None})
        self.assertEqual(status, 200)
        self.assertEqual(updated, supplier | {"contact_info": None})
        self.assertEqual(self.request("DELETE", path), (204, None))
        self.assertEqual(self.request("GET", path)[0], 404)
        self.assertEqual(self.request("DELETE", path)[0], 404)
        self.assertEqual(self.request("PATCH", path, {"name": "Другое имя"})[0], 404)
        for invalid in ({"inn": "123"}, {"inn": "12345678901"}, {"inn": "abcdefghij"}, {"name": " "}):
            self.assertEqual(self.request("POST", "/suppliers/", payload | invalid)[0], 422)
        for invalid in ({}, {"inn": None}, {"name": None}):
            self.assertEqual(self.request("PATCH", f"/suppliers/{other['id']}", invalid)[0], 422)
        self.assertEqual(self.request("GET", "/suppliers/?inn=123")[0], 422)

    def test_postgresql_constraints_work_without_pydantic(self):
        category = self.category()
        statements = [
            ("INSERT INTO products (category_id, sku, name, price) VALUES (:id, :sku, 'Товар', -1)",
             {"id": category["id"], "sku": self.prefix}),
            ("INSERT INTO suppliers (name, inn) VALUES ('Поставщик', '123')", {}),
            ("INSERT INTO warehouses (name, address) VALUES (:name, '   ')", {"name": self.prefix}),
        ]
        for statement, parameters in statements:
            with self.subTest(statement=statement):
                async def invalid_insert():
                    async with self.connection.begin_nested():
                        await self.connection.execute(text(statement), parameters)
                with self.assertRaises(IntegrityError) as error:
                    self.run_async(invalid_insert())
                self.assertEqual(error.exception.orig.sqlstate, "23514")
