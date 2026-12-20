from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from api.schemas.warehouse import WarehouseCreate, WarehouseResponse, WarehouseUpdate
from api.dependencies.authentication import require_admin, require_warehouse_access
from core.models.db_helper import db_helper
from crud.warehouses import get_warehouses
from services import warehouses as service

router = APIRouter(prefix="/warehouses", tags=["Warehouses"])

SessionDependency = Annotated[AsyncSession, Depends(db_helper.session_getter)]
WarehouseId = Annotated[int, Path(gt=0)]


@router.post("/", response_model=WarehouseResponse, status_code=201, dependencies=[Depends(require_admin)])
async def add_warehouse(warehouse_in: WarehouseCreate, session: SessionDependency):
    try:
        return await service.create_warehouse(session, warehouse_in)
    except service.WarehouseConflictError as error:
        raise HTTPException(status_code=409, detail=str(error)) from None
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Ошибка обращения к базе данных") from None


@router.get("/", response_model=list[WarehouseResponse], dependencies=[Depends(require_warehouse_access)])
async def read_warehouses(
    session: SessionDependency,
    sort_by: Literal["id", "name"] = "id",
    sort_order: Literal["asc", "desc"] = "asc",
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    try:
        return await get_warehouses(
            session,
            sort_by=sort_by,
            sort_order=sort_order,
            limit=limit,
            offset=offset,
        )
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Ошибка обращения к базе данных") from None


@router.get("/{warehouse_id}", response_model=WarehouseResponse, dependencies=[Depends(require_warehouse_access)])
async def read_warehouse(warehouse_id: WarehouseId, session: SessionDependency):
    try:
        return await service.get_warehouse(session, warehouse_id)
    except service.WarehouseNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from None
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Ошибка обращения к базе данных") from None


@router.patch("/{warehouse_id}", response_model=WarehouseResponse, dependencies=[Depends(require_admin)])
async def patch_warehouse(
    warehouse_id: WarehouseId,
    warehouse_in: WarehouseUpdate,
    session: SessionDependency,
):
    try:
        return await service.update_warehouse(session, warehouse_id, warehouse_in)
    except service.WarehouseNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from None
    except service.WarehouseConflictError as error:
        raise HTTPException(status_code=409, detail=str(error)) from None
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Ошибка обращения к базе данных") from None


@router.delete("/{warehouse_id}", status_code=204, dependencies=[Depends(require_admin)])
async def remove_warehouse(warehouse_id: WarehouseId, session: SessionDependency) -> Response:
    try:
        await service.delete_warehouse(session, warehouse_id)
    except service.WarehouseNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from None
    except service.WarehouseConflictError as error:
        raise HTTPException(status_code=409, detail=str(error)) from None
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Ошибка обращения к базе данных") from None
    return Response(status_code=204)
