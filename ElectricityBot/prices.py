from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from statistics import mean

import httpx


@dataclass(frozen=True)
class HourPrice:
    start: datetime
    cents: float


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
