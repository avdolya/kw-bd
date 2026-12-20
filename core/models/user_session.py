from datetime import datetime

from fastapi_users_db_sqlalchemy.access_token import SQLAlchemyBaseAccessTokenTable
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from core.models.base import Base


class UserSession(SQLAlchemyBaseAccessTokenTable[int], Base):
    __tablename__ = "user_sessions"
    __table_args__ = (
        CheckConstraint("token_hash ~ '^[0-9a-f]{64}$'", name="user_sessions_hash_format"),
        CheckConstraint("expires_at > created_at", name="user_sessions_expiry_order"),
        CheckConstraint(
            "revoked_at IS NULL OR revoked_at >= created_at",
            name="user_sessions_revocation_order",
        ),
    )

    # Атрибут token нужен интерфейсу FastAPI Users; в БД лежит только SHA-256.
    token: Mapped[str] = mapped_column("token_hash", String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
