from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from api.schemas.category import CategoryCreate, CategoryUpdate
from core.models.category import Category


async def create_category(
    session: AsyncSession,
    category_in: CategoryCreate,
) -> Category:
    category = Category(name=category_in.name)

    session.add(category)
    # отправляет накопленные изменения в бд, но не завершает транзакцию
    # ещё можно откатить
    # не коммитим чтобы объеденитьнеск дейтсвий в один коммит 
    await session.flush()
    return category


async def get_categories(
    session: AsyncSession,
    *,
    sort_by: str = "id",
    sort_order: str = "asc",
    limit: int = 20,
    offset: int = 0,
) -> list[Category]:
    statement = select(Category)

    column = {"id": Category.id, "name": Category.name}[sort_by]
    ordering = column.desc() if sort_order == "desc" else column.asc()
    statement = statement.order_by(ordering, Category.id).limit(limit).offset(offset)
    result = await session.execute(statement)

    return list(result.scalars().all())


async def get_category(session: AsyncSession, category_id: int) -> Category | None:
    return await session.get(Category, category_id)


async def update_category(
    session: AsyncSession,
    category: Category,
    category_in: CategoryUpdate,
) -> Category:
    category.name = category_in.name
    await session.flush()
    return category


async def delete_category(session: AsyncSession, category: Category) -> None:
    await session.delete(category)
    await session.flush()
