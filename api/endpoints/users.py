from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from api.dependencies.authentication import current_active_user, require_admin
from api.schemas.user import RoleRead, UserRead, UserRolesUpdate
from core.models import Role, User
from core.models.db_helper import db_helper
from services.users import UserNotFoundError, change_roles

router = APIRouter(tags=["Users and roles"])
SessionDependency = Annotated[AsyncSession, Depends(db_helper.session_getter)]


@router.get("/users/me", response_model=UserRead)
async def read_me(user: Annotated[User, Depends(current_active_user)]):
    return user


@router.get("/roles/", response_model=list[RoleRead], dependencies=[Depends(require_admin)])
async def read_roles(session: SessionDependency):
    try:
        return list((await session.scalars(select(Role).order_by(Role.code))).all())
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Ошибка обращения к базе данных") from None


@router.put("/users/{user_id}/roles", response_model=UserRead, dependencies=[Depends(require_admin)])
async def update_roles(
    user_id: Annotated[int, Path(gt=0)],
    roles_in: UserRolesUpdate,
    session: SessionDependency,
):
    try:
        return await change_roles(session, user_id, roles_in.roles)
    except UserNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from None
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Ошибка обращения к базе данных") from None
