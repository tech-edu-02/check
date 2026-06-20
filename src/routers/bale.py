from fastapi import APIRouter

from src.bale import create_bale_bot
from src.dispatcher import build_dispatcher

router = APIRouter(tags=["bale"])


@router.post("/bale/webhook")
async def bale_webhook(update: dict) -> dict[str, bool]:
    bot = create_bale_bot()
    dispatcher = build_dispatcher()
    try:
        await dispatcher.feed_webhook_update(bot, update)
    finally:
        await bot.session.close()
    return {"ok": True}
