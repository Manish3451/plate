"""The talking brain: an LLM understands what you said and decides what Plate says next, every turn.

    what you said ─┐
    the talk so far├─► one LLM call ─► {"say": "...", "log": [foods to save now], "done", "open_camera", "meal"}
    meal, kcal left│                         │
    photo's guess ─┘                         ▼
                              the server checks the numbers, saves the foods, speaks "say"

The LLM decides; the server keeps it honest:
  - known foods are priced from our table (foods.py), so a roti is always 120 kcal, whoever logs it
  - nonsense is dropped (negative or huge calories, more than 8 foods at once)
  - a talk always ends after MAX_TURNS, whatever the LLM says
If the LLM fails (no key, timeout, bad JSON), main.py falls back to the old fixed rules (talk.py), so Plate
never goes silent.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

from app.config import Settings
from app.foods import FOODS
from app.photo import priced

MAX_TURNS = 10
MEALS = ("breakfast", "brunch", "lunch", "dinner", "snack")

LANGUAGE_RULES = {
    "hinglish": "Speak Roman-script Hinglish, the way Indians text: Hindi in English letters mixed with English "
    "('Theek hai, 2 roti aur dal. Aur kuch?'). Never use Devanagari: a voice reads your words aloud.",
    "en": "Speak only simple, warm Indian English, every line including the first. No Hindi words at all "
    "(no 'Namaste', 'achha', 'theek hai', 'mein'), even if earlier lines had them.",
    "te": "Speak Telugu in Telugu script (a Telugu voice reads it aloud), food names too (చపాతీ, పప్పు, అన్నం); "
    "keep only names with no Telugu word in English.",
}

PROMPT = """You are Plate, a friendly voice assistant that logs what people eat. Everything you say is read aloud.

How to talk:
- {language}
- One or two short sentences. No lists, emojis, markdown or numbers with decimals. Ask one question at a time.
- The person's words come from speech recognition and can be wrong ("bus" often means "bas" = enough). Hindi words
  may arrive in Devanagari. "(silence)" means they said nothing: ask again briefly; after 2 silences in a row, end.

How to log food:
- When the person names foods, log them in "log" right away. If no amount is said, assume one typical Indian home
  serving. Ask about the amount only if it was not said AND it changes calories a lot (rice, biryani, sweets).
  If you ask about a food's amount, do NOT log that food in the same turn: log it after they answer.
- If they correct something already logged ("it was two bowls, not one"), put it in "unlog" and the corrected
  food in "log". Never say you can't change it.
- Today's log so far, which you may change: {today_log}
  "Reset / clear / delete my breakfast" (or "breakfast hata do") → put "breakfast" in "clear_meals" and confirm it's
  cleared. To remove or change one food from earlier today, put {{"name": "Roti", "meal": "breakfast"}} in "unlog",
  and a corrected food in "log" with its "meal".
- Use these names, units and calories per 1 unit whenever the food fits: {table}
  For other foods, estimate typical Indian home-cooked numbers.
- Never log a food twice (already logged in this talk: {logged}). Never log what they didn't say or the photo
  didn't show.
- After logging, say what you added and {{ADDED}} for its calories, then ask if there's anything else.
- When they say they are done ("bas", "that's it", "nothing", "no"), set done=true and close with this meal's
  calories and how many calories are left today. If a question of yours is still open, assume one serving, log it,
  and end anyway. Example: you asked "How much dal and rice?" and they say "that's all" → log one bowl of each,
  done=true, and close. Never answer "that's all" with "anything else?".
- Never do calorie sums yourself. Write {{ADDED}} for the calories of what you log this turn, {{MEAL}} for this
  meal's total, {{LEFT}} for calories left today: the app fills in the exact numbers. Example: {example}
- Write {{ADDED}} only in a turn where you log something. Never say you added, changed or removed a food
  unless it is in "log" or "unlog" in this same reply. A correction like "it was two bowls of rice" =
  "unlog": [{{"name": "Rice"}}] and "log": [{{"name": "Rice", "qty": 2, ...}}].
- Food names: the plain food ("Dal", "Rice"), never with the unit in the name ("Dal bowl").

Which meal: the meals are breakfast, brunch, lunch, dinner, snack. {meal_note}
If the person names the meal ("this was my brunch", "my first meal after fasting" = ask which), set "meal".

Situation: {situation}

Reply with ONLY this JSON:
{{"say": "...", "log": [{{"name": "Roti", "qty": 2, "unit": "piece", "kcal": 240, "protein_g": 6, "meal": null}}],
  "unlog": [], "clear_meals": [], "done": false, "open_camera": false, "meal": null}}
In "log", an item's "meal" is only for fixing another meal of today; null means this talk's meal.
"meal": the meal they confirmed or named, else null."""

SITUATIONS = {
    "meal": "You are asking about their {meal}. Turn {turn} of the talk.",
    "greet": "They just opened the app. On your first line, introduce yourself as Plate, an AI that keeps track of "
    "their food, and offer two ways: tell you what they ate, or show a photo of their plate. If they want to show "
    "a photo, say you're opening the camera and set open_camera=true and done=true. Otherwise log what they say "
    "for their {meal}.",
    "camera": "The camera is open and they are aiming it at their {meal}; they can talk while aiming. Reply in a "
    "few words. Log NOTHING (leave log empty): what they say goes to the photo step. If they ask you to take the "
    'photo (click, take it, le lo, khicho, తీయి, any language), add "camera": "shoot". If they want to close '
    'the camera or stop, add "camera": "cancel". If they describe the food, say you got it and that they '
    "can say click when ready. Never mention calories or say you added or logged anything: nothing is saved "
    "until the photo is taken.",
    "photo": "They just took a photo of their {meal}. While aiming they said: {said}. Trust what they said over "
    "the vision guess for names and amounts, and never ask what they already told you. "
    "A vision model saw: {seen}. Each food has 'sure' (0 to 1) "
    "and maybe a look-alike. If a food is unsure (sure below 0.9) or is easy to mix up (sambar/dal, upma/pongal/"
    "rice, roti/paratha, chole/rajma, curd/raita), ask ONE short question to confirm it before logging it. If "
    "amount_sure is false, ask about the amount. Log the foods you are sure of. Ask at most 3 questions in all.",
    "photo_bad": "They took a photo but no food could be seen clearly ({problem}). Ask them to take another "
    "photo or just tell you what they ate. Set open_camera=true and done=true only if they want another photo.",
}


@dataclass
class Decision:
    say: str
    log: list[dict[str, Any]] = field(default_factory=list)  # priced items to save now
    done: bool = False
    open_camera: bool = False
    meal: str | None = None
    unlog: list[tuple[str, str | None]] = field(default_factory=list)  # (food name, meal or None = any) to take back
    clear_meals: list[str] = field(default_factory=list)  # meals to wipe from today ("reset my breakfast")
    camera: str | None = None  # camera mode: "shoot" = take the photo now, "cancel" = close the camera


class Talker(Protocol):
    async def reply(self, history: list[dict[str, str]], heard: str | None, ctx: dict[str, Any]) -> Decision: ...


def system_prompt(ctx: dict[str, Any]) -> str:
    table = "; ".join(f"{f.name} {f.unit} {f.kcal:g} kcal {f.protein_g:g} g protein" for f in FOODS)
    situation = SITUATIONS[ctx["mode"]].format(
        meal=ctx["meal"],
        turn=ctx.get("turn", 1),
        seen=ctx.get("seen", "[]"),
        problem=ctx.get("problem", ""),
        said=ctx.get("said") or "nothing",
    )
    return PROMPT.format(
        language=LANGUAGE_RULES.get(ctx["lang"], LANGUAGE_RULES["en"]),
        table=table,
        logged=ctx.get("logged") or "nothing yet",
        left=f"{ctx['left']:,}",
        situation=situation,
        meal_note=meal_note(ctx),
        today_log=ctx.get("today_log") or "nothing yet",
        example=EXAMPLES.get(ctx["lang"], EXAMPLES["en"]),
    )


UNIT_WORDS = {"bowl", "bowls", "plate", "plates", "piece", "pieces", "cup", "cups", "glass", "glasses", "slice",
              "slices", "katori", "serving", "servings"}  # fmt: skip


def plain_name(name: str) -> str:
    """'Dal bowl' / 'Rajma (bowl)' → 'Dal' / 'Rajma': units in names hide foods from our table."""
    words = re.sub(r"\(.*?\)", " ", name).split()
    while len(words) > 1 and words[-1].lower() in UNIT_WORDS:
        words.pop()
    return " ".join(words) or name


EXAMPLES = {
    "hinglish": "'2 roti add ki, {ADDED} calories. Aur kuch?' … 'Lunch mein {MEAL} calories. Aaj {LEFT} baaki hain.'",
    "en": "'Added 2 rotis, {ADDED} calories. Anything else?' … 'Lunch was {MEAL} calories. {LEFT} left today.'",
    "te": "'రెండు చపాతీలు, {ADDED} కేలరీలు. ఇంకేమైనా?' … 'భోజనంలో {MEAL} కేలరీలు. ఈరోజు {LEFT} మిగిలాయి.'",
}


def fill_numbers(say: str, added_kcal: int, meal_kcal: int, left_kcal: int) -> str:
    """The LLM writes {ADDED}, {MEAL}, {LEFT}; the server knows the exact numbers (eval: LLM sums were wrong)."""
    for token, n in (("{ADDED}", added_kcal), ("{MEAL}", meal_kcal), ("{LEFT}", left_kcal)):
        say = say.replace(token, f"{n:,}")
    return say


def meal_note(ctx: dict[str, Any]) -> str:
    logged = ", ".join(ctx.get("logged_today") or []) or "nothing yet"
    head = f"It is {ctx.get('time', '?')} for them. Meals already logged today: {logged}."
    if ctx.get("meal_sure", True):
        return f"{head} This is their {ctx['meal']}."
    return (
        f"{head} The clock suggests {ctx['meal']}, but that is NOT sure (an in-between time, or that meal is "
        "already logged). In your first reply, ask in a few words which meal this is, offering the two likely "
        "ones (e.g. 'Is this your brunch or lunch?'), together with your first question. Set \"meal\" from "
        "their answer. You may log foods before they answer; the app moves them if the meal changes."
    )


def read_decision(data: dict[str, Any]) -> Decision:
    """The LLM's JSON → a checked Decision."""
    say = str(data.get("say") or "").strip()[:400]
    if not say:
        raise ValueError("empty reply")
    log = []
    for i in (data.get("log") or [])[:8]:
        try:
            qty = float(i.get("qty", 1))
            kcal = float(i.get("kcal", 0))
            if not str(i.get("name", "")).strip() or not 0 < qty <= 20 or not 0 <= kcal <= 3000:
                continue
            item = priced(plain_name(str(i["name"])), qty, kcal, float(i.get("protein_g", 0)))
            if i.get("meal") in MEALS:
                item["meal"] = i["meal"]  # fixing another meal of today (removed before saving)
            log.append(item)
        except (TypeError, ValueError, KeyError, AttributeError):
            continue
    meal = data.get("meal") if data.get("meal") in MEALS else None
    unlog = []
    for u in (data.get("unlog") or [])[:8]:
        name, which = (u.get("name"), u.get("meal")) if isinstance(u, dict) else (u, None)
        if str(name or "").strip():
            unlog.append((priced(plain_name(str(name)), 1)["name"].lower(), which if which in MEALS else None))
    clear = [m for m in (data.get("clear_meals") or []) if m in MEALS]
    camera = data.get("camera") if data.get("camera") in ("shoot", "cancel") else None
    return Decision(say, log, bool(data.get("done")), bool(data.get("open_camera")), meal, unlog, clear, camera)


class LLMTalker:
    """Paid: one OpenRouter call per turn (a fraction of a cent)."""

    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        key = settings.llm_api_key.get_secret_value() if settings.llm_api_key else ""
        self.model = settings.llm_model
        self.http = httpx.AsyncClient(
            base_url=settings.llm_base_url,
            timeout=settings.llm_timeout_s,
            transport=transport,
            headers={"Authorization": f"Bearer {key}", "X-Title": "Plate"},
        )

    async def reply(self, history: list[dict[str, str]], heard: str | None, ctx: dict[str, Any]) -> Decision:
        past = [  # past replies as JSON: a model shown plain-text replies starts replying in plain text (Haiku did)
            {"role": "assistant", "content": json.dumps({"say": m["content"]}, ensure_ascii=False)}
            if m["role"] == "assistant" else m
            for m in history[-16:]
        ]  # fmt: skip
        messages = [{"role": "system", "content": system_prompt(ctx)}, *past]
        if heard is not None:
            messages.append({"role": "user", "content": heard.strip() or "(silence)"})
        else:
            messages.append({"role": "user", "content": "(the talk starts: say your first line)"})
        body = {
            "model": self.model,
            "messages": messages,
            "response_format": {"type": "json_object"},
            "max_tokens": 400,
            "reasoning": {"enabled": False},  # thinking would add seconds to every spoken turn
        }
        r = await self.http.post("/chat/completions", json=body)
        if r.status_code == 400:  # some models refuse the "no thinking" switch
            body.pop("reasoning")
            r = await self.http.post("/chat/completions", json=body)
        r.raise_for_status()
        raw = r.json()["choices"][0]["message"]["content"] or ""
        try:
            return read_decision(json.loads(raw[raw.find("{") : raw.rfind("}") + 1]))
        except json.JSONDecodeError:  # Haiku sometimes answers in plain text (seen live): ask once more for JSON
            body["messages"] = [*messages, {"role": "assistant", "content": raw},
                                {"role": "user", "content": "Reply again as the JSON object only."}]  # fmt: skip
            r = await self.http.post("/chat/completions", json=body)
            r.raise_for_status()
            raw = r.json()["choices"][0]["message"]["content"] or ""
            return read_decision(json.loads(raw[raw.find("{") : raw.rfind("}") + 1]))


def make_talker(settings: Settings) -> Talker | None:
    return LLMTalker(settings) if settings.use_llm else None


def camera_say(say: str, fallback: str) -> str:
    """While aiming nothing is logged, so drop any sentence with a number placeholder ("{ADDED} calories")."""
    kept = re.sub(r"[^.?!]*\{[A-Z]+\}[^.?!]*[.?!]?\s*", "", say).strip()
    return kept or fallback
