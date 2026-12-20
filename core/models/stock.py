from sqlalchemy import CheckConstraint, ForeignKey, text
from sqlalchemy.orm import Mapped, mapped_column

from core.models.base import Base


class Stock(Base):
    __tablename__ = "stock"
    __table_args__ = (
        CheckConstraint("quantity >= 0", name="stock_quantity_nonnegative"),
        CheckConstraint("reserved >= 0 AND reserved <= quantity", name="stock_reserved_range"),
    )

    # Одна запись для каждой пары «склад — товар».
    warehouse_id: Mapped[int] = mapped_column(
        ForeignKey("warehouses.id", ondelete="RESTRICT", onupdate="RESTRICT"),
        primary_key=True,
    )
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="RESTRICT", onupdate="RESTRICT"),
        primary_key=True,
        index=True,
    )
    quantity: Mapped[int] = mapped_column(nullable=False, server_default=text("0"))
    reserved: Mapped[int] = mapped_column(nullable=False, server_default=text("0"))
