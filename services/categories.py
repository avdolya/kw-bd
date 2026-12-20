from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from api.schemas.category import CategoryCreate, CategoryUpdate
from core.models.category import Category
from crud import categories as crud


class CategoryNotFoundError(Exception):
    pass


class CategoryConflictError(Exception):
    pass


async def get_category(session: AsyncSession, category_id: int) -> Category:
    category = await crud.get_category(session, category_id)
    if category is None:
        raise CategoryNotFoundError("Категория не найдена")
    return category


async def create_category(session: AsyncSession, category_in: CategoryCreate) -> Category:
    try:
        async with session.begin():
            category = await crud.create_category(session, category_in)
    except IntegrityError as error:
        if error.orig.sqlstate == "23505":
            raise CategoryConflictError(
                "Категория с таким названием уже существует"
            ) from error
        raise
    return category


async def update_category(
    session: AsyncSession,
    category_id: int,
    category_in: CategoryUpdate,
) -> Category:
    try:
        async with session.begin():
            category = await get_category(session, category_id)
            await crud.update_category(session, category, category_in)
    except IntegrityError as error:
        if error.orig.sqlstate == "23505":
            raise CategoryConflictError(
                "Категория с таким названием уже существует"
            ) from error
        raise
    return category


async def delete_category(session: AsyncSession, category_id: int) -> None:
    try:
        async with session.begin():
            category = await get_category(session, category_id)
            await crud.delete_category(session, category)
    except IntegrityError as error:
        if error.orig.sqlstate == "23503":
            raise CategoryConflictError(
                "Категория используется другими записями и не может быть удалена"
            ) from error
        raise
