"""The reminder job: what the scheduler runs every 5 minutes (a Modal cron on Day 3).

    now (UTC) ──▶ store.people() ──▶ due_reminders() ──▶ send each one ──▶ list of what was sent

Sending is passed in (a function), so tests use a fake and Day 2 plugs in real Web Push.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta

from app.reminders import Reminder, due_reminders
from app.store import Store

Sender = Callable[[dict, Reminder], None]  # (push subscription, reminder) → sends it


def run_reminders(store: Store, now_utc: datetime, send: Sender) -> list[Reminder]:
    people = store.people()
    # People live in many time zones, so "today" can be three different dates at once: ask for all of them.
    days = {(now_utc + timedelta(hours=h)).date().isoformat() for h in (-12, 0, 14)}
    due = due_reminders(now_utc, people, store.logged_on(days))
    sent = []
    for r in due:
        profile = store.get_profile(r.user_id)
        if profile and profile["push"]:  # no subscription = they never tapped "Allow reminders"
            if send(profile["push"], r) is not False:  # False = this push failed (logged); the others still go
                sent.append(r)
    return sent
