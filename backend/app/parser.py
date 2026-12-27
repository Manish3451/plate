"""Meal sentence → items with calories and protein. Two brains, same answer shape.

"Lunch me 2 roti, dal aur thodi salad"
      │
      ▼
SimulatedParser (free, rules + foods.py)   or   LLMParser (paid, OpenRouter, knows any food)
      │
      ▼
{"meal": "lunch", "items": [{"name": "Roti", "qty": 2, "unit": "piece", "kcal": 240, "protein_g": 6}, …],
 "kcal": 460, "protein_g": 17.5, "brain": "simulated"}
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any, Protocol

import httpx

from app.config import Settings
from app.foods import FOODS, Food

MEALS = ("breakfast", "brunch", "lunch", "dinner", "snack")

# Words that name a meal, in English and Hindi/Hinglish.
MEAL_WORDS = {
    "breakfast": "breakfast",
    "nashta": "breakfast",
    "naashta": "breakfast",
    "lunch": "lunch",
    "brunch": "brunch",
    "ब्रंच": "brunch",
    "బ్రంచ్": "brunch",
    "dinner": "dinner",
    "raat": "dinner",
    "snack": "snack",
    "snacks": "snack",
    "టిఫిన్": "breakfast",
    "లంచ్": "lunch",
    "డిన్నర్": "dinner",
    "नाश्ता": "breakfast",
    "नाश्ते": "breakfast",
    "लंच": "lunch",
    "डिनर": "dinner",
}

# Numbers people say. "thoda/thodi" (a little) counts as half a serving.
NUMBER_WORDS = {
    "a": 1,
    "an": 1,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "half": 0.5,
    "ek": 1,
    "do": 2,
    "teen": 3,
    "char": 4,
    "chaar": 4,
    "paanch": 5,
    "aadha": 0.5,
    "little": 0.5,
    "thoda": 0.5,
    "thodi": 0.5,
    "thora": 0.5,
    "thori": 0.5,
    # Earshot writes Hindi words in Hindi script
    "एक": 1,
    "दो": 2,
    "तीन": 3,
    "चार": 4,
    "पांच": 5,
    "पाँच": 5,
    "आधा": 0.5,
    "आधी": 0.5,
    "ఒక": 1,
    "ఒకటి": 1,
    "రెండు": 2,
    "మూడు": 3,
    "నాలుగు": 4,
    "ఐదు": 5,
    "సగం": 0.5,
    "కొంచెం": 0.5,
    "थोड़ा": 0.5,
    "थोड़ी": 0.5,
    "थोडा": 0.5,
    "थोडी": 0.5,
}

# A "word" is digits, Latin letters, or Hindi (Devanagari) letters: Earshot mixes all three in one sentence.
WORD = re.compile(r"\d+(?:\.\d+)?|[a-z]+|[\u0900-\u097F]+|[\u0C00-\u0C7F]+")  # digits, Latin, Hindi, Telugu
TELUGU = re.compile(r"[\u0C00-\u0C7F]+")


def named_meal(text: str) -> str | None:
    """The meal the person said out loud ("lunch me…", "नाश्ते में…"), or None."""
    for word in WORD.findall(text.lower()):
        if word in MEAL_WORDS:
            return MEAL_WORDS[word]
    return None


def meal_by_clock(local_now: datetime) -> str:
    h = local_now.hour
    return "breakfast" if h < 11 else "lunch" if h < 16 else "snack" if h < 18 else "dinner"


def expected_meal(local_now: datetime, logged_today: set[str]) -> tuple[str, bool]:
    """The meal this probably is, from the clock and what's already logged today, and whether we're sure.

        before 10:30  breakfast        10:30–12:00  brunch or lunch?  (not sure: the voice asks)
        12:00–15:30   lunch            15:30–18:30  a snack?          (not sure)
        18:30–22:30   dinner           late night   a snack?          (not sure)
    Also not sure when that meal is already logged today (a second lunch? more likely a snack), which covers
    people who eat at odd times, like intermittent fasting.
    """
    m = local_now.hour * 60 + local_now.minute
    if m < 10 * 60 + 30:
        guess, sure = "breakfast", m >= 4 * 60  # 1 am "breakfast" is really a late snack: ask
    elif m < 12 * 60:
        guess, sure = ("lunch" if {"breakfast", "brunch"} & logged_today else "brunch"), False
    elif m < 15 * 60 + 30:
        guess, sure = "lunch", True
    elif m < 18 * 60 + 30:
        guess, sure = "snack", False
    elif m < 22 * 60 + 30:
        guess, sure = "dinner", True
    else:
        guess, sure = "snack", False
    covered = logged_today | ({"breakfast", "lunch"} if "brunch" in logged_today else set())
    if guess in covered and guess != "snack":
        sure = False
    return guess, sure


def meal_from_text_or_time(text: str, local_now: datetime) -> str:
    """The meal the person named, else a guess from the clock."""
    return named_meal(text) or meal_by_clock(local_now)


def total(items: list[dict[str, Any]]) -> dict[str, float]:
    return {
        "kcal": round(sum(i["kcal"] for i in items)),
        "protein_g": round(sum(i["protein_g"] for i in items), 1),
    }


class Parser(Protocol):
    async def parse(self, text: str, local_now: datetime) -> dict[str, Any]: ...


class SimulatedParser:
    """Free and offline. Finds known foods in the sentence and the number just before each one.

    Steps for "2 roti, dal aur thodi salad":
      1. lower-case and split into words: ["2", "roti", "dal", "aur", "thodi", "salad"]
      2. walk the words; at each one, try the longest food name first ("aloo paratha" before "paratha")
      3. a number (digit or word) right before a food is its quantity; no number = 1
    """

    def __init__(self, foods: list[Food] = FOODS):
        # alias (as a tuple of words) → food, longest aliases first
        self.lookup: dict[tuple[str, ...], Food] = {}
        for food in foods:
            for alias in food.aliases:
                self.lookup[tuple(alias.split())] = food
        self.max_len = max(len(k) for k in self.lookup)

    async def parse(self, text: str, local_now: datetime) -> dict[str, Any]:
        words = WORD.findall(text.lower())
        items: dict[str, dict[str, Any]] = {}
        i = 0
        while i < len(words):
            food, n = self._food_at(words, i)
            if food is None:
                i += 1
                continue
            qty = self._qty_before(words, i)
            item = items.setdefault(food.name, {"name": food.name, "qty": 0.0, "unit": food.unit})
            item["qty"] += qty
            i += n
        out = []
        for food_name, item in items.items():
            food = next(f for f in FOODS if f.name == food_name)
            q = item["qty"]
            out.append(item | {"kcal": round(food.kcal * q), "protein_g": round(food.protein_g * q, 1)})
        return {"meal": meal_from_text_or_time(text, local_now), "items": out, **total(out), "brain": "simulated"}

    def _food_at(self, words: list[str], i: int) -> tuple[Food | None, int]:
        for n in range(self.max_len, 0, -1):
            key = tuple(words[i : i + n])
            if len(key) == n and key in self.lookup:
                return self.lookup[key], n
        # Telugu glues endings onto words: "పప్పుతో" = "with dal", "ఇడ్లీలు" = "idlis". Match the longest food
        # name the word starts with.
        w = words[i]
        if TELUGU.fullmatch(w):
            hits = [(k[0], f) for k, f in self.lookup.items() if len(k) == 1 and TELUGU.fullmatch(k[0])]
            hits = [(a, f) for a, f in hits if w.startswith(a) and len(a) >= 2]
            if hits:
                return max(hits, key=lambda h: len(h[0]))[1], 1
        return None, 1

    def _qty_before(self, words: list[str], i: int) -> float:
        # Look up to three words back: "2 roti", "2 bowls of dal" (unit words in between are skipped).
        for back in (1, 2, 3):
            if i - back < 0:
                break
            w = words[i - back]
            if re.fullmatch(r"\d+(?:\.\d+)?", w):
                return float(w)
            if w in NUMBER_WORDS:
                return float(NUMBER_WORDS[w])
            if w not in (
                "bowl",
                "bowls",
                "plate",
                "plates",
                "glass",
                "glasses",
                "cup",
                "cups",
                "piece",
                "pieces",
                "katori",
                "slice",
                "slices",
                "glass",
                "of",
                "big",
                "small",
            ):
                break  # another word sits between: this number belongs to something else
        return 1.0


PROMPT = """You turn a spoken meal into nutrition numbers. The person may speak English, Hindi or Hinglish.
Return ONLY JSON, exactly this shape:
{"meal": "breakfast|lunch|dinner|snack|null", "items": [{"name": "Roti", "qty": 2, "unit": "piece",
 "kcal": 240, "protein_g": 6}]}
Rules: name in English, sentence case. kcal and protein_g are for the whole qty. Typical Indian home portions
(1 roti ~120 kcal, 1 bowl dal ~180 kcal) unless a size is said. "thoda/thodi" = half a serving.
meal: only if the person named it, else null. No food mentioned: items = []."""


class LLMParser:
    """Paid. Sends the sentence to the model and checks the JSON it returns."""

    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        self.settings = settings
        key = settings.llm_api_key.get_secret_value() if settings.llm_api_key else ""
        self.http = httpx.AsyncClient(
            base_url=settings.llm_base_url,
            timeout=settings.llm_timeout_s,
            transport=transport,
            headers={"Authorization": f"Bearer {key}", "X-Title": "Plate"},
        )

    async def parse(self, text: str, local_now: datetime) -> dict[str, Any]:
        r = await self.http.post(
            "/chat/completions",
            json={
                "model": self.settings.llm_model,
                "messages": [{"role": "system", "content": PROMPT}, {"role": "user", "content": text[:500]}],
                "response_format": {"type": "json_object"},
                "max_tokens": 400,
                "temperature": 0,
            },
        )
        r.raise_for_status()
        raw = r.json()["choices"][0]["message"]["content"]
        data = json.loads(raw[raw.find("{") : raw.rfind("}") + 1])  # tolerate text around the JSON
        items = [
            {
                "name": str(i["name"])[:60],
                "qty": float(i.get("qty", 1)),
                "unit": str(i.get("unit", "serving"))[:30],
                "kcal": round(float(i["kcal"])),
                "protein_g": round(float(i.get("protein_g", 0)), 1),
            }
            for i in data.get("items", [])
            if 0 <= float(i.get("kcal", -1)) <= 3000  # drop nonsense numbers
        ]
        meal = data.get("meal") if data.get("meal") in MEALS else meal_from_text_or_time(text, local_now)
        return {"meal": meal, "items": items, **total(items), "brain": "llm"}


def make_parser(settings: Settings) -> Parser:
    return LLMParser(settings) if settings.use_llm else SimulatedParser()
