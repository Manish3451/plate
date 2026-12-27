"""Targets, the simulated parser and the reminder rule: the logic, with no server around it."""

from datetime import UTC, datetime, timedelta

import pytest

from app.parser import SimulatedParser
from app.reminders import Person, due_reminders, parse_hhmm
from app.reply import reply_line
from app.targets import daily_targets

NOON = datetime(2026, 12, 27, 13, 0)


def test_targets_match_the_mockup():
    assert daily_targets("lose", 72) == {"kcal": 1800, "protein_g": 110}
    assert daily_targets("gain", 72) == {"kcal": 2500, "protein_g": 140}
    assert daily_targets("keep", 72) == {"kcal": 2150, "protein_g": 90}


def test_targets_refuse_nonsense_weight():
    with pytest.raises(ValueError):
        daily_targets("lose", 7)


@pytest.mark.parametrize(
    ("text", "expect"),
    [
        ("Lunch me 2 roti, dal aur thodi salad", {"Roti": 2, "Dal": 1, "Salad": 0.5}),
        ("two eggs and a toast", {"Egg": 2, "Toast": 1}),
        ("do aloo paratha aur dahi", {"Aloo paratha": 2, "Curd": 1}),  # the longer name wins over "paratha"
        ("a glass of milk", {"Milk": 1}),
        ("2 slices of pizza", {"Pizza": 2}),  # "slices" is a unit, not toast
        ("3 idli 1 bowl sambar", {"Idli": 3, "Sambar": 1}),
        # exactly what Earshot heard on 2026-12-27: Hindi words come back in Hindi script
        ("lunch 2 रोटी one bowl of दाल and salad", {"Roti": 2, "Dal": 1, "Salad": 1}),
        ("दो रोटी और थोड़ी सब्जी", {"Roti": 2, "Sabzi": 0.5}),
    ],
)
async def test_simulated_parser_finds_foods_and_amounts(text, expect):
    out = await SimulatedParser().parse(text, NOON)
    assert {i["name"]: i["qty"] for i in out["items"]} == expect
    assert out["brain"] == "simulated"


async def test_parser_names_the_meal_or_guesses_from_the_clock():
    p = SimulatedParser()
    assert (await p.parse("nashta: poha", NOON))["meal"] == "breakfast"
    assert (await p.parse("नाश्ते में पोहा", NOON))["meal"] == "breakfast"
    assert (await p.parse("poha", datetime(2026, 12, 27, 8, 0)))["meal"] == "breakfast"
    assert (await p.parse("dal rice", datetime(2026, 12, 27, 21, 0)))["meal"] == "dinner"


async def test_unknown_food_gives_no_items_and_a_helpful_reply():
    out = await SimulatedParser().parse("I had a quinoa bowl", NOON)
    assert out["items"] == []
    assert "didn't catch" in reply_line(out, 1000)


def test_reply_line():
    parsed = {"items": [{}], "kcal": 460, "protein_g": 17.5}
    assert reply_line(parsed, 1020) == "Logged. 460 kcal, 17.5 g protein. You have 1,020 left today."
    assert reply_line(parsed, -120).endswith("You're 120 over today.")


# Reminders. 08:00 UTC is 13:30 in India and 08:00 in London.
AT_0800_UTC = datetime(2026, 12, 27, 8, 0, tzinfo=UTC)


def lunch_at(t: str, on: bool = True) -> dict:
    return {"lunch": {"time": t, "on": on}}


def test_reminder_fires_at_the_persons_own_time():
    people = [Person("manish", "Asia/Kolkata", lunch_at("13:30"))]
    due = due_reminders(AT_0800_UTC, people, set())
    assert [(r.user_id, r.meal) for r in due] == [("manish", "lunch")]
    assert due[0].title == "Lunch time, what did you eat?"


def test_reminder_uses_time_zone_not_server_clock():
    people = [Person("alex", "Europe/London", lunch_at("13:30"))]
    assert due_reminders(AT_0800_UTC, people, set()) == []


def test_reminder_skipped_when_switched_off_or_already_logged():
    off = [Person("a", "Asia/Kolkata", lunch_at("13:30", on=False))]
    assert due_reminders(AT_0800_UTC, off, set()) == []
    on = [Person("b", "Asia/Kolkata", lunch_at("13:30"))]
    assert due_reminders(AT_0800_UTC, on, {("b", "2026-12-27", "lunch")}) == []


def test_reminder_fires_once_inside_its_five_minute_window():
    people = [Person("m", "Asia/Kolkata", lunch_at("13:30"))]
    # The job runs every 5 minutes: 13:20, 13:25, 13:30, 13:35, 13:40 in India. Only 13:30 may fire.
    runs = [AT_0800_UTC + timedelta(minutes=m) for m in (-10, -5, 0, 5, 10)]
    fired = [run for run in runs if due_reminders(run, people, set())]
    assert fired == [AT_0800_UTC]


def test_times_must_be_in_five_minute_steps():
    assert parse_hhmm("13:30") == (13, 30)
    for bad in ("13:32", "25:00", "noon"):
        with pytest.raises(ValueError):
            parse_hhmm(bad)
