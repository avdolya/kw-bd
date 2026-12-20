from sqlalchemy import CheckConstraint, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from core.models.base import Base


class Supplier(Base):
    __tablename__ = "suppliers"
    __table_args__ = (
        CheckConstraint("length(btrim(name)) > 0", name="suppliers_name_not_blank"),
        CheckConstraint("inn ~ '^([0-9]{10}|[0-9]{12})$'", name="suppliers_inn_format"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    inn: Mapped[str] = mapped_column(String(12), unique=True, nullable=False)
    contact_info: Mapped[str | None] = mapped_column(Text, nullable=True)
