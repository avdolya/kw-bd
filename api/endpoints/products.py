from decimal import Decimal

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from api.schemas.product import ProductCreate, ProductResponse, ProductUpdate
from api.dependencies.authentication import require_admin
from core.models.db_helper import db_helper
from crud.products import get_products
from services import products as service

router = APIRouter(prefix="/products", tags=["Products"])

SessionDependency = Annotated[AsyncSession, Depends(db_helper.session_getter)]
ProductId = Annotated[int, Path(gt=0)]


@router.post("/", response_model=ProductResponse, status_code=201, dependencies=[Depends(require_admin)])
async def add_product(product_in: ProductCreate, session: SessionDependency):
    try:
        return await service.create_product(session, product_in)
    except service.ProductConflictError as error:
        raise HTTPException(status_code=409, detail=str(error)) from None
    except service.ProductCategoryError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Ошибка обращения к базе данных") from None


@router.get("/", response_model=list[ProductResponse])
async def read_products(
    session: SessionDependency,
    category_id: Annotated[int | None, Query(gt=0)] = None,
    min_price: Annotated[Decimal | None, Query(ge=0, le=Decimal("9999999999.99"), allow_inf_nan=False)] = None,
    max_price: Annotated[Decimal | None, Query(ge=0, le=Decimal("9999999999.99"), allow_inf_nan=False)] = None,
    sort_by: Literal["id", "name", "price"] = "id",
    sort_order: Literal["asc", "desc"] = "asc",
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    if min_price is not None and max_price is not None and min_price > max_price:
        raise HTTPException(status_code=422, detail="Минимальная цена больше максимальной")
    try:
        return await get_products(
            session,
            category_id=category_id,
            min_price=min_price,
            max_price=max_price,
            sort_by=sort_by,
            sort_order=sort_order,
            limit=limit,
            offset=offset,
        )
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Ошибка обращения к базе данных") from None


@router.get("/{product_id}", response_model=ProductResponse)
async def read_product(product_id: ProductId, session: SessionDependency):
    try:
        return await service.get_product(session, product_id)
    except service.ProductNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from None
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Ошибка обращения к базе данных") from None


@router.patch("/{product_id}", response_model=ProductResponse, dependencies=[Depends(require_admin)])
async def patch_product(
    product_id: ProductId,
    product_in: ProductUpdate,
    session: SessionDependency,
):
    try:
        return await service.update_product(session, product_id, product_in)
    except service.ProductNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from None
    except service.ProductConflictError as error:
        raise HTTPException(status_code=409, detail=str(error)) from None
    except service.ProductCategoryError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Ошибка обращения к базе данных") from None


@router.delete("/{product_id}", status_code=204, dependencies=[Depends(require_admin)])
async def remove_product(product_id: ProductId, session: SessionDependency) -> Response:
    try:
        await service.delete_product(session, product_id)
    except service.ProductNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from None
    except service.ProductConflictError as error:
        raise HTTPException(status_code=409, detail=str(error)) from None
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Ошибка обращения к базе данных") from None
    return Response(status_code=204)
