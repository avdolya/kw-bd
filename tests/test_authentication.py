from datetime import datetime, timezone

from sqlalchemy import text

from api_case import ApiTestCase
from core.authentication.strategy import hash_token


class AuthenticationTests(ApiTestCase):
    authenticated = False

    def register(self, suffix="customer"):
        email = f"{self.prefix}-{suffix}@example.com"
        status, user = self.request(
            "POST", "/auth/register", {"email": email, "password": self.password}, token=None
        )
        self.assertEqual(status, 201, user)
        return user

    def login(self, email):
        status, result = self.request(
            "POST", "/auth/login", {"username": email, "password": self.password},
            form=True, token=None,
        )
        self.assertEqual(status, 200, result)
        self.assertEqual(result["token_type"], "bearer")
        return result["access_token"]

    def execute(self, statement, parameters):
        return self.run_async(self.connection.execute(text(statement), parameters))

    def test_registration_login_hashed_password_and_session(self):
        user = self.register()
        self.assertEqual(user["role_codes"], ["customer"])
        self.assertFalse(user["is_superuser"])
        self.assertNotIn("hashed_password", user)
        stored_password = self.scalar(
            text("SELECT hashed_password FROM users WHERE id = :id"), {"id": user["id"]}
        )
        self.assertNotEqual(stored_password, self.password)
        self.assertTrue(stored_password.startswith("$argon2"))

        token = self.login(user["email"])
        status, current = self.request("GET", "/users/me", token=token)
        self.assertEqual(status, 200, current)
        self.assertEqual(current["id"], user["id"])
        session = self.execute(
            "SELECT token_hash, created_at, expires_at, revoked_at FROM user_sessions WHERE user_id = :id",
            {"id": user["id"]},
        ).one()
        self.assertEqual(session.token_hash, hash_token(token))
        self.assertNotEqual(session.token_hash, token)
        self.assertIsNone(session.revoked_at)
        self.assertGreater(session.expires_at, datetime.now(timezone.utc))
        self.assertLess((session.expires_at - session.created_at).total_seconds(), 3610)
        self.assertEqual(self.request("GET", "/users/me", token=None)[0], 401)
        self.assertEqual(self.request("GET", "/users/me", token="invalid-token")[0], 401)

    def test_registration_cannot_grant_privileges_and_rejects_bad_credentials(self):
        for extra in ({"is_superuser": True}, {"is_verified": True}, {"is_active": False},
                      {"roles": ["admin"]}, {"role_codes": ["admin"]}):
            with self.subTest(extra=extra):
                payload = {"email": f"{self.prefix}@example.com", "password": self.password} | extra
                self.assertEqual(self.request("POST", "/auth/register", payload, token=None)[0], 422)
        user = self.register()
        self.assertEqual(self.request("POST", "/auth/register", {
            "email": user["email"].upper(), "password": self.password,
        }, token=None)[0], 400)
        self.assertEqual(self.request("POST", "/auth/register", {
            "email": f"short-{self.prefix}@example.com", "password": "short",
        }, token=None)[0], 400)
        self.assertEqual(self.request("POST", "/auth/register", {
            "email": "invalid", "password": self.password,
        }, token=None)[0], 422)
        for email, password in ((user["email"], "incorrect"), ("absent@example.com", self.password)):
            self.assertEqual(self.request("POST", "/auth/login", {
                "username": email, "password": password,
            }, form=True, token=None)[0], 400)

    def test_logout_revokes_only_current_session(self):
        user = self.register()
        first = self.login(user["email"])
        second = self.login(user["email"])
        self.assertNotEqual(first, second)
        self.assertEqual(self.request("POST", "/auth/logout", token=first), (204, None))
        self.assertEqual(self.request("GET", "/users/me", token=first)[0], 401)
        self.assertEqual(self.request("GET", "/users/me", token=second)[0], 200)
        self.assertIsNotNone(self.scalar(
            text("SELECT revoked_at FROM user_sessions WHERE token_hash = :hash"),
            {"hash": hash_token(first)},
        ))

    def test_expired_session_and_inactive_user_cannot_access_api(self):
        user = self.register()
        token = self.login(user["email"])
        self.execute(
            "UPDATE user_sessions SET created_at = now() - interval '2 hours', "
            "expires_at = now() - interval '1 second' WHERE token_hash = :hash",
            {"hash": hash_token(token)},
        )
        self.assertEqual(self.request("GET", "/users/me", token=token)[0], 401)
        fresh = self.login(user["email"])
        self.execute("UPDATE users SET is_active = false WHERE id = :id", {"id": user["id"]})
        self.assertEqual(self.request("GET", "/users/me", token=fresh)[0], 401)
        self.assertEqual(self.request("POST", "/auth/login", {
            "username": user["email"], "password": self.password,
        }, form=True, token=None)[0], 400)

    def test_public_catalog_and_admin_only_writes(self):
        customer = self.register()
        token = self.login(customer["email"])
        self.assertEqual(self.request("GET", "/categories/", token=None)[0], 200)
        self.assertEqual(self.request("GET", "/products/", token=None)[0], 200)
        payload = {"name": self.prefix}
        self.assertEqual(self.request("POST", "/categories/", payload, token=None)[0], 401)
        self.assertEqual(self.request("POST", "/categories/", payload, token=token)[0], 403)

        admin_token = self.login(self.admin_email)
        status, category = self.request("POST", "/categories/", payload, token=admin_token)
        self.assertEqual(status, 201, category)
        for method, path, body in (
            ("PATCH", f"/categories/{category['id']}", {"name": "Новое имя"}),
            ("DELETE", f"/categories/{category['id']}", None),
            ("POST", "/products/", {"category_id": category["id"], "sku": self.prefix, "name": "Товар", "price": "1"}),
            ("POST", "/warehouses/", {"name": self.prefix, "address": "Адрес"}),
            ("POST", "/suppliers/", {"name": self.prefix, "inn": "1234567890"}),
        ):
            with self.subTest(method=method, path=path):
                self.assertEqual(self.request(method, path, body, token=token)[0], 403)

    def test_role_management_and_warehouse_access(self):
        customer = self.register()
        token = self.login(customer["email"])
        admin_token = self.login(self.admin_email)
        path = f"/users/{customer['id']}/roles"
        self.assertEqual(self.request("PUT", path, {"roles": ["admin"]}, token=None)[0], 401)
        self.assertEqual(self.request("PUT", path, {"roles": ["admin"]}, token=token)[0], 403)
        self.assertEqual(self.request("GET", "/roles/", token=token)[0], 403)
        status, roles = self.request("GET", "/roles/", token=admin_token)
        self.assertEqual(status, 200)
        self.assertEqual({role["code"] for role in roles}, {"customer", "admin", "warehouse_staff", "courier"})

        for code, expected in (("customer", 403), ("courier", 403), ("warehouse_staff", 200), ("admin", 200)):
            status, updated = self.request("PUT", path, {"roles": [code]}, token=admin_token)
            self.assertEqual(status, 200, updated)
            self.assertEqual(updated["role_codes"], [code])
            # Уже выданный токен видит новые роли без повторного входа.
            self.assertEqual(self.request("GET", "/users/me", token=token)[1]["role_codes"], [code])
            for resource in ("warehouses", "suppliers"):
                self.assertEqual(self.request("GET", f"/{resource}/", token=token)[0], expected)
            if code in ("courier", "warehouse_staff"):
                self.assertEqual(self.request("POST", "/categories/", {"name": self.prefix}, token=token)[0], 403)

        status, updated = self.request("PUT", path, {"roles": ["warehouse_staff", "courier"]}, token=admin_token)
        self.assertEqual(status, 200, updated)
        self.assertEqual(updated["role_codes"], ["courier", "warehouse_staff"])
        for payload in ({"roles": []}, {"roles": ["unknown"]}, {"roles": ["admin", "admin"]}):
            self.assertEqual(self.request("PUT", path, payload, token=admin_token)[0], 422)
        self.assertEqual(self.request("PUT", "/users/2147483647/roles", {"roles": ["courier"]}, token=admin_token)[0], 404)

    def test_removing_admin_role_takes_effect_for_existing_token(self):
        admin_token = self.login(self.admin_email)
        status, updated = self.request("PUT", f"/users/{self.admin_id}/roles", {
            "roles": ["customer"],
        }, token=admin_token)
        self.assertEqual(status, 200, updated)
        self.assertEqual(self.request("GET", "/roles/", token=admin_token)[0], 403)
        self.assertEqual(self.request("GET", "/users/me", token=admin_token)[0], 200)
