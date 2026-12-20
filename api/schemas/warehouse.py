from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator, model_validator


WarehouseName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Address = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class WarehouseCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: WarehouseName
    address: Address


class WarehouseUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: WarehouseName | None = None
    address: Address | None = None

    @field_validator("name", "address")
    @classmethod
    def reject_null(cls, value):
        if value is None:
            raise ValueError("Поле не может быть null")
        return value

    @model_validator(mode="after")
    def require_changes(self):
        if not self.model_fields_set:
            raise ValueError("Передайте хотя бы одно поле для изменения")
        return self


class WarehouseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    address: str
