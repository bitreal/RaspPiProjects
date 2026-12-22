#!/usr/bin/env python3
"""Следит за танцполом (Permanto) в reSALE: BFMV + Pendulum, Хельсинки, 02.02.2027.

Запускается из cron раз в 5 минут, шлёт пуш через ntfy. Ничего не покупает.
Зависимостей нет, нужен только Python 3.7+.
  python3 permanto_watch.py --test   разовая проверка и пробный пуш
"""
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timezone

ENV_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")


def read_ntfy_topic():
    with open(ENV_FILE, encoding="utf-8") as f:
        for line in f:
            name, _, value = line.strip().partition("=")
            if name == "NTFY_TOPIC" and value:
                return value
    sys.exit("NTFY_TOPIC не задан в " + ENV_FILE)


NTFY_TOPIC = read_ntfy_topic()
API = os.environ.get("PERMANTO_API", "https://api-cloud.eventim.com/ecom/resale/offer-listing/prd/api/v4/platforms/4/events/22160588/offers")
NTFY = os.environ.get("PERMANTO_NTFY", "https://ntfy.sh/")
PAGE = "https://www.lippu.fi/event/bullet-for-my-valentine-uk-pendulum-au-helsingin-jaahalli-22160588/"
STATE = os.environ.get("PERMANTO_STATE", os.path.expanduser("~/.permanto_watch.json"))
PERMANTO_ID = 673409                 # id категории Permanto на lippu.fi
EVENT_START = datetime(2027, 2, 2, 16, 0, tzinfo=timezone.utc)  # 18:00 в Хельсинки
MAX_FAILS = 3                        # столько неудач подряд, и придёт предупреждение
BACKOFF_S = 14 * 60                  # чуть меньше 15 минут, чтобы не пропустить запуск cron


def request(url, data=None):
    headers = {"User-Agent": "permanto-watch/1.0 (personal ticket alert)", "Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def push(title, message, priority=3):
    try:
        request(NTFY, json.dumps({"topic": NTFY_TOPIC, "title": title, "message": message,
                                  "priority": priority, "click": PAGE}).encode("utf-8"))
        return True
    except Exception as e:
        print("Пуш не отправлен:", e)
        return False


def is_floor(o):
    name = str(o.get("tdlPriceLevelName", "")).lower()
    return (o.get("tdlPriceLevelId") == PERMANTO_ID or "permanto" in name or "seisoma" in name
            or str(o.get("ticketGeneralAdmissions")).lower() == "true")


def load():
    try:
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save(state):
    with open(STATE + ".tmp", "w", encoding="utf-8") as f:
        json.dump(state, f)
    os.replace(STATE + ".tmp", STATE)


def main():
    test = "--test" in sys.argv
    if datetime.now(timezone.utc) >= EVENT_START:
        print("Концерт начался, строку в cron можно удалить.")
        return
    state = load()
    fails = state.get("fails", 0)
    if not test and fails >= MAX_FAILS and time.time() - state.get("last_try", 0) < BACKOFF_S:
        return
    state["last_try"] = time.time()

    try:
        offers = request(API)
        if not isinstance(offers, list) or any(not isinstance(o, dict) or "id" not in o or "tdlPriceLevelName" not in o for o in offers):
            raise ValueError("неожиданный формат ответа")
    except Exception as e:
        print(datetime.now().strftime("%d.%m %H:%M"), "ОШИБКА:", e)
        state["fails"] = fails + 1
        if state["fails"] >= MAX_FAILS and not state.get("warned"):
            state["warned"] = push("Бот не видит ресейл", "%s. Дальше пробую раз в 15 минут." % e, 4)
        save(state)
        if test:
            sys.exit(1)
        return

    if state.get("warned"):
        push("Бот снова работает", "Ресейл опять читается.")
    state.update(fails=0, warned=False)

    floor = [o for o in offers if is_floor(o)]
    known = set(state.get("known", []))
    new = [o for o in floor if o["id"] not in known]
    print(datetime.now().strftime("%d.%m %H:%M"), "предложений: %d, танцпол: %d, новых: %d" % (len(offers), len(floor), len(new)))
    if new:
        lines = ["%s шт., %s € за всё, %s" % (o.get("numberOfTickets"), o.get("buyerPayableAmountOffer"), o["tdlPriceLevelName"]) for o in new]
        if push("Танцпол появился!", "\n".join(lines), 5):
            known |= {o["id"] for o in new}
    state["known"] = sorted(known & {o["id"] for o in floor})

    today = datetime.now().strftime("%Y-%m-%d")
    if test:
        print("Пробный пуш:", "отправлен" if push("Бот работает", "Проверка: ресейл читается, предложений %d." % len(offers)) else "НЕ отправлен")
    elif state.get("alive") != today and datetime.now().hour >= 9:
        if push("Бот работает", "Предложений в ресейле: %d, танцпола: %d." % (len(offers), len(floor)), 2):
            state["alive"] = today
    save(state)


if __name__ == "__main__":
    main()
