from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator


SupplierName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Inn = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^([0-9]{10}|[0-9]{12})$")]


class SupplierCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: SupplierName
    inn: Inn
    contact_info: str | None = Field(default=None, max_length=2000)


class SupplierUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: SupplierName | None = None
    inn: Inn | None = None
    contact_info: str | None = Field(default=None, max_length=2000)

    @field_validator("name", "inn")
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


class SupplierResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    inn: str
    contact_info: str | None
