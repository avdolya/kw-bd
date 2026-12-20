from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from api.schemas.product import ProductCreate, ProductUpdate
from core.models.product import Product
from crud import products as crud


class ProductNotFoundError(Exception):
    pass


class ProductConflictError(Exception):
    pass


class ProductCategoryError(Exception):
    pass


async def get_product(session: AsyncSession, product_id: int) -> Product:
    product = await crud.get_product(session, product_id)
    if product is None:
        raise ProductNotFoundError("Товар не найден")
    return product


async def create_product(session: AsyncSession, product_in: ProductCreate) -> Product:
    try:
        async with session.begin():
            product = await crud.create_product(session, product_in)
    except IntegrityError as error:
        if error.orig.sqlstate == "23505":
            raise ProductConflictError("Товар с таким артикулом уже существует") from error
        if error.orig.sqlstate == "23503":
            raise ProductCategoryError("Указанная категория не существует") from error
        raise
    return product


async def update_product(
    session: AsyncSession,
    product_id: int,
    product_in: ProductUpdate,
) -> Product:
    try:
        async with session.begin():
            product = await get_product(session, product_id)
            await crud.update_product(session, product, product_in)
    except IntegrityError as error:
        if error.orig.sqlstate == "23505":
            raise ProductConflictError("Товар с таким артикулом уже существует") from error
        if error.orig.sqlstate == "23503":
            raise ProductCategoryError("Указанная категория не существует") from error
        raise
    return product


async def delete_product(session: AsyncSession, product_id: int) -> None:
    try:
        async with session.begin():
            product = await get_product(session, product_id)
            await crud.delete_product(session, product)
    except IntegrityError as error:
        if error.orig.sqlstate == "23503":
            raise ProductConflictError(
                "Товар используется другими записями и не может быть удалён"
            ) from error
        raise
