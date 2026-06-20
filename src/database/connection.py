from collections.abc import AsyncIterator
from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from src.config import settings


class Base(DeclarativeBase):
    __abstract__ = True


engine = create_async_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_session() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session


async def init_db() -> None:
    import src.database.models

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
        await ensure_student_runtime_columns(connection)
        await ensure_indicator_task_tables(connection)


async def ensure_student_runtime_columns(connection) -> None:
    existing_columns = await connection.run_sync(lambda sync_connection: {
        column["name"] for column in inspect(sync_connection).get_columns("v2_students")
    })
    dialect = connection.dialect.name
    column_sql = {
        "student_type": "VARCHAR(20) NOT NULL DEFAULT 'new'",
        "registration_status": "VARCHAR(50) NOT NULL DEFAULT 'AWAITING_FORM_1'",
        "previous_school": "VARCHAR(160)",
        "medu_tracking_code": "VARCHAR(50)",
        "visit_date": "VARCHAR(10)",
        "appointment_slot_id": "INTEGER",
    }
    for column_name, definition in column_sql.items():
        if column_name in existing_columns:
            continue
        if dialect == "postgresql":
            statement = f"ALTER TABLE v2_students ADD COLUMN IF NOT EXISTS {column_name} {definition}"
        else:
            statement = f"ALTER TABLE v2_students ADD COLUMN {column_name} {definition}"
        await connection.execute(text(statement))


async def ensure_indicator_task_tables(connection) -> None:
    await connection.run_sync(Base.metadata.create_all)
