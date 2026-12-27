"""Plate's API. Run: uv run uvicorn app.main:app --port 8000, then open http://localhost:8000/docs

Who is calling? For now each phone makes up a random id and sends it as the X-User-Id header.
(Google login through Supabase replaces this on Day 3.)

    POST /api/profile      goal + weight → daily targets
    GET  /api/today        targets, today's meals, what is left
    POST /api/meal/text    "2 roti and dal" → logged meal + the line to say back
    POST /api/meal/voice   audio → Earshot hears it → same as text
    POST /api/speak        text → Earshot's voice (WAV)
    PUT  /api/reminders    breakfast/lunch/dinner times, each on or off
    POST /api/push         save this phone's push subscription (after "Allow reminders")
"""

from __future__ import annotations

import base64
import json
import logging
import mimetypes
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
from fastapi import Body, Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field

from app import brain, languages, photo
from app.config import Settings, get_settings
from app.jobs import run_reminders
from app.parser import Parser, expected_meal, make_parser, named_meal, total
from app.push import PushOff, make_sender
from app.reminders import TITLES, Reminder, parse_hhmm
from app.reply import reply_line
from app.speech import Speech, SpeechUnavailable
from app.store import Store
from app.talk import (
    Sessions,
    TalkSession,
    answer_photo_question,
    camera_line,
    greeting_line,
    logged_photo_line,
    opening_line,
    photo_meal,
    photo_opening,
    reply_to,
)
from app.targets import daily_targets

log = logging.getLogger("plate")


@asynccontextmanager
async def timed(request: Request, step: str):
    """Adds this step's seconds to the request's timing line (stt / llm / tts / vision): see the middleware."""
    t0 = time.perf_counter()
    try:
        yield
    finally:
        timing = getattr(request.state, "timing", None)
        if timing is not None:
            timing[step] = timing.get(step, 0.0) + time.perf_counter() - t0


MAX_AUDIO = 2_000_000  # ~1 minute of compressed speech; more is not a meal description


def create_app(
    settings: Settings | None = None,
    parser: Parser | None = None,
    speech: Speech | None = None,
    vision: photo.Vision | None = None,
    talker: brain.Talker | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="Plate", version="0.1.0")
    app.state.store = Store(settings.plate_db)
    app.state.parser = parser or make_parser(settings)
    app.state.speech = speech or Speech(settings)
    app.state.vision = vision or photo.make_vision(settings)
    app.state.talker = talker or brain.make_talker(settings)  # None: the fixed rules in talk.py
    app.state.settings = settings
    app.state.talks = Sessions()

    @app.middleware("http")
    async def timing_line(request: Request, call_next):
        """One log line per talk/photo request: where the seconds went. Read with `modal app logs plate`."""
        if not request.url.path.startswith("/api/talk"):
            return await call_next(request)
        request.state.timing = {}
        t0 = time.perf_counter()
        response = await call_next(request)
        steps = " ".join(f"{k}={v:.2f}s" for k, v in request.state.timing.items())
        kind = request.url.path.rsplit("/", 1)[-1] if request.url.path.count("/") > 3 else request.url.path[10:]
        print(f"timing {kind}: total={time.perf_counter() - t0:.2f}s {steps}", flush=True)
        return response

    _routes(app)
    _frontend(app, Path(settings.static_dir))
    return app


def _voice_info(code: str | None) -> dict:
    """Tells the app who hears and speaks this language: Earshot, or the phone itself (and in which locale)."""
    lg = languages.get(code)
    return {"engine": lg.engine, "phone_lang": lg.phone_lang}


def user_id(x_user_id: Annotated[str, Header(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]) -> str:
    return x_user_id


class ProfileIn(BaseModel):
    goal: Literal["lose", "gain", "keep"]
    weight_kg: float = Field(ge=30, le=250)
    target_kg: float | None = Field(default=None, ge=30, le=250)
    tz: str = "Asia/Kolkata"
    lang: str = languages.DEFAULT


class LangIn(BaseModel):
    lang: str


class MealIn(BaseModel):
    text: str = Field(min_length=1, max_length=500)


class EditItem(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    qty: float = Field(gt=0, le=20)


class EditIn(BaseModel):
    items: list[EditItem] = Field(max_length=20)  # the foods to keep, with their new amounts


class SpeakIn(BaseModel):
    text: str = Field(min_length=1, max_length=300)


class TalkStartIn(BaseModel):
    meal: Literal["breakfast", "brunch", "lunch", "dinner", "snack"] | None = (
        None  # from a reminder; else the clock decides
    )
    mode: Literal["meal", "greet", "camera"] = "meal"  # greet: "talk, or say photo"; camera: talk while aiming


class TimeIn(BaseModel):
    time: str
    on: bool


class TimesIn(BaseModel):
    breakfast: TimeIn
    lunch: TimeIn
    dinner: TimeIn


def _routes(app: FastAPI) -> None:
    def store(request: Request) -> Store:
        return request.app.state.store

    def profile_or_404(s: Store, uid: str) -> dict:
        p = s.get_profile(uid)
        if p is None:
            raise HTTPException(404, "set your goal first (POST /api/profile)")
        return p

    def local_now(profile: dict) -> datetime:
        return datetime.now(UTC).astimezone(ZoneInfo(profile["tz"]))

    def today(s: Store, uid: str, profile: dict) -> dict:
        day = local_now(profile).date().isoformat()
        meals = s.day_meals(uid, day)
        eaten = sum(m["kcal"] for m in meals)
        protein = round(sum(m["protein_g"] for m in meals), 1)
        return {
            "day": day,
            "target": {"kcal": profile["kcal"], "protein_g": profile["protein_g"]},
            "eaten": {"kcal": eaten, "protein_g": protein},
            "left_kcal": profile["kcal"] - eaten,
            "meals": meals,
            "times": profile["times"],
            "lang": profile.get("lang") or languages.DEFAULT,
            "voice": _voice_info(profile.get("lang")),
        }

    async def log_text(request: Request, uid: str, text: str) -> dict:
        s = store(request)
        profile = profile_or_404(s, uid)
        try:
            parsed = await request.app.state.parser.parse(text, local_now(profile))
        except (httpx.HTTPError, ValueError, KeyError) as e:
            raise HTTPException(502, f"the AI brain failed: {type(e).__name__}") from e
        meal_id = s.add_meal(uid, local_now(profile).date().isoformat(), parsed, text) if parsed["items"] else None
        t = today(s, uid, profile)
        say = reply_line(parsed, t["left_kcal"])
        return {"heard": text, "meal_id": meal_id, "parsed": parsed, "say": say, "today": t}

    # ---- Conversation mode (app/talk.py): speak → listen → log → "aur kuch?" → … → bye ----

    async def voice_b64(request: Request, text: str, lang: str) -> str | None:
        """Earshot's Hindi voice for this line, as base64 WAV. None if voice is off (the app reads it)."""
        try:
            lg = languages.get(lang)
            if lg.engine != "earshot":
                return None  # this language is spoken by the phone's own voice
            async with timed(request, "tts"):
                wav = await request.app.state.speech.speak(text, language=lg.tts_language, voice=lg.voice)
            return base64.b64encode(wav).decode()
        except (SpeechUnavailable, httpx.HTTPError):
            return None

    def talk_reply(s: TalkSession, say: str, audio: str | None, **extra) -> dict:
        return {"say": say, "audio": audio, "done": s.done, "action": s.action} | extra

    def guess_meal(st: Store, uid: str, profile: dict, given: str | None) -> tuple[str, bool]:
        """A meal from a reminder is sure; otherwise the clock + today's log guess, maybe unsure (parser.py)."""
        if given:
            return given, True
        day = local_now(profile).date().isoformat()
        return expected_meal(local_now(profile), {m["meal"] for m in st.day_meals(uid, day)})

    async def brain_step(request: Request, uid: str, s: TalkSession, heard: str | None) -> str:
        """One LLM turn (app/brain.py): it decides what to say and what to log; we check and save."""
        st = store(request)
        profile = profile_or_404(st, uid)
        logged = ", ".join(f"{i['qty']:g} {i['name']}" for m in s.logged for i in m["items"])
        ctx = {
            "mode": s.mode,
            "meal": s.meal,
            "lang": s.lang,
            "left": today(st, uid, profile)["left_kcal"],
            "turn": s.turns + 1,
            "logged": logged,
            "time": local_now(profile).strftime("%H:%M"),
            "meal_sure": s.meal_sure,
            "logged_today": sorted({m["meal"] for m in st.day_meals(uid, local_now(profile).date().isoformat())}),
            "today_log": "; ".join(
                f"{m['meal']}: " + ", ".join(f"{i['qty']:g} {i['name']}" for i in m["items"])
                for m in st.day_meals(uid, local_now(profile).date().isoformat())
            ),
            "seen": s.photo_seen,
            "problem": s.problem,
            "said": s.said,
        }
        async with timed(request, "llm"):
            d = await request.app.state.talker.reply(s.history, heard, ctx)
        if heard is not None:
            s.history.append({"role": "user", "content": heard.strip() or "(silence)"})
        s.history.append({"role": "assistant", "content": d.say})
        s.turns += 1
        if s.mode == "camera":  # talking while aiming: no logging here, the photo step uses what they said
            s.action = d.camera
            s.done = bool(d.camera) or s.turns >= brain.MAX_TURNS
            return brain.camera_say(d.say, camera_line(s.lang, ok=True))
        day = local_now(profile).date().isoformat()
        if d.meal and d.meal != s.meal:  # "this was my brunch": move what this talk already logged
            for entry in s.logged:
                st.set_meal_name(uid, entry["id"], d.meal)
                entry["meal"] = d.meal
            s.meal = d.meal
        if d.meal:
            s.meal_sure = True
        had = {(i["name"].lower(), m["meal"]): i["qty"] for m in s.logged for i in m["items"]}
        for i in d.log:  # the same food again with a new amount ("it was two bowls") = a correction
            key = (i["name"].lower(), i.get("meal") or s.meal)
            if key in had and had[key] != i["qty"] and key not in d.unlog:
                d.unlog.append(key)
        if d.unlog or d.clear_meals:  # a correction or "reset my breakfast": edit today's log
            talk_ids = {e["id"] for e in s.logged}
            for row in st.day_meals(uid, day):
                if row["meal"] in d.clear_meals:
                    st.delete_meal(uid, row["id"])
                    continue
                keep = [
                    i for i in row["items"]
                    if not any(i["name"].lower() == n and w in (None, row["meal"]) for n, w in d.unlog)
                ]  # fmt: skip
                if len(keep) != len(row["items"]):
                    st.set_items(uid, row["id"], keep)
            rows = {r["id"]: r for r in st.day_meals(uid, day)}
            s.logged = [
                {"id": i, "meal": r["meal"], "items": r["items"], **total(r["items"]), "brain": "llm"}
                for i, r in rows.items() if i in talk_ids
            ]  # fmt: skip
            s.logged_kcal = sum(e["kcal"] for e in s.logged)
        already = {(i["name"].lower(), m["meal"]) for m in s.logged for i in m["items"]}
        fresh = [i for i in d.log if (i["name"].lower(), i.get("meal") or s.meal) not in already]  # no repeats
        for meal in dict.fromkeys(i.get("meal") or s.meal for i in fresh):  # usually one meal; a fix may add another
            items = [{k: v for k, v in i.items() if k != "meal"} for i in fresh if (i.get("meal") or s.meal) == meal]
            parsed = {"meal": meal, "items": items, **total(items), "brain": "llm"}
            parsed["id"] = st.add_meal(uid, day, parsed, heard or "photo")
            s.logged.append(parsed)
            s.logged_kcal += parsed["kcal"]
        s.action = "photo" if d.open_camera else None
        said = [m["content"] for m in s.history if m["role"] == "user"]
        silent = len(said) >= 3 and all(x == "(silence)" for x in said[-3:])  # 3 silences in a row: stop
        s.done = d.done or bool(s.action) or s.turns >= brain.MAX_TURNS or silent
        added = sum(i["kcal"] for i in fresh)
        return brain.fill_numbers(d.say, added, s.logged_kcal, today(st, uid, profile)["left_kcal"])

    async def talk_turn(request: Request, uid: str, s: TalkSession, heard: str) -> dict:
        """One turn, plus a transcript line in the logs: what was heard and what Plate answered.
        Read them with: modal app logs plate | grep transcript"""
        out = await _talk_turn(request, uid, s, heard)
        source = "earshot" if request.url.path.endswith("/voice") else "phone/typed"
        line = {"talk": s.id[:6], "lang": s.lang, "mode": s.mode, "via": source, "heard": heard, "say": out["say"]}
        print("transcript " + json.dumps(line, ensure_ascii=False), flush=True)
        return out

    async def _talk_turn(request: Request, uid: str, s: TalkSession, heard: str) -> dict:
        st = store(request)
        profile = profile_or_404(st, uid)
        if s.mode == "camera":
            if not heard.strip():  # quiet while aiming is normal: listen again without a word or an LLM call
                s.turns += 1
                s.done = s.turns >= brain.MAX_TURNS * 3
                return talk_reply(s, "", None, heard="")
            s.said = f"{s.said} {heard.strip()}".strip()[-500:]
            say = camera_line(s.lang, ok=True)
            if request.app.state.talker:
                try:
                    say = await brain_step(request, uid, s, heard)
                except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
                    log.warning("LLM brain failed, rules answer: %r", e)
            return talk_reply(s, say, await voice_b64(request, say, s.lang), heard=heard)
        if request.app.state.talker and not s.questions:
            try:
                say = await brain_step(request, uid, s, heard)
                t = today(st, uid, profile)
                return talk_reply(s, say, await voice_b64(request, say, s.lang), heard=heard, today=t)
            except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
                log.warning("LLM brain failed, rules answer: %r", e)
                pass  # the LLM failed: the fixed rules below answer this turn
        if s.questions:  # answering "is this sambar or dal?" about a photo
            say = answer_photo_question(s, heard)
            if say is None:  # no questions left: log what the photo showed
                st.add_meal(uid, local_now(profile).date().isoformat(), photo_meal(s), "photo")
                say = logged_photo_line(s, today(st, uid, profile)["left_kcal"])
            t = today(st, uid, profile)
            return talk_reply(s, say, await voice_b64(request, say, s.lang), heard=heard, today=t)
        parsed = None
        if heard.strip():
            try:
                parsed = await request.app.state.parser.parse(heard, local_now(profile))
            except (httpx.HTTPError, ValueError, KeyError) as e:
                raise HTTPException(502, f"the AI brain failed: {type(e).__name__}") from e
            s.meal = named_meal(heard) or s.meal  # "dinner mein…" switches the meal for this talk
            parsed["meal"] = s.meal
            if parsed["items"]:
                st.add_meal(uid, local_now(profile).date().isoformat(), parsed, heard)
        t = today(st, uid, profile)
        say = reply_to(s, heard, parsed, t["left_kcal"])
        s.history += [{"role": "user", "content": heard.strip() or "(silence)"}, {"role": "assistant", "content": say}]
        return talk_reply(s, say, await voice_b64(request, say, s.lang), heard=heard, today=t)

    def talk_or_404(request: Request, sid: str, uid: str) -> TalkSession:
        s = request.app.state.talks.get(sid, uid)
        if s is None:
            raise HTTPException(404, "this talk has ended: start a new one")
        return s

    @app.post("/api/talk/start")
    async def talk_start(body: TalkStartIn, request: Request, uid: str = Depends(user_id)) -> dict:
        profile = profile_or_404(store(request), uid)
        lang = profile.get("lang") or languages.DEFAULT
        meal, sure = guess_meal(store(request), uid, profile, body.meal)
        s = request.app.state.talks.new(uid, meal, lang, body.mode)
        s.meal_sure = sure
        if body.mode == "camera":
            say = camera_line(lang)
            return talk_reply(s, say, await voice_b64(request, say, lang), session_id=s.id)
        say = greeting_line(lang) if body.mode == "greet" else opening_line(s.meal, lang)
        if request.app.state.talker:
            try:
                say = await brain_step(request, uid, s, None)
            except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
                log.warning("LLM brain failed, rules answer: %r", e)
                pass  # keep the fixed opening line
        return talk_reply(s, say, await voice_b64(request, say, lang), session_id=s.id)

    @app.post("/api/talk/photo")
    async def talk_photo(
        request: Request, meal: str | None = None, said: str = "", uid: str = Depends(user_id)
    ) -> dict:
        """A photo of the plate starts a talk: the voice says what it sees and asks only what it can't tell.
        The photo is looked at once and never stored."""
        st = store(request)
        profile = profile_or_404(st, uid)
        image = await request.body()
        mime = request.headers.get("content-type", "")
        if mime not in ("image/jpeg", "image/png", "image/webp"):
            raise HTTPException(415, "send a JPEG, PNG or WebP photo")
        if not image or len(image) > photo.MAX_IMAGE:
            raise HTTPException(413, "photo too big: at most 5 MB")
        if meal not in (None, "breakfast", "brunch", "lunch", "dinner", "snack"):
            raise HTTPException(422, "unknown meal")
        lang = profile.get("lang") or languages.DEFAULT
        guessed, sure = guess_meal(st, uid, profile, meal)
        s = request.app.state.talks.new(uid, guessed, lang)
        s.meal_sure = sure
        s.said = said.strip()[:500]  # "it's pongal, 2 bowls", said while aiming the camera
        try:
            async with timed(request, "vision"):
                look = await request.app.state.vision.look(image, mime)
        except (httpx.HTTPError, ValueError, KeyError):
            look = photo.Look(brain="failed")  # the brain failed: fall back to asking, never to an error screen
        seen = [{"name": x.item["name"], "qty": x.item["qty"], "unit": x.item["unit"]} for x in look.items]
        if request.app.state.talker and look.brain != "none":
            s.mode = "photo" if look.ok else "photo_bad"
            s.problem = look.problem or ""
            s.photo_seen = json.dumps(
                [
                    {"name": x.item["name"], "qty": x.item["qty"], "unit": x.item["unit"], "sure": x.sure,
                     "maybe": x.maybe, "amount_sure": x.amount_sure}
                    for x in look.items
                ]
            )  # fmt: skip
            try:
                say = await brain_step(request, uid, s, None)
                t = today(st, uid, profile) if s.logged else None
                return talk_reply(
                    s, say, await voice_b64(request, say, lang), session_id=s.id, seen=seen, brain=look.brain, today=t
                )
            except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
                log.warning("LLM brain failed, rules answer: %r", e)
                s.mode, s.history, s.turns = "meal", [], 0  # fall back to the fixed photo questions below
        say = photo_opening(s, look)
        t = None
        if s.pending and not s.questions:  # sure of everything: log it now ("Got it: rice, dal. 380 calories…")
            st.add_meal(uid, local_now(profile).date().isoformat(), photo_meal(s), "photo")
            t = today(st, uid, profile)
            say = logged_photo_line(s, t["left_kcal"])
        return talk_reply(
            s, say, await voice_b64(request, say, lang), session_id=s.id, seen=seen, brain=look.brain, today=t
        )

    @app.post("/api/talk/{sid}/voice")
    async def talk_voice(sid: str, request: Request, uid: str = Depends(user_id)) -> dict:
        s = talk_or_404(request, sid, uid)
        audio = await request.body()
        if len(audio) > MAX_AUDIO:
            raise HTTPException(413, "recording too long")
        heard = ""
        if audio:  # an empty body means "the person said nothing" (the app heard only silence)
            try:
                lg = languages.get(s.lang)
                async with timed(request, "stt"):
                    result = await request.app.state.speech.hear(audio, lg.stt_language)
                heard = (result.get("text") or "").strip()[:500]
            except SpeechUnavailable as e:
                raise HTTPException(503, "voice service is off") from e
            except httpx.HTTPError as e:
                raise HTTPException(502, "voice service did not answer") from e
        return await talk_turn(request, uid, s, heard)

    @app.post("/api/talk/{sid}/text")
    async def talk_text(sid: str, body: MealIn, request: Request, uid: str = Depends(user_id)) -> dict:
        return await talk_turn(request, uid, talk_or_404(request, sid, uid), body.text)

    @app.get("/api/health")
    def health(request: Request) -> dict:
        st = request.app.state
        return {
            "ok": True,
            "brain": "llm" if st.settings.use_llm else "simulated",
            "vision": st.settings.use_vision,
            "speech": st.speech.configured,
            "vapid_public_key": st.settings.vapid_public_key,  # public by design: the browser needs it to subscribe
        }

    @app.post("/api/profile")
    def set_profile(body: ProfileIn, request: Request, uid: str = Depends(user_id)) -> dict:
        try:
            ZoneInfo(body.tz)
        except (ZoneInfoNotFoundError, ValueError) as e:
            raise HTTPException(422, "unknown time zone") from e
        if body.lang not in languages.LANGUAGES:
            raise HTTPException(422, f"language must be one of {sorted(languages.LANGUAGES)}")
        t = daily_targets(body.goal, body.weight_kg)
        store(request).save_profile(
            uid, body.goal, body.weight_kg, body.target_kg, t["kcal"], t["protein_g"], body.tz, body.lang
        )
        return {"target": t}

    @app.put("/api/language")
    def set_language(body: LangIn, request: Request, uid: str = Depends(user_id)) -> dict:
        if body.lang not in languages.LANGUAGES:
            raise HTTPException(422, f"language must be one of {sorted(languages.LANGUAGES)}")
        s = store(request)
        profile_or_404(s, uid)
        s.set_lang(uid, body.lang)
        return {"lang": body.lang}

    @app.get("/api/languages")
    def list_languages() -> list[dict]:
        return [{"code": lg.code, "label": lg.label, **_voice_info(lg.code)} for lg in languages.LANGUAGES.values()]

    @app.get("/api/today")
    def get_today(request: Request, uid: str = Depends(user_id)) -> dict:
        s = store(request)
        return today(s, uid, profile_or_404(s, uid))

    @app.post("/api/meal/text")
    async def meal_text(body: MealIn, request: Request, uid: str = Depends(user_id)) -> dict:
        return await log_text(request, uid, body.text)

    @app.post("/api/meal/voice")
    async def meal_voice(request: Request, uid: str = Depends(user_id)) -> dict:
        audio = await request.body()
        if not audio or len(audio) > MAX_AUDIO:
            raise HTTPException(413 if audio else 400, "send one short recording as the request body")
        profile_or_404(store(request), uid)
        try:
            heard = await request.app.state.speech.hear(audio)
        except SpeechUnavailable as e:
            raise HTTPException(503, "voice service is off: use the phone's speech recognition or type") from e
        except httpx.HTTPError as e:
            raise HTTPException(502, "voice service did not answer") from e
        text = (heard.get("text") or "").strip()
        if not text:
            raise HTTPException(422, "I heard nothing: try again a bit closer to the mic")
        return await log_text(request, uid, text[:500])

    @app.post("/api/speak")
    async def speak(body: SpeakIn, request: Request, uid: str = Depends(user_id)) -> Response:
        try:
            wav = await request.app.state.speech.speak(body.text)
        except SpeechUnavailable as e:
            raise HTTPException(503, "voice service is off: the phone's own voice will read it") from e
        except httpx.HTTPError as e:
            raise HTTPException(502, "voice service did not answer") from e
        return Response(wav, media_type="audio/wav")

    @app.put("/api/reminders")
    def set_reminders(body: TimesIn, request: Request, uid: str = Depends(user_id)) -> dict:
        s = store(request)
        profile_or_404(s, uid)
        times = body.model_dump()
        for meal, cfg in times.items():
            try:
                parse_hhmm(cfg["time"])
            except ValueError as e:
                raise HTTPException(422, f"{meal}: {e}") from e
        s.set_times(uid, times)
        return {"times": times}

    @app.post("/api/push")
    def save_push(request: Request, subscription: Annotated[dict, Body()], uid: str = Depends(user_id)) -> dict:
        s = store(request)
        profile_or_404(s, uid)
        if not str(subscription.get("endpoint", "")).startswith("https://"):
            raise HTTPException(422, "not a push subscription")
        s.set_push(uid, subscription)
        return {"ok": True}

    @app.put("/api/meal/{meal_id}")
    def edit_meal(meal_id: int, body: EditIn, request: Request, uid: str = Depends(user_id)) -> dict:
        """The edit screen: new amounts (or foods removed). Known foods are re-priced from our table; others scale."""
        s = store(request)
        profile = profile_or_404(s, uid)
        row = next((m for m in s.day_meals(uid, local_now(profile).date().isoformat()) if m["id"] == meal_id), None)
        if row is None:
            raise HTTPException(404, "no such meal today")
        old = {i["name"].lower(): i for i in row["items"]}
        items = []
        for e in body.items:
            was = old.get(e.name.lower())
            if was is None:
                raise HTTPException(422, f"{e.name} is not in this meal")
            per = was["qty"] or 1
            items.append(photo.priced(was["name"], e.qty, was["kcal"] * e.qty / per, was["protein_g"] * e.qty / per))
        s.set_items(uid, meal_id, items)
        return today(s, uid, profile)

    @app.delete("/api/meals/{meal}")
    def clear_meal(meal: str, request: Request, uid: str = Depends(user_id)) -> dict:
        """'Reset breakfast': removes everything logged for that meal today."""
        s = store(request)
        profile = profile_or_404(s, uid)
        for m in s.day_meals(uid, local_now(profile).date().isoformat()):
            if m["meal"] == meal:
                s.delete_meal(uid, m["id"])
        return today(s, uid, profile)

    @app.delete("/api/meal/{meal_id}")
    def delete_meal(meal_id: int, request: Request, uid: str = Depends(user_id)) -> dict:
        s = store(request)
        if not s.delete_meal(uid, meal_id):
            raise HTTPException(404, "no such meal")
        return today(s, uid, profile_or_404(s, uid))

    def sender(request: Request):
        try:
            return make_sender(request.app.state.settings)
        except PushOff as e:
            raise HTTPException(503, str(e)) from e

    @app.post("/api/push/test")
    def push_test(request: Request, uid: str = Depends(user_id)) -> dict:
        """Send yourself a reminder now, to check notifications work on this phone."""
        profile = profile_or_404(store(request), uid)
        if not profile["push"]:
            raise HTTPException(409, "tap Allow reminders first")
        ok = sender(request)(profile["push"], Reminder(uid, "lunch", TITLES["lunch"]))
        return {"sent": ok}

    @app.post("/api/jobs/reminders")
    def reminders_job(request: Request, x_cron_secret: Annotated[str, Header()] = "") -> dict:
        """The scheduler calls this every 5 minutes. Locked with CRON_SECRET so strangers can't trigger pushes."""
        secret = request.app.state.settings.cron_secret
        if secret is None or x_cron_secret != secret.get_secret_value():
            raise HTTPException(403, "wrong or missing X-Cron-Secret")
        sent = run_reminders(store(request), datetime.now(UTC), sender(request))
        return {"sent": [{"user": r.user_id, "meal": r.meal} for r in sent]}


def _frontend(app: FastAPI, static_dir: Path) -> None:
    """Serve the built React app. Unknown paths get index.html; unknown /api paths stay 404."""
    mimetypes.add_type("application/manifest+json", ".webmanifest")
    root = static_dir.resolve()

    @app.get("/{path:path}", include_in_schema=False, response_model=None)
    def frontend(path: str) -> FileResponse | JSONResponse:
        index = root / "index.html"
        if path.startswith("api/") or not index.exists():
            msg = "not found" if path.startswith("api/") else "frontend not built: run npm run build in frontend/"
            return JSONResponse({"detail": msg}, status_code=404)
        candidate = (root / path).resolve()
        if path and candidate.is_file() and candidate.is_relative_to(root):
            # the service worker must never be cached by the browser, or app updates get stuck
            headers = {"Cache-Control": "no-cache"} if path == "sw.js" else None
            return FileResponse(candidate, headers=headers)
        return FileResponse(index)


app = create_app()
