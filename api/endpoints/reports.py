from datetime import date, timedelta
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from api.dependencies.authentication import require_admin
from api.endpoints.orders import Session

router = APIRouter(prefix="/reports", tags=["Reports"], dependencies=[Depends(require_admin)])
Report = Literal["availability", "customer_orders", "supplier_receipts", "courier_workload",
                 "unsold_products", "awaiting_dispatch", "daily_sales", "stock_coverage"]
SQL = Path(__file__).resolve().parents[2] / "sql" / "reports"


@router.post("/daily-sales/refresh", status_code=204)
async def refresh(session: Session):
    try:
        async with session.begin():
            await session.execute(text("SELECT refresh_daily_sales()"))
    except DBAPIError:
        raise HTTPException(503, "Не удалось обновить отчёт") from None


@router.get("/daily-sales/snapshot")
async def snapshot(session: Session):
    return [dict(row) for row in (await session.execute(text(
        "SELECT * FROM mv_daily_sales ORDER BY day DESC LIMIT 100"
    ))).mappings()]


@router.get("/{report}")
async def get_report(report: Report, session: Session,
                     ref_id: Annotated[int | None, Query(gt=0, le=2147483647)] = None,
                     start_date: date | None = None, end_date: date | None = None,
                     hours: Annotated[int, Query(ge=0, le=8760)] = 24,
                     limit: Annotated[int, Query(ge=1, le=100)] = 20,
                     offset: Annotated[int, Query(ge=0)] = 0):
    if report in ("availability", "customer_orders") and ref_id is None:
        raise HTTPException(422, "Передайте ref_id категории или покупателя")
    end = end_date or date.today()
    start = start_date or end - timedelta(days=min(29, end.toordinal() - 1))
    if end < start or (end - start).days > 365:
        raise HTTPException(422, "Укажите корректный период до 366 дней")
    parameters = dict(ref_id=ref_id, start_date=start, end_date=end, hours=hours, limit=limit, offset=offset)
    try:
        rows = (await session.execute(text((SQL / f"{report}.sql").read_text()), parameters)).mappings()
        return [dict(row) for row in rows]
    except DBAPIError:
        raise HTTPException(503, "Не удалось выполнить отчёт") from None
