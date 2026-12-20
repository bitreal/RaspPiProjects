import asyncio
import logging
import os
from collections.abc import Awaitable, Callable
from datetime import date, datetime, timedelta
from pathlib import Path

import httpx
from dotenv import load_dotenv
from telegram import BotCommand, Update
from telegram.ext import Application, CommandHandler, ContextTypes, filters

from pi_status import describe_pi, is_raspberry_pi
from prices import (
    FINLAND,
    DayPrice,
    HourPrice,
    PriceLevel,
    count_cheaper,
    fetch_day_prices,
    fetch_hour_prices,
    rate_price,
    summarize_day,
)

LEVEL_ICONS = {
    PriceLevel.CHEAP: "🟩",
    PriceLevel.USUAL: "🟨",
    PriceLevel.EXPENSIVE: "🟥",
}


async def announce_start(application: Application) -> None:
    await application.bot.set_my_commands([
        BotCommand("prices_today", "Цены на сегодня"),
        BotCommand("prices_tomorrow", "Цены на завтра"),
        BotCommand("prices_30_days", "Цены за 30 дней"),
        BotCommand("status", "Состояние Pi"),
    ])
    await application.bot.send_message(os.environ["CHAT_ID"], "Бот запущен")


async def fetch_previous_days(day: date) -> list[DayPrice]:
    return await fetch_day_prices(day - timedelta(days=30), day)


async def load_previous_averages(day: date) -> list[float]:
    try:
        return [previous_day.daytime_average for previous_day in await fetch_previous_days(day)]
    except httpx.HTTPError:
        logging.exception("Failed to load previous days")
        return []


def format_day_price(price: DayPrice) -> str:
    return f"{price.daytime_average:.1f}  ({price.lowest:.1f} – {price.highest:.1f})"


def format_day_summary(title: str, price: DayPrice, previous_averages: list[float]) -> list[str]:
    title_with_date = f"{title}, {price.day:%d.%m}"
    price_line = f"{format_day_price(price)} c/kWh"
    if previous_averages:
        level = rate_price(price.daytime_average, previous_averages)
        cheaper_count = count_cheaper(price.daytime_average, previous_averages)
        level_names = {
            PriceLevel.CHEAP: "дешёвый день",
            PriceLevel.USUAL: "обычный день",
            PriceLevel.EXPENSIVE: "дорогой день",
        }
        return [
            f"{LEVEL_ICONS[level]} {title_with_date}: {level_names[level]}",
            price_line,
            f"Дороже, чем в {cheaper_count} из {len(previous_averages)} последних дней",
        ]
    else:
        return [title_with_date, price_line]


def format_hours(shown_hours: list[HourPrice], day_prices: list[float]) -> list[str]:
    return [
        f"{LEVEL_ICONS[rate_price(hour.cents, day_prices)]} {hour.start:%H:%M}  {hour.cents:.1f}"
        for hour in shown_hours
    ]


async def describe_day(title: str, hours: list[HourPrice], first_shown_hour: datetime) -> str:
    price = summarize_day(hours)
    day_prices = [hour.cents for hour in hours]
    shown_hours = [hour for hour in hours if hour.start >= first_shown_hour]
    return "\n".join([
        *format_day_summary(title, price, await load_previous_averages(price.day)),
        "",
        *format_hours(shown_hours, day_prices),
    ])


async def describe_today() -> str:
    now = datetime.now(FINLAND)
    hours = await fetch_hour_prices(now.date())
    if hours:
        return await describe_day("Сегодня", hours, now.replace(minute=0, second=0, microsecond=0))
    else:
        return "Цен на сегодня нет"


async def describe_tomorrow() -> str:
    tomorrow = datetime.now(FINLAND).date() + timedelta(days=1)
    hours = await fetch_hour_prices(tomorrow)
    if hours:
        return await describe_day("Завтра", hours, hours[0].start)
    else:
        return "Цен на завтра пока нет, обычно они выходят около 14:00"


async def describe_previous_days() -> str:
    days = await fetch_previous_days(datetime.now(FINLAND).date())
    averages = [day.daytime_average for day in days]
    return "\n".join([
        f"Последние {len(days)} дней, c/kWh",
        "",
        *[
            f"{LEVEL_ICONS[rate_price(day.daytime_average, averages)]} {day.day:%d.%m}  {format_day_price(day)}"
            for day in days
        ],
    ])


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


async def reply_previous_days(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await reply_with_prices(update, describe_previous_days)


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
    application.add_handler(CommandHandler("prices_30_days", reply_previous_days, chats_and_channels))
    application.add_handler(CommandHandler("status", reply_status, chats_and_channels))
    application.run_polling()


if __name__ == "__main__":
    main()
