from collections.abc import AsyncGenerator, Generator
from typing import Annotated

from fastapi import Depends
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings


class Base(DeclarativeBase):
    pass


POOL_SIZE = 15  # bem abaixo das 40 threads: quem tem a conexão sempre acha uma para terminar
engine = create_engine(settings.database_url, pool_size=POOL_SIZE, max_overflow=0)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, autobegin=True)


# uma vaga por conexão. Quem espera a vez fica no event loop: na fila do pool, prenderia uma thread
async def _slot() -> AsyncGenerator[None]:
    yield


def get_db(_: Annotated[None, Depends(_slot, max_concurrency=POOL_SIZE)]) -> Generator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
