import asyncio
import logging
import os
from collections.abc import Awaitable, Callable
from datetime import datetime
from pathlib import Path

import httpx
from dotenv import load_dotenv
from telegram import BotCommand, Update
from telegram.ext import Application, CommandHandler, ContextTypes, filters

from notifications import schedule_notifications
from pi_status import describe_pi, is_raspberry_pi
from price_report import describe_about, describe_today, describe_tomorrow, describe_two_weeks
from prices import FINLAND


async def announce_start(application: Application) -> None:
    await application.bot.set_my_commands([
        BotCommand("prices_today", "Цены на сегодня"),
        BotCommand("prices_tomorrow", "Цены на завтра"),
        BotCommand("prices_2_weeks", "Цены за 2 недели"),
        BotCommand("status", "Состояние Pi"),
        BotCommand("about", "Как считаются цены"),
    ])
    await application.bot.send_message(os.environ["CHAT_ID"], f"Бот запущен\n\n{describe_about()}")


async def reply_with_prices(update: Update, describe_day: Callable[[], Awaitable[str]]) -> None:
    try:
        text = await describe_day()
    except httpx.HTTPError:
        logging.exception("Failed to load prices")
        text = "Сервис цен недоступен, попробуй позже"
    await update.effective_message.reply_text(text)


async def reply_today(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await reply_with_prices(update, describe_today)


async def reply_tomorrow(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await reply_with_prices(update, describe_tomorrow)


async def reply_two_weeks(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await reply_with_prices(update, describe_two_weeks)


async def reply_about(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.effective_message.reply_text(describe_about())


async def reply_status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if is_raspberry_pi():
        text = await asyncio.to_thread(describe_pi, datetime.now(FINLAND))
    else:
        text = "Статус доступен только на Pi"
    await update.effective_message.reply_text(text)


def main() -> None:
    load_dotenv(Path(__file__).with_name(".env"))
    application = Application.builder().token(os.environ["BOT_TOKEN"]).post_init(announce_start).build()
    chats_and_channels = filters.UpdateType.MESSAGE | filters.UpdateType.CHANNEL_POST
    application.add_handler(CommandHandler("prices_today", reply_today, chats_and_channels))
    application.add_handler(CommandHandler("prices_tomorrow", reply_tomorrow, chats_and_channels))
    application.add_handler(CommandHandler("prices_2_weeks", reply_two_weeks, chats_and_channels))
    application.add_handler(CommandHandler(["start", "about"], reply_about, chats_and_channels))
    application.add_handler(CommandHandler("status", reply_status, chats_and_channels))
    schedule_notifications(application)
    application.run_polling()


if __name__ == "__main__":
    main()
