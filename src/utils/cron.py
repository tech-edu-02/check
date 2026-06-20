import asyncio

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from src.bale import create_bale_bot
from src.database.connection import SessionLocal
from src.services.management import expire_old_mandates, expire_old_volunteers

scheduler = AsyncIOScheduler(timezone="Asia/Tehran")


async def temporal_garbage_collection() -> None:
    bot = create_bale_bot()
    try:
        async with SessionLocal() as session:
            await expire_old_mandates(session)
            await expire_old_volunteers(session, bot)
    finally:
        await bot.session.close()


def start_cron() -> None:
    if scheduler.running:
        return
    scheduler.add_job(temporal_garbage_collection, "cron", hour=3, minute=10, id="v2_temporal_gc", replace_existing=True)
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return
    scheduler.start()


def shutdown_cron() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
