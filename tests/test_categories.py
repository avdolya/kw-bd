from urllib.parse import urlencode

from sqlalchemy import text

from api_case import ApiTestCase


class CategoryApiTests(ApiTestCase):
    def create(self, suffix):
        status, category = self.request(
            "POST", "/categories/", {"name": f"{self.prefix}-{suffix}"}
        )
        self.assertEqual(status, 201, category)
        return category

    def test_create_read_update_delete_and_missing_record(self):
        category = self.create("initial")
        path = f"/categories/{category['id']}"
        self.assertEqual(self.request("GET", path), (200, category))

        name = f"{self.prefix}-renamed"
        self.assertEqual(
            self.request("PATCH", path, {"name": f"  {name}  "}),
            (200, {"id": category["id"], "name": name}),
        )
        self.assertEqual(self.request("GET", path)[1]["name"], name)
        self.assertEqual(self.request("DELETE", path), (204, None))
        self.assertEqual(self.request("GET", path)[0], 404)
        self.assertEqual(self.request("PATCH", path, {"name": name})[0], 404)
        self.assertEqual(self.request("DELETE", path)[0], 404)

    def test_duplicate_create_and_update_rollback(self):
        first = self.create("first")
        second = self.create("second")
        self.assertEqual(
            self.request("POST", "/categories/", {"name": first["name"]})[0], 409
        )
        self.assertEqual(
            self.request("PATCH", f"/categories/{second['id']}", {"name": first["name"]})[0],
            409,
        )
        self.assertEqual(
            self.request("GET", f"/categories/{second['id']}"), (200, second)
        )
        self.create("after-conflict")

    def test_sorting_and_pagination(self):
        created = [self.create(suffix) for suffix in ("alpha", "beta", "gamma")]
        # Учитываем существующие категории: тест не требует пустой базы.
        preceding = self.scalar(
            text("SELECT count(*) FROM categories WHERE name > :name"),
            {"name": created[2]["name"]},
        )
        query = urlencode({
            "sort_by": "name",
            "sort_order": "desc",
            "limit": 1,
            "offset": preceding + 1,
        })
        self.assertEqual(self.request("GET", f"/categories/?{query}"), (200, [created[1]]))

        query = urlencode({"sort_by": "id", "sort_order": "desc", "limit": 3})
        self.assertEqual(self.request("GET", f"/categories/?{query}"), (200, created[::-1]))

    def test_invalid_names_ids_and_query_parameters(self):
        for payload in ({}, {"name": ""}, {"name": "   "}, {"name": "x" * 101},
                        {"name": None}, {"name": 42}, {"name": "x", "id": 1}):
            with self.subTest(payload=payload):
                self.assertEqual(self.request("POST", "/categories/", payload)[0], 422)
        category = self.create("valid")
        path = f"/categories/{category['id']}"
        self.assertEqual(self.request("PATCH", path, {"name": " "})[0], 422)
        self.assertEqual(self.request("GET", path), (200, category))
        for path in ("/categories/0", "/categories/-1", "/categories/no-id",
                     "/categories/?limit=0", "/categories/?limit=101",
                     "/categories/?offset=-1", "/categories/?sort_by=password",
                     "/categories/?sort_order=invalid"):
            with self.subTest(path=path):
                self.assertEqual(self.request("GET", path)[0], 422)


if __name__ == "__main__":
    unittest.main()
