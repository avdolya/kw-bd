from typing import Literal

from fastapi_users import schemas
from pydantic import BaseModel, ConfigDict, Field, model_validator


class UserCreate(schemas.BaseUserCreate):
    model_config = ConfigDict(extra="forbid")

    is_active: Literal[True] = True
    is_superuser: Literal[False] = False
    is_verified: Literal[False] = False


class UserRead(schemas.BaseUser[int]):
    role_codes: list[str]


class RoleRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    name: str


class UserRolesUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    roles: list[Literal["customer", "admin", "warehouse_staff", "courier"]] = Field(
        min_length=1, max_length=4
    )

    @model_validator(mode="after")
    def reject_duplicates(self):
        if len(set(self.roles)) != len(self.roles):
            raise ValueError("Роли не должны повторяться")
        return self
