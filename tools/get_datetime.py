"""get_datetime tool — the current date and time, Gregorian and Jalali."""
from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import jdatetime

import config

SUMMARY = "Current date and time (Tehran by default), Jalali and Gregorian"
HINT = "You do not know today's date or the time: call get_datetime whenever they matter."

TOOL_SCHEMA = {
    "type": "function",
    "function": {
        "name": "get_datetime",
        "description": (
            "Get the current date and time, in both the Jalali (Persian, Solar Hijri) and "
            "the Gregorian calendar. Use it whenever the answer depends on today's date, "
            "the time, the weekday, or how long until/since a date — you do not know "
            "today's date otherwise."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "timezone": {
                    "type": "string",
                    "description": "IANA time zone, e.g. 'Asia/Tehran' (default), 'Europe/Berlin', 'America/Toronto'.",
                },
            },
            "required": [],
        },
    },
}

FA_MONTHS = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
             "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"]
FA_WEEKDAYS = ["دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه"]  # Monday first
FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def describe(now: datetime) -> str:
    j = jdatetime.date.fromgregorian(date=now.date())
    off = now.strftime("%z")
    off = f"UTC{off[:3]}:{off[3:]}" if off else "UTC"
    fa = f"{FA_WEEKDAYS[now.weekday()]} {j.day} {FA_MONTHS[j.month - 1]} {j.year}".translate(FA_DIGITS)
    return (
        f"Now in {now.tzinfo}: {now:%Y-%m-%d %H:%M} ({off}), {now:%A}.\n"
        f"Jalali (Solar Hijri): {j.year:04d}-{j.month:02d}-{j.day:02d} — {fa}\n"
        f"Gregorian: {now:%A %-d %B %Y}\n"
        f"ISO 8601: {now.isoformat(timespec='seconds')}"
    )


async def execute(timezone: str | None = None) -> str:
    name = (timezone or config.PANEL_TZ or "Asia/Tehran").strip()
    try:
        tz = ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return f"Error: unknown time zone '{name}'. Use an IANA name such as 'Asia/Tehran'."
    return describe(datetime.now(tz))
