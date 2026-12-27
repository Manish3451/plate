"""Who gets a meal reminder right now? A pure function: no clock, no database, no network inside.

A scheduled job calls it every 5 minutes with the current UTC time. For each person it:
  1. converts UTC to THEIR local time (Asia/Kolkata, Europe/London…)
  2. for each meal reminder that is switched on, checks: is local time inside [meal time, meal time + 5 min)?
  3. skips the meal if they already logged it today (their today, not the server's)

Example at 08:00 UTC = 13:30 in India:
    Manish  lunch 13:30, on, not logged  → remind
    Priya   lunch 13:30, on, logged      → skip
    Alex    lunch 13:30 in London (08:00 there) → not yet
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

WINDOW = timedelta(minutes=5)  # must equal how often the job runs, so each reminder fires exactly once

DEFAULT_TIMES = {
    "breakfast": {"time": "08:30", "on": True},
    "lunch": {"time": "13:30", "on": True},
    "dinner": {"time": "20:30", "on": True},
}

TITLES = {
    "breakfast": "Breakfast time, what did you eat?",
    "lunch": "Lunch time, what did you eat?",
    "dinner": "Dinner time, what did you eat?",
}


@dataclass
class Person:
    id: str
    tz: str  # an IANA time zone name, e.g. "Asia/Kolkata"
    times: dict[str, dict] = field(default_factory=lambda: copy.deepcopy(DEFAULT_TIMES))


@dataclass(frozen=True)
class Reminder:
    user_id: str
    meal: str
    title: str


def parse_hhmm(s: str) -> tuple[int, int]:
    h, m = s.split(":")
    h_i, m_i = int(h), int(m)
    if not (0 <= h_i < 24 and 0 <= m_i < 60 and m_i % 5 == 0):
        raise ValueError("time must be HH:MM in 5-minute steps, e.g. 13:30")
    return h_i, m_i


def due_reminders(now_utc: datetime, people: list[Person], logged: set[tuple[str, str, str]]) -> list[Reminder]:
    """logged = {(user_id, local date "2026-12-27", meal)} for meals already in the log."""
    due = []
    for p in people:
        local_now = now_utc.astimezone(ZoneInfo(p.tz))
        for meal, cfg in p.times.items():
            if not cfg.get("on"):
                continue
            h, m = parse_hhmm(cfg["time"])
            at = local_now.replace(hour=h, minute=m, second=0, microsecond=0)
            if at <= local_now < at + WINDOW and (p.id, local_now.date().isoformat(), meal) not in logged:
                due.append(Reminder(p.id, meal, TITLES.get(meal, "What did you eat?")))
    return due
