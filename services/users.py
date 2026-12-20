from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.models import Role, User


class UserNotFoundError(Exception):
    pass


async def change_roles(session: AsyncSession, user_id: int, role_codes: list[str]) -> User:
    async with session.begin():
        # Два назначения ролей одному пользователю выполняются последовательно.
        user = await session.get(User, user_id, with_for_update=True)
        if user is None:
            raise UserNotFoundError("Пользователь не найден")
        roles = list((await session.scalars(select(Role).where(Role.code.in_(role_codes)))).all())
        if len(roles) != len(role_codes):
            raise ValueError("Указана неизвестная роль")
        user.roles = roles
    return user
