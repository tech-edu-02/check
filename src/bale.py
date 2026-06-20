from aiogram import Bot
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.telegram import TelegramAPIServer

from src.config import settings


BALE_API_SERVER = TelegramAPIServer(
    base="https://api.bale.ai/bot{token}/{method}",
    file="https://api.bale.ai/file/bot{token}/{method}",
)


def create_bale_bot() -> Bot:
    if not settings.bot_token:
        raise RuntimeError("BOT_TOKEN is required for Bale Messenger")
    session = AiohttpSession(api=BALE_API_SERVER)
    return Bot(token=settings.bot_token, session=session)
