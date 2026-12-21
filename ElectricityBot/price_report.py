import logging
from datetime import date, datetime, timedelta
from statistics import mean

import httpx

from prices import (
    DAYTIME_START_HOUR,
    FINLAND,
    TWO_WEEKS_DAYS,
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
NIGHT_ICON = "⬜"
YEAR_ICONS = {
    PriceLevel.CHEAP: "😀",
    PriceLevel.USUAL: "😐",
    PriceLevel.EXPENSIVE: "😡",
}


def describe_about() -> str:
    hour_icons = " ".join(LOCAL_ICONS.values())
    daytime = f"{DAYTIME_START_HOUR:02}:00–00:00"
    return "\n".join([
        "Цены биржевые, с НДС, в c/kWh. Без маржи и доставки.",
        "",
        f"Цена дня: среднее за {daytime}.",
        "В скобках: минимум и максимум за это же время.",
        "",
        "Оценка дня, сравнение с прошлыми днями:",
        f"{LOCAL_ICONS[PriceLevel.CHEAP]} за 2 недели, {YEAR_ICONS[PriceLevel.CHEAP]} за год",
        "",
        f"Часы сравниваются с часами {daytime} того же дня: {hour_icons}.",
        f"Часы 00:00–{DAYTIME_START_HOUR:02}:00 не оцениваются: {NIGHT_ICON}.",
        "",
        "Промежуток цен от минимума до максимума делится по значению на три равные части:",
        "Дешёвый: в нижней трети.",
        "Обычный: в средней трети.",
        "Дорогой: в верхней трети.",
        "Минимум и максимум без 5% самых низких и самых высоких значений.",
        "",
        "Каждый день в 15:00 бот присылает цены на завтра.",
    ])


async def load_previous_year(day: date) -> list[DayPrice]:
    try:
        return await fetch_day_prices(day - YEAR, day)
    except httpx.HTTPError:
        logging.exception("Failed to load previous year")
        return []


def format_price(average: float, lowest: float, highest: float) -> str:
    return f"{average:.1f}  ({lowest:.1f} – {highest:.1f})"


def format_day_price(price: DayPrice) -> str:
    return format_price(price.daytime_average, price.lowest, price.highest)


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


def format_history_line(price: DayPrice, shown_averages: list[float], previous_days: list[DayPrice]) -> str:
    two_weeks = rate_price(price.daytime_average, shown_averages)
    year = rate_day(price, previous_days).year
    icons = LOCAL_ICONS[two_weeks] + YEAR_ICONS[year]
    return f"{icons} {price.day:%d.%m}  {format_day_price(price)}"


def format_hour(hour: HourPrice, daytime_prices: list[float]) -> str:
    if hour.start.hour < DAYTIME_START_HOUR:
        icon = NIGHT_ICON
    else:
        icon = LOCAL_ICONS[rate_price(hour.cents, daytime_prices)]
    return f"{icon} {hour.start:%H:%M}  {hour.cents:.1f}"


async def describe_day(title: str, hours: list[HourPrice], first_shown_hour: datetime) -> str:
    price = summarize_day(hours)
    previous_days = await load_previous_year(price.day)
    daytime_prices = [hour.cents for hour in hours if hour.start.hour >= DAYTIME_START_HOUR]
    return "\n".join([
        f"{title}, {price.day:%d.%m}",
        f"{format_day_price(price)} c/kWh",
        *(format_day_rating(price, previous_days) if previous_days else []),
        "",
        *[format_hour(hour, daytime_prices) for hour in hours if hour.start >= first_shown_hour],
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
    if hours:
        return await describe_day(f"Авто: {title}", hours, hours[0].start.replace(hour=DAYTIME_START_HOUR))
    else:
        return None


async def describe_two_weeks() -> str:
    today = datetime.now(FINLAND).date()
    days = await fetch_day_prices(today - timedelta(days=TWO_WEEKS_DAYS - 1) - YEAR, today + timedelta(days=1))
    first_shown = len(days) - TWO_WEEKS_DAYS
    shown_days = days[first_shown:]
    shown_averages = [day.daytime_average for day in shown_days]
    return "\n".join([
        "Последние 2 недели",
        f"{format_price(mean(shown_averages), min(day.lowest for day in shown_days), max(day.highest for day in shown_days))} c/kWh",
        "Квадрат: среди этих 2 недель, лицо: за год",
        "",
        *[format_history_line(days[i], shown_averages, days[:i]) for i in range(first_shown, len(days))],
    ])

