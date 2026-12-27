"""A short spoken conversation that logs a meal, in the person's language (app/languages.py).

    app:  "Namaste! Lunch mein kya khaya?"
    you:  "2 roti aur dal"               → logs it
    app:  "Theek hai: 2 roti, dal. 420 calories. Aur kuch?"
    you:  "haan, ek chai"                → logs it
    app:  "Theek hai: chai. 80 calories. Aur kuch?"
    you:  "bas"                          → ends
    app:  "Done! Lunch mein 500 calories. Aaj 1,300 calories baaki hain. Bye!"

The rules, in order, for each thing you say:
    1. nothing heard              → ask again (twice at most, then end politely)
    2. food found                 → log it; if you also said "bas" → end, else "Aur kuch?"
    3. no food, but "bas/nahi"    → end with a summary
    4. no food, no "bas"          → "samajh nahi aaya", give an example (twice at most)
    5. more than MAX_TURNS        → end (a safety stop, so a talk can never run forever)

TalkSession is plain data and `reply_to` is a plain function of it: easy to test without a server.
"""

from __future__ import annotations

import secrets
import time
from dataclasses import dataclass, field
from typing import Any

from app import languages, photo
from app.parser import WORD, total

MAX_TURNS = 8
MAX_MISSES = 2
SESSION_TTL_S = 30 * 60

# Words that mean "that's all" (English, Hinglish, Hindi script). "bus": Earshot hears "bas" that way (2026-12-27).
DONE_WORDS = {
    "no", "nope", "nothing", "done", "bye", "bas", "bus", "nahi", "nahin", "nai", "khatam", "itna", "enough",
    "बस", "नहीं", "नही", "खत्म", "इतना",
    "అంతే", "చాలు", "లేదు", "ఏమీలేదు", "బై",
}  # fmt: skip
# "Photo" in the greeting talk: the person would rather show the plate than describe it.
PHOTO_WORDS = {"photo", "foto", "picture", "pic", "camera", "फोटो", "फ़ोटो", "कैमरा", "ఫోటో", "ఫొటో", "కెమెరా"}
DONE_PHRASES = ("that's it", "thats it", "that is it", "that's all", "thats all", "kuch nahi", "aur kuch nahi")


@dataclass
class TalkSession:
    id: str
    user_id: str
    meal: str
    lang: str = languages.DEFAULT
    turns: int = 0
    misses: int = 0
    logged_kcal: int = 0
    logged: list[dict[str, Any]] = field(default_factory=list)  # each turn's parsed result that was saved
    done: bool = False
    meal_sure: bool = True  # False: the clock's guess; the LLM asks which meal it was
    mode: str = "meal"  # meal | greet (app opens: talk, or say "photo") | camera (talking while aiming)
    action: str | None = None  # "photo": the app should open the camera now
    pending: list[dict[str, Any]] = field(default_factory=list)  # foods seen in a photo, not logged yet
    questions: list[dict[str, Any]] = field(default_factory=list)  # what to ask about them (app/photo.py)
    history: list[dict[str, str]] = field(default_factory=list)  # the talk so far, for the LLM brain
    photo_seen: str = ""  # what the photo showed, for the LLM brain (JSON)
    problem: str = ""  # why a photo couldn't be read
    said: str = ""  # what they said while aiming the camera, for the photo step
    created: float = field(default_factory=time.monotonic)


def says_done(text: str) -> bool:
    low = text.lower()
    return any(w in DONE_WORDS for w in WORD.findall(low)) or any(p in low for p in DONE_PHRASES)


def says_photo(text: str) -> bool:
    return any(w in PHOTO_WORDS for w in WORD.findall(text.lower()))


def L(s_or_lang: TalkSession | str) -> dict:
    """The lines for this talk's language."""
    code = s_or_lang.lang if isinstance(s_or_lang, TalkSession) else s_or_lang
    return languages.get(code).lines


def spoken_items(items: list[dict[str, Any]], lang: str = languages.DEFAULT) -> str:
    """[Roti ×2, Dal, Salad ×0.5] → "2 roti, dal, aadha salad" (how a person would say it)."""
    parts = []
    for i in items:
        name = i["name"].lower()
        q = i["qty"]
        unit = i.get("unit", "")
        if lang == "en" and q > 1 and unit in ("bowl", "plate", "glass", "cup"):
            name = f"{unit}s of {name}"  # "2 bowls of sambar", not "2 sambars"
        elif lang == "en" and q > 1 and not name.endswith("s"):
            name += "s"  # "2 eggs" in English; Hinglish says "2 roti"
        parts.append(name if q == 1 else L(lang)["half"].format(name=name) if q == 0.5 else f"{q:g} {name}")
    return ", ".join(parts)


def opening_line(meal: str, lang: str = languages.DEFAULT) -> str:
    lines = L(lang)
    return lines["open"].format(meal=lines["meal_names"].get(meal, meal))


def greeting_line(lang: str = languages.DEFAULT) -> str:
    return L(lang)["greet"]


def camera_line(lang: str = languages.DEFAULT, ok: bool = False) -> str:
    return L(lang)["camera_ok" if ok else "camera"]


def question_line(s: TalkSession) -> str:
    q = s.questions[0]
    item = s.pending[q["item"]]
    if q["kind"] == "which":
        a, b = (o.lower() for o in q["options"])
        return L(s)["ask_which"].format(a=a, b=b)
    line = L(s)["ask_amount"].format(name=item["name"].lower(), amount=photo.amount_phrase(item, L(s)["units"]))
    return line[0].upper() + line[1:]  # "Rice kitna tha?", a sentence starts with a capital


def photo_meal(s: TalkSession) -> dict[str, Any]:
    """The foods from the photo, as a parsed meal ready to save."""
    return {"meal": s.meal, "items": s.pending, **total(s.pending), "brain": "photo"}


def photo_opening(s: TalkSession, look: photo.Look) -> str:
    """The first line after a photo. Sets s.pending / s.questions; the caller logs s.pending if no questions."""
    if not look.ok:
        s.done = True
        s.action = "photo"  # offer the camera again
        return L(s)["photo_bad"]
    if not look.items:
        return L(s)["ask_what"]  # no vision brain (or it saw nothing): the person says what it is
    s.pending = [x.item for x in look.items]
    s.questions = photo.plan_questions(look)
    seen = L(s)["photo_seen"].format(items=spoken_items(s.pending, s.lang))
    return seen + (question_line(s) if s.questions else "")


def answer_photo_question(s: TalkSession, heard: str) -> str | None:
    """One answer to a photo question. Returns the next question, or None when it's time to log s.pending.
    Silence gets one re-ask; after that, and for an answer we can't use, the first guess stands."""
    s.turns += 1
    if not heard.strip() and s.misses < 1:
        s.misses += 1
        return L(s)["silence"] + " " + question_line(s)
    s.misses = 0
    photo.answer(s.questions.pop(0), s.pending, heard)
    return question_line(s) if s.questions else None


def logged_photo_line(s: TalkSession, kcal_left_after: int) -> str:
    """After the photo's foods are saved: "Got it: rice, sambar. 330 calories. Anything else?" """
    parsed = photo_meal(s)
    s.logged.append(parsed)
    s.logged_kcal += parsed["kcal"]
    s.pending = []
    return L(s)["added"].format(items=spoken_items(parsed["items"], s.lang), kcal=f"{parsed['kcal']:,}")


def closing_line(s: TalkSession, kcal_left: int) -> str:
    lines = L(s)
    if not s.logged:
        return lines["closing_empty"]
    left = lines["left"].format(n=f"{kcal_left:,}") if kcal_left >= 0 else lines["over"].format(n=f"{-kcal_left:,}")
    meal = lines["meal_titles"].get(s.meal, s.meal)
    return lines["closing"].format(meal=meal, kcal=f"{s.logged_kcal:,}", left=left)


def reply_to(s: TalkSession, heard: str, parsed: dict[str, Any] | None, kcal_left_after: int) -> str:
    """What to say next. `parsed` is the parser's result (None if nothing was heard).
    The caller has already saved parsed (if it had items) and computed kcal_left_after."""
    s.turns += 1
    heard = heard.strip()

    if not heard:  # rule 1
        s.misses += 1
        if s.misses > MAX_MISSES or s.turns >= MAX_TURNS:
            s.done = True
            return closing_line(s, kcal_left_after)
        return L(s)["silence"]

    done = says_done(heard)
    if parsed and parsed["items"]:  # rule 2
        s.logged.append(parsed)
        s.logged_kcal += parsed["kcal"]
        s.misses = 0
        if done or s.turns >= MAX_TURNS:
            s.done = True
            items = spoken_items(parsed["items"], s.lang)
            return L(s)["added_done"].format(items=items) + closing_line(s, kcal_left_after)
        items = spoken_items(parsed["items"], s.lang)
        return L(s)["added"].format(items=items, kcal=f"{parsed['kcal']:,}")

    if s.mode == "greet" and says_photo(heard) and not s.logged:  # "photo" → the app opens the camera
        s.done = True
        s.action = "photo"
        return L(s)["go_photo"]

    if done:  # rule 3
        s.done = True
        return closing_line(s, kcal_left_after)

    s.misses += 1  # rule 4
    if s.misses > MAX_MISSES or s.turns >= MAX_TURNS:
        s.done = True
        return L(s)["give_up"] + closing_line(s, kcal_left_after)
    return L(s)["no_food"]


class Sessions:
    """Talks in progress, kept in memory. Fine for one server; a restart forgets talks (not meals)."""

    def __init__(self) -> None:
        self._by_id: dict[str, TalkSession] = {}

    def new(self, user_id: str, meal: str, lang: str = languages.DEFAULT, mode: str = "meal") -> TalkSession:
        self._sweep()
        s = TalkSession(id=secrets.token_urlsafe(12), user_id=user_id, meal=meal, lang=lang, mode=mode)
        self._by_id[s.id] = s
        return s

    def get(self, sid: str, user_id: str) -> TalkSession | None:
        s = self._by_id.get(sid)
        return s if s and s.user_id == user_id and not s.done else None

    def _sweep(self) -> None:
        now = time.monotonic()
        for sid in [k for k, v in self._by_id.items() if now - v.created > SESSION_TTL_S or v.done]:
            del self._by_id[sid]
