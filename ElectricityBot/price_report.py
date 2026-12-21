import logging
from datetime import date, datetime, timedelta

import httpx

from prices import (
    FINLAND,
    DayPrice,
    HourPrice,
    PriceLevel,
    fetch_day_prices,
    fetch_hour_prices,
    rate_day,
    rate_price,
    summarize_day,
)

YEAR = timedelta(days=365)
LOCAL_ICONS = {
    PriceLevel.CHEAP: "🟩",
    PriceLevel.USUAL: "🟨",
    PriceLevel.EXPENSIVE: "🟥",
}
YEAR_ICONS = {
    PriceLevel.CHEAP: "😀",
    PriceLevel.USUAL: "😐",
    PriceLevel.EXPENSIVE: "😡",
}


def describe_about() -> str:
    hour_icons = " ".join(LOCAL_ICONS.values())
    return "\n".join([
        "Цены биржевые, с НДС, в c/kWh. Без маржи и доставки.",
        "",
        "Цена дня: среднее с 06:00 до 00:00.",
        "В скобках: минимум и максимум за сутки.",
        "",
        "Оценка дня, сравнение с прошлыми днями:",
        f"{LOCAL_ICONS[PriceLevel.CHEAP]} за 2 недели, {YEAR_ICONS[PriceLevel.CHEAP]} за год",
        "Дешёвый: в самой дешёвой трети.",
        "Обычный: в средней трети.",
        "Дорогой: в самой дорогой трети.",
        "",
        f"Часы сравниваются с другими часами того же дня, тоже по третям: {hour_icons}.",
        "В командах со всеми 24 часами, в авто-сообщениях только с 08:00 до 00:00.",
        "",
        "Каждый день в 15:00 бот присылает цены на завтра.",
    ])


async def load_previous_year(day: date) -> list[DayPrice]:
    try:
        return await fetch_day_prices(day - YEAR, day)
    except httpx.HTTPError:
        logging.exception("Failed to load previous year")
        return []


def format_day_price(price: DayPrice) -> str:
    return f"{price.daytime_average:.1f}  ({price.lowest:.1f} – {price.highest:.1f})"


def format_day_rating(price: DayPrice, previous_days: list[DayPrice]) -> list[str]:
    level_names = {
        PriceLevel.CHEAP: "дешёвый",
        PriceLevel.USUAL: "обычный",
        PriceLevel.EXPENSIVE: "дорогой",
    }
    rating = rate_day(price, previous_days)
    return [
        f"{LOCAL_ICONS[rating.two_weeks]} за 2 недели: {level_names[rating.two_weeks]}",
        f"{YEAR_ICONS[rating.year]} за год: {level_names[rating.year]}",
    ]


def format_history_line(price: DayPrice, previous_days: list[DayPrice]) -> str:
    rating = rate_day(price, previous_days)
    icons = LOCAL_ICONS[rating.two_weeks] + YEAR_ICONS[rating.year]
    return f"{icons} {price.day:%d.%m}  {format_day_price(price)}"


def format_hour(hour: HourPrice, day_prices: list[float]) -> str:
    return f"{LOCAL_ICONS[rate_price(hour.cents, day_prices)]} {hour.start:%H:%M}  {hour.cents:.1f}"


async def describe_day(title: str, hours: list[HourPrice], first_shown_hour: datetime) -> str:
    price = summarize_day(hours)
    previous_days = await load_previous_year(price.day)
    day_prices = [hour.cents for hour in hours]
    return "\n".join([
        f"{title}, {price.day:%d.%m}",
        f"{format_day_price(price)} c/kWh",
        *(format_day_rating(price, previous_days) if previous_days else []),
        "",
        *[format_hour(hour, day_prices) for hour in hours if hour.start >= first_shown_hour],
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


async def describe_auto_message(title: str, day: date) -> str | None:
    hours = await fetch_hour_prices(day)
    if not hours:
        return None

    price = summarize_day(hours)
    previous_days = await load_previous_year(day)
    shown_hours = [hour for hour in hours if hour.start.hour >= 8]
    shown_prices = [hour.cents for hour in shown_hours]
    return "\n".join([
        f"Авто: {title}, {day:%d.%m}",
        *(format_day_rating(price, previous_days) if previous_days else []),
        "",
        *[f"{LOCAL_ICONS[rate_price(hour.cents, shown_prices)]} {hour.start:%H:%M}" for hour in shown_hours],
    ])


async def describe_previous_days() -> str:
    shown_count = 20
    today = datetime.now(FINLAND).date()
    days = await fetch_day_prices(today - timedelta(days=shown_count) - YEAR, today)
    first_shown = len(days) - shown_count
    return "\n".join([
        f"Последние {shown_count} дней, c/kWh",
        "Квадрат: за 2 недели, лицо: за год",
        "",
        *[format_history_line(days[i], days[:i]) for i in range(first_shown, len(days))],
    ])

