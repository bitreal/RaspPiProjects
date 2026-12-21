import logging
import os
import time
from datetime import datetime, timedelta
from pathlib import Path

import httpx
from telegram.ext import Application, ContextTypes

from price_report import describe_auto_message
from prices import FINLAND

LAST_SENT_FILE = Path(__file__).with_name("last_sent_day.txt")


def is_sent_today(now: datetime) -> bool:
    return LAST_SENT_FILE.exists() and LAST_SENT_FILE.read_text() == now.date().isoformat()


async def send_tomorrow_prices(context: ContextTypes.DEFAULT_TYPE) -> None:
    now = datetime.now(FINLAND)
    if now.hour < 15 or is_sent_today(now):
        return

    try:
        text = await describe_auto_message("цены на завтра", now.date() + timedelta(days=1))
    except httpx.HTTPError:
        logging.exception("Failed to load prices for tomorrow")
        text = None
    if text is None and now.hour >= 20:
        text = "Цен на завтра так и нет"
    if text:
        await context.bot.send_message(os.environ["CHAT_ID"], text)
        LAST_SENT_FILE.write_text(now.date().isoformat())


def schedule_notifications(application: Application) -> None:
    interval = 300
    application.job_queue.run_repeating(
        send_tomorrow_prices,
        interval=interval,
        first=interval - time.time() % interval + 1,
        job_kwargs={"misfire_grace_time": 60},
    )
