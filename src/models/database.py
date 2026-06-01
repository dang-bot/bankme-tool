from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from config.settings import settings

# Support both PostgreSQL and SQLite
db_url = settings.database_url
if db_url.startswith("postgresql://"):
    async_url = db_url.replace("postgresql://", "postgresql+asyncpg://")
    engine = create_async_engine(async_url, echo=False, pool_size=20, max_overflow=10)
elif db_url.startswith("sqlite"):
    async_url = db_url.replace("sqlite:///", "sqlite+aiosqlite:///")
    engine = create_async_engine(async_url, echo=False)
else:
    # Default to SQLite
    async_url = "sqlite+aiosqlite:///data/bankme.db"
    engine = create_async_engine(async_url, echo=False)

async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


async def get_db():
    async with async_session() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
