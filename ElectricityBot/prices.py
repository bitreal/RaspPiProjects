from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time
from enum import Enum
from statistics import mean, quantiles
from zoneinfo import ZoneInfo

import httpx

FINLAND = ZoneInfo("Europe/Helsinki")
DAYTIME_START_HOUR = 8
TWO_WEEKS_DAYS = 14


@dataclass(frozen=True)
class HourPrice:
    start: datetime
    cents: float


@dataclass(frozen=True)
class DayPrice:
    day: date
    daytime_average: float
    lowest: float
    highest: float


class PriceLevel(Enum):
    CHEAP = "cheap"
    USUAL = "usual"
    EXPENSIVE = "expensive"


@dataclass(frozen=True)
class DayRating:
    two_weeks: PriceLevel
    year: PriceLevel


def summarize_day(hours: list[HourPrice]) -> DayPrice:
    daytime_cents = [hour.cents for hour in hours if hour.start.hour >= DAYTIME_START_HOUR]
    return DayPrice(hours[0].start.date(), mean(daytime_cents), min(daytime_cents), max(daytime_cents))


def rate_price(cents: float, others: list[float]) -> PriceLevel:
    percentiles = quantiles(others, n=20, method="inclusive")
    low = percentiles[0]
    high = percentiles[-1]
    third = (high - low) / 3
    if low == high:
        return PriceLevel.USUAL
    elif cents < low + third:
        return PriceLevel.CHEAP
    elif cents < high - third:
        return PriceLevel.USUAL
    else:
        return PriceLevel.EXPENSIVE


def rate_day(price: DayPrice, previous_days: list[DayPrice]) -> DayRating:
    averages = [day.daytime_average for day in previous_days]
    two_weeks = [*averages[-(TWO_WEEKS_DAYS - 1):], price.daytime_average]
    return DayRating(
        two_weeks=rate_price(price.daytime_average, two_weeks),
        year=rate_price(price.daytime_average, averages[-365:]),
    )


async def fetch_hour_prices(day: date) -> list[HourPrice]:
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.get("https://api.spot-hinta.fi/TodayAndDayForward")
    response.raise_for_status()

    cents_by_hour = defaultdict(list)
    for quarter in response.json():
        start = datetime.fromisoformat(quarter["DateTime"])
        if start.date() == day:
            cents_by_hour[start.replace(minute=0)].append(quarter["PriceWithTax"] * 100)

    return [HourPrice(start, mean(cents)) for start, cents in sorted(cents_by_hour.items())]


async def fetch_day_prices(first_day: date, end_day: date) -> list[DayPrice]:
    period = {
        "start": datetime.combine(first_day, time(), FINLAND).isoformat(),
        "end": datetime.combine(end_day, time(), FINLAND).isoformat(),
    }
    async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
        response = await client.get("https://sahkotin.fi/prices", params={"fix": "", "vat": "", **period})
    response.raise_for_status()

    hours_by_day = defaultdict(list)
    for hour in response.json()["prices"]:
        start = datetime.fromisoformat(hour["date"]).astimezone(FINLAND)
        hours_by_day[start.date()].append(HourPrice(start, hour["value"]))

    return [summarize_day(hours) for _, hours in sorted(hours_by_day.items())]
