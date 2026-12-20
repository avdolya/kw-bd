from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, String, UniqueConstraint, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.models.base import Base

if TYPE_CHECKING:
    from core.models.supply_item import SupplyItem


class Supply(Base):
    __tablename__ = "supplies"
    __table_args__ = (
        UniqueConstraint("supplier_id", "document_number", name="uq_supplies_supplier_document"),
        CheckConstraint("length(btrim(document_number)) > 0", name="supplies_document_number_not_blank"),
        CheckConstraint("status IN ('draft', 'received')", name="supplies_status_allowed"),
        CheckConstraint(
            "(status = 'draft' AND received_at IS NULL) OR "
            "(status = 'received' AND received_at IS NOT NULL)",
            name="supplies_receipt_timestamp",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    document_number: Mapped[str] = mapped_column(String(100), nullable=False)
    supplier_id: Mapped[int] = mapped_column(
        ForeignKey("suppliers.id", ondelete="RESTRICT", onupdate="RESTRICT"),
        nullable=False,
        index=True,
    )
    warehouse_id: Mapped[int] = mapped_column(
        ForeignKey("warehouses.id", ondelete="RESTRICT", onupdate="RESTRICT"),
        nullable=False,
        index=True,
    )
    supply_date: Mapped[date] = mapped_column(Date, nullable=False, server_default=func.current_date())
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default=text("'draft'"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    items: Mapped[list["SupplyItem"]] = relationship(
        lazy="raise", order_by="SupplyItem.id", passive_deletes="all"
    )


Index("ix_supplies_received_date", Supply.supply_date, postgresql_where=Supply.status == "received")
