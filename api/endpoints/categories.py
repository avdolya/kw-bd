from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from api.schemas.category import CategoryCreate, CategoryResponse, CategoryUpdate
from api.dependencies.authentication import require_admin
from core.models.db_helper import db_helper
from crud.categories import get_categories
from services import categories as service

router = APIRouter(prefix="/categories", tags=["Categories"])

SessionDependency = Annotated[AsyncSession, Depends(db_helper.session_getter)]
CategoryId = Annotated[int, Path(gt=0)]


@router.post("/", response_model=CategoryResponse, status_code=201, dependencies=[Depends(require_admin)])
async def add_category(category_in: CategoryCreate, session: SessionDependency):
    try:
        return await service.create_category(session, category_in)
    except service.CategoryConflictError as error:
        raise HTTPException(status_code=409, detail=str(error)) from None
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Ошибка обращения к базе данных") from None


@router.get("/", response_model=list[CategoryResponse])
async def read_categories(
    session: SessionDependency,
    sort_by: Literal["id", "name"] = "id",
    sort_order: Literal["asc", "desc"] = "asc",
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    try:
        return await get_categories(
            session,
            sort_by=sort_by,
            sort_order=sort_order,
            limit=limit,
            offset=offset,
        )
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Ошибка обращения к базе данных") from None


@router.get("/{category_id}", response_model=CategoryResponse)
async def read_category(category_id: CategoryId, session: SessionDependency):
    try:
        return await service.get_category(session, category_id)
    except service.CategoryNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from None
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Ошибка обращения к базе данных") from None


@router.patch("/{category_id}", response_model=CategoryResponse, dependencies=[Depends(require_admin)])
async def patch_category(
    category_id: CategoryId,
    category_in: CategoryUpdate,
    session: SessionDependency,
):
    try:
        return await service.update_category(session, category_id, category_in)
    except service.CategoryNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from None
    except service.CategoryConflictError as error:
        raise HTTPException(status_code=409, detail=str(error)) from None
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Ошибка обращения к базе данных") from None


@router.delete("/{category_id}", status_code=204, dependencies=[Depends(require_admin)])
async def remove_category(category_id: CategoryId, session: SessionDependency) -> Response:
    try:
        await service.delete_category(session, category_id)
    except service.CategoryNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from None
    except service.CategoryConflictError as error:
        raise HTTPException(status_code=409, detail=str(error)) from None
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Ошибка обращения к базе данных") from None
    return Response(status_code=204)
