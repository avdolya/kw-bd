from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from api.schemas.supplier import SupplierCreate, SupplierResponse, SupplierUpdate
from api.dependencies.authentication import require_admin, require_warehouse_access
from core.models.db_helper import db_helper
from crud.suppliers import get_suppliers
from services import suppliers as service

router = APIRouter(prefix="/suppliers", tags=["Suppliers"])

SessionDependency = Annotated[AsyncSession, Depends(db_helper.session_getter)]
SupplierId = Annotated[int, Path(gt=0)]


@router.post("/", response_model=SupplierResponse, status_code=201, dependencies=[Depends(require_admin)])
async def add_supplier(supplier_in: SupplierCreate, session: SessionDependency):
    try:
        return await service.create_supplier(session, supplier_in)
    except service.SupplierConflictError as error:
        raise HTTPException(status_code=409, detail=str(error)) from None
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Ошибка обращения к базе данных") from None


@router.get("/", response_model=list[SupplierResponse], dependencies=[Depends(require_warehouse_access)])
async def read_suppliers(
    session: SessionDependency,
    inn: Annotated[str | None, Query(pattern=r"^([0-9]{10}|[0-9]{12})$")] = None,
    sort_by: Literal["id", "name", "inn"] = "id",
    sort_order: Literal["asc", "desc"] = "asc",
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    try:
        return await get_suppliers(
            session,
            inn=inn,
            sort_by=sort_by,
            sort_order=sort_order,
            limit=limit,
            offset=offset,
        )
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Ошибка обращения к базе данных") from None


@router.get("/{supplier_id}", response_model=SupplierResponse, dependencies=[Depends(require_warehouse_access)])
async def read_supplier(supplier_id: SupplierId, session: SessionDependency):
    try:
        return await service.get_supplier(session, supplier_id)
    except service.SupplierNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from None
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Ошибка обращения к базе данных") from None


@router.patch("/{supplier_id}", response_model=SupplierResponse, dependencies=[Depends(require_admin)])
async def patch_supplier(
    supplier_id: SupplierId,
    supplier_in: SupplierUpdate,
    session: SessionDependency,
):
    try:
        return await service.update_supplier(session, supplier_id, supplier_in)
    except service.SupplierNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from None
    except service.SupplierConflictError as error:
        raise HTTPException(status_code=409, detail=str(error)) from None
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Ошибка обращения к базе данных") from None


@router.delete("/{supplier_id}", status_code=204, dependencies=[Depends(require_admin)])
async def remove_supplier(supplier_id: SupplierId, session: SessionDependency) -> Response:
    try:
        await service.delete_supplier(session, supplier_id)
    except service.SupplierNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from None
    except service.SupplierConflictError as error:
        raise HTTPException(status_code=409, detail=str(error)) from None
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Ошибка обращения к базе данных") from None
    return Response(status_code=204)
