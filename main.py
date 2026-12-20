from contextlib import asynccontextmanager

from fastapi import FastAPI

from api.router import router as api_router
from core.config import settings
from core.models.db_helper import db_helper


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        yield
    finally:
        await db_helper.dispose()

main_app = FastAPI(
    lifespan=lifespan,
    title=settings.app_title,
    debug=settings.debug,
)

main_app.include_router(api_router)
