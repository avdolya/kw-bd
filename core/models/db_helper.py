from collections.abc import AsyncIterator

from sqlalchemy import URL
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from core.config import settings


class DatabaseHelper:
    def __init__(self):
        # описание для бдхи
        url = URL.create(
            drivername="postgresql+psycopg",
            username=settings.db_user,
            password=settings.db_password,
            host=settings.db_host,
            port=settings.db_port,
            database=settings.db_name,
        )
        # передаём реквизиты объекту который умеет открывать подключения и юзать неск раз
        # pool_pre_ping=True чекать подключение перед повторным использованием
        self.engine = create_async_engine(url, pool_pre_ping=True)
        # bind=self.engine создаваемые сессии должны работать через этот engine
        self.session_factory = async_sessionmaker(
            bind=self.engine,
            expire_on_commit=False,
        )
    # методы вызывает сессию 
    async def session_getter(self) -> AsyncIterator[AsyncSession]:
        # создай сессию и назови её session
        # при выходе из with закрой её
        async with self.session_factory() as session:
            # отдай её FastAPI и приостановись здесь
            yield session

    async def dispose(self) -> None:
        await self.engine.dispose()


db_helper = DatabaseHelper()
