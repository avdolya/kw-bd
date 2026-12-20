from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from core.models.base import Base


class SupplyItem(Base):
    __tablename__ = "supply_items"
    __table_args__ = (
        UniqueConstraint("supply_id", "product_id", name="uq_supply_items_supply_product"),
        CheckConstraint("quantity > 0", name="supply_items_quantity_positive"),
        CheckConstraint(
            "unit_price >= 0 AND unit_price <= 9999999999.99",
            name="supply_items_price_range",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    supply_id: Mapped[int] = mapped_column(
        ForeignKey("supplies.id", ondelete="RESTRICT", onupdate="RESTRICT"),
        nullable=False,
    )
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="RESTRICT", onupdate="RESTRICT"),
        nullable=False,
        index=True,
    )
    quantity: Mapped[int] = mapped_column(nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
