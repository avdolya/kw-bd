"""Создание администратора с локального терминала, без паролей в аргументах."""

import argparse
import asyncio
from getpass import getpass

from fastapi_users.password import PasswordHelper
from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from core.models import Role, User
from core.models.db_helper import db_helper


async def create_admin(email: str, password: str) -> None:
    async with db_helper.session_factory() as session:
        async with session.begin():
            existing = await session.scalar(select(User.id).where(func.lower(User.email) == email.lower()))
            if existing is not None:
                raise ValueError("Пользователь с таким email уже существует")
            role = await session.scalar(select(Role).where(Role.code == "admin"))
            if role is None:
                raise ValueError("Сначала примените миграции: alembic upgrade head")
            session.add(User(
                email=email,
                hashed_password=PasswordHelper().hash(password),
                roles=[role],
            ))


def main() -> None:
    parser = argparse.ArgumentParser(description="Создать администратора магазина")
    parser.add_argument("--email", required=True)
    arguments = parser.parse_args()
    try:
        email = str(TypeAdapter(EmailStr).validate_python(arguments.email))
    except ValidationError:
        parser.error("Некорректный email")
    password = getpass("Пароль (8–128 символов): ")
    if not 8 <= len(password) <= 128:
        parser.error("Пароль должен содержать от 8 до 128 символов")
    if password != getpass("Повторите пароль: "):
        parser.error("Пароли не совпадают")

    async def run():
        try:
            await create_admin(email, password)
        finally:
            await db_helper.dispose()

    try:
        asyncio.run(run())
    except ValueError as error:
        parser.error(str(error))
    except IntegrityError:
        parser.error("Пользователь с таким email уже существует")
    print("Администратор создан. Вход доступен через /auth/login.")


if __name__ == "__main__":
    main()
