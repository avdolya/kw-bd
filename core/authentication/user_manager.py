from fastapi_users import BaseUserManager, IntegerIDMixin, exceptions

from core.models import User


class UserManager(IntegerIDMixin, BaseUserManager[User, int]):
    async def validate_password(self, password: str, user) -> None:
        if not 8 <= len(password) <= 128:
            raise exceptions.InvalidPasswordException(
                reason="Пароль должен содержать от 8 до 128 символов"
            )
