from datetime import datetime, timedelta, timezone
import hashlib
import secrets

from fastapi_users.authentication.strategy.db import DatabaseStrategy


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class HashedDatabaseStrategy(DatabaseStrategy):
    async def write_token(self, user) -> str:
        token = secrets.token_urlsafe(32)
        await self.database.create({
            "token": hash_token(token),
            "user_id": user.id,
            "expires_at": datetime.now(timezone.utc) + timedelta(seconds=self.lifetime_seconds),
        })
        # Клиент получает случайный секрет, БД хранит только его хеш.
        return token

    async def read_token(self, token, user_manager):
        if token is None:
            return None
        return await super().read_token(hash_token(token), user_manager)

    async def destroy_token(self, token, user):
        await super().destroy_token(hash_token(token), user)
