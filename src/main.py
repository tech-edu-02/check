import asyncio
import logging
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI

from src.bale import create_bale_bot
from src.config import settings
from src.database.connection import init_db
from src.dispatcher import build_dispatcher
from src.routers.bale import router as bale_router
from src.routers.porsline import router as porsline_router
from src.utils.cron import shutdown_cron, start_cron


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    start_cron()
    try:
        yield
    finally:
        shutdown_cron()


app = FastAPI(title=settings.app_name, version="2.0.0", lifespan=lifespan)
app.include_router(bale_router)
app.include_router(porsline_router)


@app.get("/")
async def root() -> dict[str, str]:
    return {"status": "ok", "service": settings.app_name}


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


async def run_polling() -> None:
    logging.basicConfig(level=logging.INFO)
    await init_db()
    bot = create_bale_bot()
    dispatcher = build_dispatcher()
    await dispatcher.start_polling(bot)


def run_web() -> None:
    uvicorn.run(settings.asgi_app, host=settings.host, port=settings.port)


if __name__ == "__main__":
    asyncio.run(run_polling())
