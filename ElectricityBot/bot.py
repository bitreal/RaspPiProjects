import asyncio
import logging
import os
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from pathlib import Path
from statistics import mean
from zoneinfo import ZoneInfo

import httpx
from dotenv import load_dotenv
from telegram import BotCommand, Update
from telegram.ext import Application, CommandHandler, ContextTypes, filters

from pi_status import describe_pi, is_raspberry_pi
from prices import HourPrice, fetch_hour_prices

FINLAND = ZoneInfo("Europe/Helsinki")


async def announce_start(application: Application) -> None:
    await application.bot.set_my_commands([
        BotCommand("prices_today", "Цены на сегодня"),
        BotCommand("prices_tomorrow", "Цены на завтра"),
        BotCommand("status", "Состояние Pi"),
    ])
    await application.bot.send_message(os.environ["CHAT_ID"], "Бот запущен")


def format_prices(title: str, hours: list[HourPrice]) -> str:
    cheapest = min(hours, key=lambda hour: hour.cents)
    most_expensive = max(hours, key=lambda hour: hour.cents)
    lines = [
        f"{title}, {hours[0].start:%d.%m}",
        f"Средняя: {mean(hour.cents for hour in hours):.1f} c/kWh",
        f"Дешевле всего: {cheapest.start:%H:%M}, {cheapest.cents:.1f}",
        f"Дороже всего: {most_expensive.start:%H:%M}, {most_expensive.cents:.1f}",
        "",
    ]
    lines += [f"{hour.start:%H:%M}  {hour.cents:.1f}" for hour in hours]
    return "\n".join(lines)


async def describe_today() -> str:
    now = datetime.now(FINLAND)
    current_hour = now.replace(minute=0, second=0, microsecond=0)
    hours = [hour for hour in await fetch_hour_prices(now.date()) if hour.start >= current_hour]
    if hours:
        return format_prices("Сегодня", hours)
    else:
        return "Цен на сегодня нет"


async def describe_tomorrow() -> str:
    tomorrow = datetime.now(FINLAND).date() + timedelta(days=1)
    hours = await fetch_hour_prices(tomorrow)
    if hours:
        return format_prices("Завтра", hours)
    else:
        return "Цен на завтра пока нет, обычно они выходят около 14:00"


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
    application.add_handler(CommandHandler("status", reply_status, chats_and_channels))
    application.run_polling()


if __name__ == "__main__":
    main()
