from aiogram import Dispatcher

from src.handlers import admin, common, parents, staff


def build_dispatcher() -> Dispatcher:
    dispatcher = Dispatcher()
    dispatcher.include_router(common.router)
    dispatcher.include_router(admin.router)
    dispatcher.include_router(staff.router)
    dispatcher.include_router(parents.router)
    return dispatcher
