from datetime import datetime, timezone

from fastapi_users import exceptions
from fastapi_users_db_sqlalchemy import SQLAlchemyUserDatabase
from fastapi_users_db_sqlalchemy.access_token import SQLAlchemyAccessTokenDatabase
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from core.models import Role, User, UserSession


class UserDatabase(SQLAlchemyUserDatabase):
    async def create(self, create_dict):
        # Пользователь и его начальная роль сохраняются одной транзакцией.
        role = await self.session.scalar(select(Role).where(Role.code == "customer"))
        if role is None:
            raise RuntimeError("Перед регистрацией примените миграции ролей")
        user = User(**create_dict, roles=[role])
        self.session.add(user)
        try:
            await self.session.commit()
        except IntegrityError as error:
            await self.session.rollback()
            if error.orig.sqlstate == "23505":
                raise exceptions.UserAlreadyExists() from error
            raise
        await self.session.refresh(user)
        return user


class SessionDatabase(SQLAlchemyAccessTokenDatabase):
    async def get_by_token(self, token: str, max_age: datetime | None = None):
        statement = select(UserSession).where(
            UserSession.token == token,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > datetime.now(timezone.utc),
        )
        if max_age is not None:
            statement = statement.where(UserSession.created_at >= max_age)
        return await self.session.scalar(statement)

    async def delete(self, access_token: UserSession) -> None:
        # Logout отзывает сессию, сохраняя факт входа в БД.
        access_token.revoked_at = datetime.now(timezone.utc)
        await self.session.commit()
