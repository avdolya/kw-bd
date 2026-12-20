from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi_users import FastAPIUsers
from fastapi_users.authentication import AuthenticationBackend, BearerTransport
from sqlalchemy.ext.asyncio import AsyncSession

from core.authentication.database import SessionDatabase, UserDatabase
from core.authentication.strategy import HashedDatabaseStrategy
from core.authentication.user_manager import UserManager
from core.config import settings
from core.models import User, UserSession
from core.models.db_helper import db_helper


async def get_auth_session():
    # Отдельная сессия авторизации: её SELECT не начинает транзакцию
    # в сессии бизнес-операции, где сервис использует session.begin().
    async for session in db_helper.session_getter():
        yield session


async def get_user_db(session: Annotated[AsyncSession, Depends(get_auth_session)]):
    yield UserDatabase(session, User)


async def get_user_manager(user_db: Annotated[UserDatabase, Depends(get_user_db)]):
    yield UserManager(user_db)


async def get_session_db(session: Annotated[AsyncSession, Depends(get_auth_session)]):
    yield SessionDatabase(session, UserSession)


def get_strategy(database: Annotated[SessionDatabase, Depends(get_session_db)]):
    return HashedDatabaseStrategy(database, lifetime_seconds=settings.auth_session_ttl_seconds)


bearer_transport = BearerTransport(tokenUrl="auth/login")
authentication_backend = AuthenticationBackend(
    name="database", transport=bearer_transport, get_strategy=get_strategy
)
fastapi_users = FastAPIUsers[User, int](get_user_manager, [authentication_backend])
current_active_user = fastapi_users.current_user(active=True)


async def require_admin(user: Annotated[User, Depends(current_active_user)]) -> User:
    if "admin" not in user.role_codes:
        raise HTTPException(status_code=403, detail="Требуется роль администратора")
    return user


async def require_warehouse_access(user: Annotated[User, Depends(current_active_user)]) -> User:
    if not {"admin", "warehouse_staff"}.intersection(user.role_codes):
        raise HTTPException(status_code=403, detail="Требуется доступ сотрудника склада")
    return user
