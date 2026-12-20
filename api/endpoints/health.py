from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from core.models.db_helper import db_helper

router = APIRouter()


@router.get("/health")
async def health(session: AsyncSession = Depends(db_helper.session_getter)):
    try:
        await session.execute(text("SELECT 1"))
    except SQLAlchemyError:
        raise HTTPException(
            status_code=503,
            detail="База данных недоступна",
        ) from None

    return {"status": "ok", "database": "connected"}
