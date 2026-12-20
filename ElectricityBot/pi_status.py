import json
import shutil
import subprocess
import time
from datetime import datetime, timedelta
from pathlib import Path

BOT_START = time.monotonic()


def is_raspberry_pi() -> bool:
    model = Path("/proc/device-tree/model")
    return model.exists() and "Raspberry Pi" in model.read_text()


def format_duration(duration: timedelta) -> str:
    total_hours, minutes = divmod(int(duration.total_seconds()) // 60, 60)
    days, hours = divmod(total_hours, 24)
    if days:
        return f"{days} дн {hours} ч"
    elif hours:
        return f"{hours} ч {minutes} мин"
    else:
        return f"{minutes} мин"


def read_uptime() -> timedelta:
    return timedelta(seconds=float(Path("/proc/uptime").read_text().split()[0]))


def read_temperature() -> float:
    return int(Path("/sys/class/thermal/thermal_zone0/temp").read_text()) / 1000


def read_memory_megabytes() -> dict[str, int]:
    rows = [line.split() for line in Path("/proc/meminfo").read_text().splitlines()]
    return {row[0].rstrip(":"): int(row[1]) // 1024 for row in rows}


def read_undervoltage_offsets() -> list[timedelta]:
    journal = subprocess.run(
        ["journalctl", "-k", "-b", "-o", "json", "--no-pager"],
        capture_output=True, text=True, check=True, timeout=30,
    )
    entries = [json.loads(line) for line in journal.stdout.splitlines()]
    return [
        timedelta(microseconds=int(entry["__MONOTONIC_TIMESTAMP"]))
        for entry in entries
        if "Undervoltage detected" in str(entry.get("MESSAGE"))
    ]


def describe_undervoltage(boot_time: datetime) -> str:
    offsets = read_undervoltage_offsets()
    if offsets:
        return f"{len(offsets)}, последняя {boot_time + offsets[-1]:%d.%m в %H:%M}"
    else:
        return "не было"


def describe_pi(now: datetime) -> str:
    uptime = read_uptime()
    memory = read_memory_megabytes()
    disk = shutil.disk_usage("/")
    gigabyte = 1024 ** 3
    return "\n".join([
        f"Pi работает: {format_duration(uptime)}",
        f"Бот работает: {format_duration(timedelta(seconds=time.monotonic() - BOT_START))}",
        f"Температура: {read_temperature():.0f} °C",
        f"Память: свободно {memory['MemAvailable']} из {memory['MemTotal']} МБ",
        f"Диск: свободно {disk.free / gigabyte:.1f} из {disk.total / gigabyte:.1f} ГБ",
        f"Просадки питания с включения: {describe_undervoltage(now - uptime)}",
    ])
