from fastapi_users.db import SQLAlchemyBaseUserTable
from sqlalchemy import Index, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.models.base import Base
from core.models.role import Role


class User(SQLAlchemyBaseUserTable[int], Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    roles: Mapped[list[Role]] = relationship(secondary="user_roles", lazy="selectin")

    @property
    def role_codes(self) -> list[str]:
        return sorted(role.code for role in self.roles)


# БД исключает и одновременную регистрацию адресов с разным регистром.
Index("uq_users_email_lower", func.lower(User.email), unique=True)
