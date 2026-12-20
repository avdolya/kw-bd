"""Проверки HTTP API на PostgreSQL. Изменения каждого теста откатываются.

Запуск из shop: python -m unittest discover -s tests -v
"""

import asyncio
import json
import socket
import threading
import time
import unittest
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from fastapi_users.password import PasswordHelper
import uvicorn

from core.models.db_helper import db_helper
from main import main_app
from api.dependencies.authentication import get_auth_session
from core.models import Role, User


class ApiTestCase(unittest.TestCase):
    authenticated = True

    @classmethod
    def setUpClass(cls):
        cls.listener = socket.socket()
        cls.listener.bind(("127.0.0.1", 0))
        cls.base_url = f"http://127.0.0.1:{cls.listener.getsockname()[1]}"
        cls.request_completed = threading.Event()

        async def test_app(scope, receive, send):
            cls.loop = asyncio.get_running_loop()
            try:
                await main_app(scope, receive, send)
            finally:
                if scope["type"] == "http":
                    cls.request_completed.set()

        cls.server = uvicorn.Server(uvicorn.Config(test_app, log_level="error"))
        cls.worker = threading.Thread(
            target=cls.server.run,
            kwargs={"sockets": [cls.listener]},
            daemon=True,
        )
        cls.worker.start()
        for _ in range(100):
            if cls.server.started:
                return
            if not cls.worker.is_alive():
                break
            time.sleep(0.05)
        cls.server.should_exit = True
        cls.worker.join(timeout=5)
        cls.listener.close()
        raise RuntimeError("Проверочный сервер не запустился")

    @classmethod
    def tearDownClass(cls):
        cls.server.should_exit = True
        cls.worker.join(timeout=5)
        cls.listener.close()

    def run_async(self, awaitable):
        async def run():
            return await awaitable
        return asyncio.run_coroutine_threadsafe(run(), self.loop).result(timeout=15)

    def scalar(self, statement, parameters=None):
        return self.run_async(self.connection.scalar(statement, parameters))

    def setUp(self):
        self.connection = self.run_async(db_helper.engine.connect())
        self.transaction = self.run_async(self.connection.begin())
        self.addCleanup(lambda: self.run_async(self.connection.close()))
        self.addCleanup(lambda: self.run_async(self.transaction.rollback()))
        self.prefix = f"test-{uuid4().hex}"
        self.password = f"password-{uuid4().hex}"
        self.admin_email = f"{self.prefix}@example.com"
        self.token = None

        async def test_session_getter():
            # Commit сервиса завершает savepoint, внешняя транзакция остаётся
            # открытой и откатывается после теста. Пользовательские данные целы.
            async with AsyncSession(
                bind=self.connection,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            ) as session:
                yield session

        main_app.dependency_overrides[db_helper.session_getter] = test_session_getter
        self.addCleanup(main_app.dependency_overrides.pop, db_helper.session_getter)

        async def auth_test_session_getter():
            # В тесте обе сессии используют одно соединение. Авторизация
            # присоединяется к внешней транзакции без собственного savepoint,
            # чтобы её закрытие не откатывало изменения бизнес-сессии.
            async with AsyncSession(
                bind=self.connection, expire_on_commit=False,
                join_transaction_mode="rollback_only",
            ) as session:
                yield session

        main_app.dependency_overrides[get_auth_session] = auth_test_session_getter
        self.addCleanup(main_app.dependency_overrides.pop, get_auth_session)

        async def seed_admin():
            async with AsyncSession(
                bind=self.connection, expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            ) as session:
                role = await session.scalar(select(Role).where(Role.code == "admin"))
                user = User(email=self.admin_email, hashed_password=PasswordHelper().hash(self.password), roles=[role])
                session.add(user)
                await session.commit()
                return user.id

        self.admin_id = self.run_async(seed_admin())
        if self.authenticated:
            status, result = self.request(
                "POST", "/auth/login",
                {"username": self.admin_email, "password": self.password},
                form=True, token=None,
            )
            self.assertEqual(status, 200, result)
            self.token = result["access_token"]

    def request(self, method, path, payload=None, *, form=False, token=...):
        self.request_completed.clear()
        data = None if payload is None else (urlencode(payload) if form else json.dumps(payload)).encode()
        headers = {"Content-Type": "application/x-www-form-urlencoded" if form else "application/json"}
        token = self.token if token is ... else token
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        request = Request(
            self.base_url + path,
            data=data,
            method=method,
            headers=headers,
        )
        try:
            response = urlopen(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            body = response.read()
            result = response.status, json.loads(body) if body else None
        # Ответ может уйти до закрытия зависимости. Перед следующим запросом
        # ждём освобождения сессии, поскольку тесты используют одно соединение.
        self.assertTrue(self.request_completed.wait(timeout=5))
        return result

