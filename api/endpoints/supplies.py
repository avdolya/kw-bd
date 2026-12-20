from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Response
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from api.dependencies.authentication import require_warehouse_access
from api.schemas.supply import SupplyCreate, SupplyResponse, SupplySummary
from core.models import User
from core.models.db_helper import db_helper
from crud.supplies import get_supplies
from services import supplies as service

router = APIRouter(
    prefix="/supplies", tags=["Supplies"], dependencies=[Depends(require_warehouse_access)]
)
SessionDependency = Annotated[AsyncSession, Depends(db_helper.session_getter)]


@router.post("/", response_model=SupplyResponse, status_code=201, responses={200: {"model": SupplyResponse}})
async def add_supply(supply_in: SupplyCreate, session: SessionDependency, response: Response,
                     user: Annotated[User, Depends(require_warehouse_access)]):
    try:
        supply, created = await service.receive_supply(session, supply_in, user.id)
        response.status_code = 201 if created else 200
        return supply
    except service.SupplyValidationError as error:
        raise HTTPException(status_code=422, detail=str(error)) from None
    except service.SupplyConflictError as error:
        raise HTTPException(status_code=409, detail=str(error)) from None
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Ошибка обращения к базе данных") from None


@router.get("/", response_model=list[SupplySummary])
async def read_supplies(
    session: SessionDependency,
    supplier_id: Annotated[int | None, Query(gt=0, le=2147483647)] = None,
    warehouse_id: Annotated[int | None, Query(gt=0, le=2147483647)] = None,
    status: Literal["draft", "received"] | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    sort_by: Literal["id", "supply_date", "created_at"] = "id",
    sort_order: Literal["asc", "desc"] = "asc",
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    if date_from is not None and date_to is not None and date_from > date_to:
        raise HTTPException(status_code=422, detail="Начальная дата позже конечной")
    try:
        return await get_supplies(
            session, supplier_id=supplier_id, warehouse_id=warehouse_id, status=status,
            date_from=date_from, date_to=date_to, sort_by=sort_by, sort_order=sort_order,
            limit=limit, offset=offset,
        )
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Ошибка обращения к базе данных") from None


@router.get("/{supply_id}", response_model=SupplyResponse)
async def read_supply(
    supply_id: Annotated[int, Path(gt=0, le=2147483647)], session: SessionDependency,
):
    try:
        return await service.get_supply(session, supply_id)
    except service.SupplyNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from None
    except SQLAlchemyError:
        raise HTTPException(status_code=503, detail="Ошибка обращения к базе данных") from None
