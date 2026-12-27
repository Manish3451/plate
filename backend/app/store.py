"""Where profiles and meals live. SQLite for now (one file, zero setup); Supabase on Day 3 (same tables).

profiles: id │ goal │ weight_kg │ target_kg │ kcal │ protein_g │ tz │ times (JSON) │ push (JSON)
meals:    id │ user_id │ day (local date) │ meal │ text │ items (JSON) │ kcal │ protein_g │ brain │ at (UTC)
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from app.reminders import DEFAULT_TIMES, Person

SCHEMA = """
CREATE TABLE IF NOT EXISTS profiles (
  id TEXT PRIMARY KEY, goal TEXT NOT NULL, weight_kg REAL NOT NULL, target_kg REAL,
  kcal INTEGER NOT NULL, protein_g INTEGER NOT NULL, tz TEXT NOT NULL,
  times TEXT NOT NULL, push TEXT
);
CREATE TABLE IF NOT EXISTS meals (
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT NOT NULL, day TEXT NOT NULL, meal TEXT NOT NULL,
  text TEXT NOT NULL, items TEXT NOT NULL, kcal INTEGER NOT NULL, protein_g REAL NOT NULL,
  brain TEXT NOT NULL, at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS meals_by_day ON meals (user_id, day);
"""


class Store:
    def __init__(self, path: str = "plate.db"):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self._migrate()
        # Called after every write. On Modal it saves the database file to the shared volume right away,
        # so the reminder job (another container) sees new meals and subscriptions. Locally: does nothing.
        self.after_write: Callable[[], None] = lambda: None

    def _migrate(self) -> None:
        """Columns added after the first version. Old databases get them with a default."""
        cols = {r["name"] for r in self.db.execute("PRAGMA table_info(profiles)")}
        if "lang" not in cols:
            self.db.execute("ALTER TABLE profiles ADD COLUMN lang TEXT NOT NULL DEFAULT 'hinglish'")
            self.db.commit()

    def _commit(self) -> None:
        self.db.commit()
        self.after_write()

    # profiles
    def save_profile(
        self,
        uid: str,
        goal: str,
        weight_kg: float,
        target_kg: float | None,
        kcal: int,
        protein_g: int,
        tz: str,
        lang: str = "hinglish",
    ) -> None:
        old = self.get_profile(uid)
        times = old["times"] if old else DEFAULT_TIMES
        self.db.execute(
            "INSERT OR REPLACE INTO profiles (id, goal, weight_kg, target_kg, kcal, protein_g, tz, times, push, lang)"
            " VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                uid,
                goal,
                weight_kg,
                target_kg,
                kcal,
                protein_g,
                tz,
                json.dumps(times),
                json.dumps(old["push"]) if old and old["push"] else None,
                lang,
            ),
        )
        self._commit()

    def get_profile(self, uid: str) -> dict[str, Any] | None:
        row = self.db.execute("SELECT * FROM profiles WHERE id = ?", (uid,)).fetchone()
        if row is None:
            return None
        d = dict(row)
        d["times"] = json.loads(d["times"])
        d["push"] = json.loads(d["push"]) if d["push"] else None
        return d

    def set_times(self, uid: str, times: dict[str, dict]) -> None:
        self.db.execute("UPDATE profiles SET times = ? WHERE id = ?", (json.dumps(times), uid))
        self._commit()

    def set_lang(self, uid: str, lang: str) -> None:
        self.db.execute("UPDATE profiles SET lang = ? WHERE id = ?", (lang, uid))
        self._commit()

    def set_meal_name(self, uid: str, meal_id: int, meal: str) -> None:
        """Move a logged entry to another meal ("that was my brunch, not lunch")."""
        self.db.execute("UPDATE meals SET meal = ? WHERE id = ? AND user_id = ?", (meal, meal_id, uid))
        self._commit()

    def set_push(self, uid: str, subscription: dict) -> None:
        self.db.execute("UPDATE profiles SET push = ? WHERE id = ?", (json.dumps(subscription), uid))
        self._commit()

    def people(self) -> list[Person]:
        rows = self.db.execute("SELECT id, tz, times FROM profiles").fetchall()
        return [Person(r["id"], r["tz"], json.loads(r["times"])) for r in rows]

    # meals
    def add_meal(self, uid: str, day: str, parsed: dict[str, Any], text: str) -> int:
        cur = self.db.execute(
            "INSERT INTO meals (user_id, day, meal, text, items, kcal, protein_g, brain, at)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (
                uid,
                day,
                parsed["meal"],
                text,
                json.dumps(parsed["items"]),
                parsed["kcal"],
                parsed["protein_g"],
                parsed["brain"],
                datetime.now(UTC).isoformat(timespec="seconds"),
            ),
        )
        self._commit()
        return int(cur.lastrowid)

    def set_items(self, uid: str, meal_id: int, items: list[dict[str, Any]]) -> None:
        """Replace a logged entry's foods (an edit). No foods left = the entry is deleted."""
        if not items:
            self.delete_meal(uid, meal_id)
            return
        kcal = round(sum(i["kcal"] for i in items))
        protein = round(sum(i["protein_g"] for i in items), 1)
        self.db.execute(
            "UPDATE meals SET items = ?, kcal = ?, protein_g = ? WHERE id = ? AND user_id = ?",
            (json.dumps(items), kcal, protein, meal_id, uid),
        )
        self._commit()

    def delete_meal(self, uid: str, meal_id: int) -> bool:
        cur = self.db.execute("DELETE FROM meals WHERE id = ? AND user_id = ?", (meal_id, uid))
        self._commit()
        return cur.rowcount == 1

    def day_meals(self, uid: str, day: str) -> list[dict[str, Any]]:
        rows = self.db.execute("SELECT * FROM meals WHERE user_id = ? AND day = ? ORDER BY id", (uid, day)).fetchall()
        return [dict(r) | {"items": json.loads(r["items"])} for r in rows]

    def logged_on(self, days: set[str]) -> set[tuple[str, str, str]]:
        """{(user_id, day, meal)} for the given local dates: what the reminder job must skip."""
        if not days:
            return set()
        marks = ",".join("?" * len(days))
        rows = self.db.execute(f"SELECT DISTINCT user_id, day, meal FROM meals WHERE day IN ({marks})", tuple(days))
        out = {(r["user_id"], r["day"], r["meal"]) for r in rows}
        # brunch counts as breakfast AND lunch: no "lunch time!" reminder right after someone's brunch
        out |= {(u, d, m) for u, d, meal in list(out) if meal == "brunch" for m in ("breakfast", "lunch")}
        return out
