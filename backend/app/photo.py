"""Photo logging: a picture of the plate → a first guess → the voice asks only what the picture can't settle.

    📷 photo ──► Vision.look() ──► items, each with "how sure" and a look-alike
                                      │
                   plan_questions() ──┤  "Is this sambar or dal?"   (two foods look alike)
                                      │  "Rice: about 1 bowl?"     (the amount is a guess)
                                      ▼
                 answer() for each reply ──► when no questions are left, the meal is logged

Why ask at all? A photo has no ruler: a small bowl up close looks like a big bowl far away, and sambar
and dal can be the same colour. The plate is our ruler (a dinner plate is ~25–28 cm), but a person's
one-word answer is still more accurate than any guess, so the voice asks, at most MAX_QUESTIONS times.

Two brains, like the text parser:
  - NoVision (free, the default): sees nothing, so the voice simply asks "what's on the plate?"
  - LLMVision (paid, OpenRouter): a vision model makes the first guess. Its "sure" number is the model's own
    opinion of itself, which is often too confident, so known look-alikes are asked about anyway.
"""

from __future__ import annotations

import base64
import json
import re
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

from app.config import Settings
from app.foods import FOODS, Food
from app.parser import NUMBER_WORDS, WORD

MAX_QUESTIONS = 3
SURE_ENOUGH = 0.75  # below this, ask "is it X or Y?"
MAX_IMAGE = 5_000_000

# Foods that look alike on a plate. If the model names one of these and isn't very sure, we ask.
LOOKALIKES: dict[str, tuple[str, ...]] = {
    "Sambar": ("Dal",),
    "Dal": ("Sambar",),
    "Rice": ("Upma",),
    "Upma": ("Pongal", "Poha", "Rice"),  # eval 2026-12-27: every model called ven pongal "upma"
    "Pongal": ("Upma",),
    "Poha": ("Upma",),
    "Roti": ("Paratha",),
    "Paratha": ("Roti",),
    "Curd": ("Milk",),
    "Chole": ("Rajma",),
    "Rajma": ("Chole",),
}
YES_WORDS = {"yes", "yeah", "yep", "right", "correct", "haan", "han", "ha", "sahi", "हाँ", "हां", "सही", "అవును", "సరే"}

BY_NAME: dict[str, Food] = {f.name.lower(): f for f in FOODS}
BY_ALIAS: dict[str, Food] = {a: f for f in FOODS for a in f.aliases}


def known(name: str) -> Food | None:
    low = name.strip().lower()
    return BY_NAME.get(low) or BY_ALIAS.get(low)


def priced(name: str, qty: float, kcal_guess: float = 0, protein_guess: float = 0) -> dict[str, Any]:
    """One item with its numbers. Known foods use our table (same numbers as typed logs); others, the guess."""
    f = known(name)
    if f:
        kcal, protein, unit, name = f.kcal * qty, f.protein_g * qty, f.unit, f.name
    else:
        kcal, protein, unit, name = kcal_guess, protein_guess, "serving", name.strip()[:60].capitalize()
    return {"name": name, "qty": qty, "unit": unit, "kcal": round(kcal), "protein_g": round(protein, 1)}


@dataclass
class Seen:
    """One food the photo seems to show."""

    item: dict[str, Any]  # name, qty, unit, kcal, protein_g (as priced())
    sure: float = 1.0  # 0–1: how sure the brain is about the NAME
    maybe: str | None = None  # the look-alike it might be instead
    amount_sure: bool = True  # False: the amount is a guess worth asking about


@dataclass
class Look:
    ok: bool = True
    problem: str | None = None  # "not_food" | "unclear"
    items: list[Seen] = field(default_factory=list)
    brain: str = "none"


class Vision(Protocol):
    async def look(self, image: bytes, mime: str) -> Look: ...


class NoVision:
    """Free: sees nothing. The talk then just asks what's on the plate (the photo is only a reminder)."""

    async def look(self, image: bytes, mime: str) -> Look:
        return Look(brain="none")


PROMPT = """You look at a photo of a meal, usually Indian home food, and list the foods you see.
Return ONLY JSON:
{"problem": null, "items": [{"name": "Rice", "sure": 0.9, "maybe": null, "qty": 1, "amount_sure": true,
  "kcal": 200, "protein_g": 4}]}
- problem: "not_food" if there is no food, "unclear" if too dark or blurry to tell, else null.
- name: in English. Use these names and units when they fit (qty is in that unit): {table}
- sure: 0 to 1, how sure you are of the name. Be honest: sambar and dal, rice and upma look alike.
- maybe: the food it could be instead, if you are unsure, else null.
- qty: judge the size against the plate (a dinner plate is about 26 cm across) or a katori (about 150 ml).
- amount_sure: false if part of the food is hidden, the bowl depth is unclear, or you can't judge the size.
- kcal and protein_g: for the whole qty, typical Indian home cooking."""


class LLMVision:
    """Paid. Sends the (already shrunk) photo to a vision model on OpenRouter."""

    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        key = settings.llm_api_key.get_secret_value() if settings.llm_api_key else ""
        self.model = settings.vision_model
        self.http = httpx.AsyncClient(
            base_url=settings.llm_base_url,
            timeout=40.0,
            transport=transport,
            headers={"Authorization": f"Bearer {key}", "X-Title": "Plate"},
        )

    async def look(self, image: bytes, mime: str) -> Look:
        table = "; ".join(f"{f.name} ({f.unit})" for f in FOODS)
        url = f"data:{mime};base64,{base64.b64encode(image).decode()}"
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": PROMPT.replace("{table}", table)},
                {"role": "user", "content": [{"type": "image_url", "image_url": {"url": url}}]},
            ],
            "response_format": {"type": "json_object"},
            "max_tokens": 600,
            "temperature": 0,
            "reasoning": {"enabled": False},  # no "thinking": faster, and it can't eat the whole token budget
        }
        r = await self.http.post("/chat/completions", json=body)
        if r.status_code == 400:  # some models refuse the "no thinking" switch: ask again without it
            body.pop("reasoning")
            r = await self.http.post("/chat/completions", json=body)
        r.raise_for_status()
        raw = r.json()["choices"][0]["message"]["content"]
        return read_look(json.loads(raw[raw.find("{") : raw.rfind("}") + 1]), brain="llm")


def read_look(data: dict[str, Any], brain: str = "llm") -> Look:
    """The model's JSON → a Look, dropping anything that doesn't make sense."""
    problem = data.get("problem")
    if problem in ("not_food", "unclear"):
        return Look(ok=False, problem=problem, brain=brain)
    seen = []
    for i in data.get("items", [])[:8]:
        try:
            qty = min(max(float(i.get("qty", 1)), 0.25), 10)
            kcal = float(i.get("kcal", 0))
            if not str(i.get("name", "")).strip() or not 0 <= kcal <= 3000:
                continue
            name = re.sub(r"\s*\(.*\)\s*$", "", str(i["name"]))  # "Roti (piece)": models copy our table's unit
            item = priced(name, qty, kcal, float(i.get("protein_g", 0)))
            maybe = str(i["maybe"]).strip() if i.get("maybe") else None
            seen.append(Seen(item, min(max(float(i.get("sure", 1)), 0), 1), maybe, bool(i.get("amount_sure", True))))
        except (TypeError, ValueError, KeyError):
            continue
    return Look(items=seen, brain=brain)


def make_vision(settings: Settings) -> Vision:
    return LLMVision(settings) if settings.use_vision else NoVision()


# ---- the questions ----


def plan_questions(look: Look) -> list[dict[str, Any]]:
    """Which questions to ask, most useful first: names before amounts (a wrong name is the bigger error)."""
    qs: list[dict[str, Any]] = []
    for n, s in enumerate(look.items):
        partners = LOOKALIKES.get(s.item["name"], ())
        maybe = s.maybe or (partners[0] if partners else None)  # the model may not flag a known look-alike
        # Ask when the model is unsure, or when it's a known look-alike pair and the model isn't very sure.
        unsure = s.sure < SURE_ENOUGH or (bool(partners) and s.sure < 0.9)
        if maybe and unsure and maybe.lower() != s.item["name"].lower():
            qs.append({"kind": "which", "item": n, "options": [s.item["name"], priced(maybe, 1)["name"]]})
    for n, s in sorted(enumerate(look.items), key=lambda p: -p[1].item["kcal"]):  # biggest calories first
        if not s.amount_sure:
            qs.append({"kind": "amount", "item": n})
    return qs[:MAX_QUESTIONS]


def number_in(text: str) -> float | None:
    for w in WORD.findall(text.lower()):
        if re.fullmatch(r"\d+(?:\.\d+)?", w):
            return float(w)
        if w in NUMBER_WORDS and w not in ("a", "an"):
            return float(NUMBER_WORDS[w])
    return None


def answer(q: dict[str, Any], items: list[dict[str, Any]], heard: str) -> bool:
    """Apply one spoken answer to the items. Returns True if the answer changed something."""
    item = items[q["item"]]
    low = heard.lower()
    words = set(WORD.findall(low))
    if q["kind"] == "which":
        for option in q["options"]:
            f = known(option)
            names = {option.lower(), *(f.aliases if f else ())}
            if any((n in words) if " " not in n else (n in low) for n in names):
                if option != item["name"]:
                    items[q["item"]] = priced(option, item["qty"], item["kcal"], item["protein_g"])
                    return True
                return False
        return False  # "yes", silence or something else: keep the first guess
    n = number_in(heard)  # amount
    if n is None or n <= 0 or n > 10 or n == item["qty"]:
        return False
    old = item["qty"]
    item.update(priced(item["name"], n, item["kcal"] * n / old, item["protein_g"] * n / old))
    return True


def amount_phrase(item: dict[str, Any], units: dict[str, str]) -> str:
    unit = units.get(item["unit"], item["unit"])
    return f"{item['qty']:g} {unit}"
