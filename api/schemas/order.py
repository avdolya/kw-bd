from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


Id = Annotated[int, Field(gt=0, le=2147483647)]
OrderStatus = Literal["awaiting_payment", "paid", "cancelled", "in_delivery", "delivered"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ProfileInput(Input):
    full_name: str = Field(min_length=1, max_length=160)


class AddressInput(Input):
    address: str = Field(min_length=1, max_length=500)


class AddressRead(AddressInput):
    id: int
    model_config = ConfigDict(from_attributes=True)


class OrderLine(Input):
    product_id: Id
    quantity: Annotated[int, Field(gt=0, le=2147483647)]


class OrderInput(Input):
    address_id: Id
    items: list[OrderLine] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def unique_products(self):
        if len({item.product_id for item in self.items}) != len(self.items):
            raise ValueError("Товар не должен повторяться в заказе")
        return self


class PaymentInput(Input):
    success: bool = True


class CourierInput(Input):
    courier_id: Id


class OrderLineRead(OrderLine):
    model_config = ConfigDict(from_attributes=True)
    unit_price: Decimal


class DeliveryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    courier_id: int
    handed_at: datetime | None
    delivered_at: datetime | None


class OrderSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    warehouse_id: int
    status: OrderStatus
    created_at: datetime


class OrderRead(OrderSummary):
    address_id: int
    shipping_address: str
    items: list[OrderLineRead]
    total: Decimal
    paid_at: datetime | None
    delivery: DeliveryRead | None
