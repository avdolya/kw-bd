from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.schemas.product import ProductCreate, ProductUpdate
from core.models.product import Product


async def create_product(session: AsyncSession, product_in: ProductCreate) -> Product:
    product = Product(**product_in.model_dump())
    session.add(product)
    await session.flush()
    return product


async def get_products(
    session: AsyncSession,
    *,
    category_id: int | None = None,
    min_price: Decimal | None = None,
    max_price: Decimal | None = None,
    sort_by: str = "id",
    sort_order: str = "asc",
    limit: int = 20,
    offset: int = 0,
) -> list[Product]:
    statement = select(Product)
    if category_id is not None:
        statement = statement.where(Product.category_id == category_id)
    if min_price is not None:
        statement = statement.where(Product.price >= min_price)
    if max_price is not None:
        statement = statement.where(Product.price <= max_price)

    column = {"id": Product.id, "name": Product.name, "price": Product.price}[sort_by]
    ordering = column.desc() if sort_order == "desc" else column.asc()
    statement = statement.order_by(ordering, Product.id).limit(limit).offset(offset)
    return list((await session.execute(statement)).scalars().all())


async def get_product(session: AsyncSession, product_id: int) -> Product | None:
    return await session.get(Product, product_id)


async def update_product(
    session: AsyncSession,
    product: Product,
    product_in: ProductUpdate,
) -> Product:
    for field, value in product_in.model_dump(exclude_unset=True).items():
        setattr(product, field, value)
    await session.flush()
    return product


async def delete_product(session: AsyncSession, product: Product) -> None:
    await session.delete(product)
    await session.flush()
