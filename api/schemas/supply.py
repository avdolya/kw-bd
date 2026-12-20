from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator


PositiveId = Annotated[int, Field(gt=0, le=2147483647)]
Quantity = Annotated[int, Field(gt=0, le=2147483647)]
PurchasePrice = Annotated[
    Decimal, Field(ge=0, max_digits=12, decimal_places=2, allow_inf_nan=False)
]


class SupplyItemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: PositiveId
    quantity: Quantity
    unit_price: PurchasePrice


class SupplyCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document_number: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    supplier_id: PositiveId
    warehouse_id: PositiveId
    supply_date: date | None = None
    items: list[SupplyItemCreate] = Field(min_length=1, max_length=1000)

    @model_validator(mode="after")
    def reject_duplicate_products(self):
        product_ids = [item.product_id for item in self.items]
        if len(product_ids) != len(set(product_ids)):
            raise ValueError("Товар не должен повторяться в одной поставке")
        return self


class SupplyItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_id: int
    quantity: int
    unit_price: Decimal


class SupplySummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    document_number: str
    supplier_id: int
    warehouse_id: int
    supply_date: date
    status: Literal["draft", "received"]
    created_at: datetime
    received_at: datetime | None


class SupplyResponse(SupplySummary):
    items: list[SupplyItemResponse]
