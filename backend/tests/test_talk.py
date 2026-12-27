"""Conversation mode: the rules (pure) and a full talk through the API with a fake Earshot."""

import base64

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.speech import Speech
from app.talk import TalkSession, opening_line, reply_to, says_done, spoken_items

ROTI_DAL = {"items": [{"name": "Roti", "qty": 2.0}, {"name": "Dal", "qty": 1.0}], "kcal": 420}
CHAI = {"items": [{"name": "Chai", "qty": 1.0}], "kcal": 80}
NONE = {"items": [], "kcal": 0}


def session() -> TalkSession:
    return TalkSession(id="t", user_id="u", meal="lunch")


def test_opening_and_spoken_items():
    assert opening_line("lunch") == "Namaste! Lunch mein kya khaya?"
    assert opening_line("breakfast") == "Namaste! Nashte mein kya khaya?"
    assert spoken_items([{"name": "Roti", "qty": 2.0}, {"name": "Salad", "qty": 0.5}]) == "2 roti, aadha salad"


@pytest.mark.parametrize("text", ["bas", "nahi", "no thanks", "that's it", "aur kuch nahi", "बस", "नहीं", "bus इतना ही"])
def test_done_words(text):
    assert says_done(text)


def test_not_done_words():
    assert not says_done("2 roti aur dal")


def test_a_whole_talk():
    s = session()
    assert reply_to(s, "2 roti aur dal", ROTI_DAL, 1380) == "Theek hai: 2 roti, dal. 420 calories. Aur kuch?"
    assert reply_to(s, "ek chai", CHAI, 1300) == "Theek hai: chai. 80 calories. Aur kuch?"
    assert reply_to(s, "bas", NONE, 1300) == "Done! Lunch mein 500 calories. Aaj 1,300 calories baaki hain. Bye!"
    assert s.done and s.logged_kcal == 500


def test_food_and_done_in_one_sentence_ends_the_talk():
    s = session()
    say = reply_to(s, "bas 2 roti aur dal", ROTI_DAL, 1380)
    assert s.done and say.startswith("Theek hai, 2 roti, dal add kar diya. Done!")


def test_silence_asks_again_then_gives_up():
    s = session()
    assert reply_to(s, "", None, 1800) == "Maaf kijiye, sunai nahi diya. Phir se boliye?"
    reply_to(s, "", None, 1800)
    assert not s.done
    assert reply_to(s, "", None, 1800).endswith("Bye!") and s.done


def test_no_food_gives_an_example():
    s = session()
    assert reply_to(s, "kuch accha", NONE, 1800) == "Sorry, khana samajh nahi aaya. Jaise boliye: do roti aur dal."


def test_talk_never_runs_forever():
    s = session()
    for _ in range(8):
        reply_to(s, "ek chai", CHAI, 1000)
    assert s.done


# ---- through the API, with a fake Earshot that hears a queue of sentences ----

H = {"X-User-Id": "phone-talk-12345"}


@pytest.fixture
def client(tmp_path):
    heard = ["lunch mein 2 रोटी और दाल", "haan ek chai", "bas"]
    spoken: list[dict] = []

    def fake_earshot(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/stt":
            return httpx.Response(200, json={"text": heard.pop(0)})
        if request.url.path == "/tts":
            import json

            spoken.append(json.loads(request.content))
            return httpx.Response(200, content=b"\x00\x00" * 2400, headers={"x-sample-rate": "24000"})
        return httpx.Response(404)

    s = Settings(plate_db=str(tmp_path / "t.db"), speech_url="https://earshot.test", _env_file=None)
    app = create_app(s, speech=Speech(s, transport=httpx.MockTransport(fake_earshot)))
    with TestClient(app) as c:
        c.spoken = spoken
        c.post("/api/profile", json={"goal": "lose", "weight_kg": 72}, headers=H)
        yield c


def test_spoken_conversation_end_to_end(client):
    r = client.post("/api/talk/start", json={"meal": "lunch"}, headers=H).json()
    assert r["say"] == "Namaste! Lunch mein kya khaya?" and not r["done"]
    assert base64.b64decode(r["audio"])[:4] == b"RIFF"  # Earshot's voice, ready to play
    sid = r["session_id"]

    r = client.post(f"/api/talk/{sid}/voice", content=b"wav", headers=H).json()
    assert r["say"] == "Theek hai: 2 roti, dal. 420 calories. Aur kuch?"
    r = client.post(f"/api/talk/{sid}/voice", content=b"wav", headers=H).json()
    assert r["say"] == "Theek hai: chai. 80 calories. Aur kuch?"
    r = client.post(f"/api/talk/{sid}/voice", content=b"wav", headers=H).json()
    assert r["done"] and r["say"] == "Done! Lunch mein 500 calories. Aaj 1,300 calories baaki hain. Bye!"

    assert r["today"]["eaten"]["kcal"] == 500 and {m["meal"] for m in r["today"]["meals"]} == {"lunch"}
    assert all(x["voice"] == "Nivedita" and x["language"] == "hinglish" for x in client.spoken)
    # the talk is over: more turns are refused
    assert client.post(f"/api/talk/{sid}/text", json={"text": "dal"}, headers=H).status_code == 404


def test_silence_is_an_empty_body(client):
    sid = client.post("/api/talk/start", json={}, headers=H).json()["session_id"]
    r = client.post(f"/api/talk/{sid}/voice", content=b"", headers=H).json()
    assert r["heard"] == "" and r["say"] == "Maaf kijiye, sunai nahi diya. Phir se boliye?"


def test_someone_elses_talk_is_not_found(client):
    sid = client.post("/api/talk/start", json={}, headers=H).json()["session_id"]
    other = {"X-User-Id": "phone-other-99999"}
    client.post("/api/profile", json={"goal": "keep", "weight_kg": 60}, headers=other)
    assert client.post(f"/api/talk/{sid}/text", json={"text": "dal"}, headers=other).status_code == 404


# ---- languages ----


def test_english_talk_lines():
    s = TalkSession(id="t", user_id="u", meal="lunch", lang="en")
    assert opening_line("lunch", "en") == "Hi! What did you have for lunch?"
    assert reply_to(s, "two eggs", {"items": [{"name": "Egg", "qty": 2.0}], "kcal": 156}, 1644) == (
        "Got it: 2 eggs. 156 calories. Anything else?"
    )
    assert reply_to(s, "that's it", NONE, 1644) == "Done! Lunch: 156 calories. You have 1,644 calories left today. Bye!"
    assert spoken_items([{"name": "Salad", "qty": 0.5}], "en") == "half a salad"


def test_english_talk_uses_english_hearing_and_voice(client):
    assert client.put("/api/language", json={"lang": "en"}, headers=H).json() == {"lang": "en"}
    assert client.get("/api/today", headers=H).json()["lang"] == "en"
    r = client.post("/api/talk/start", json={"meal": "dinner"}, headers=H).json()
    assert r["say"] == "Hi! What did you have for dinner?"
    assert client.spoken[-1] == {"text": r["say"], "language": "en", "voice": "Nivedita"}


def test_unknown_language_is_refused(client):
    assert client.put("/api/language", json={"lang": "fr"}, headers=H).status_code == 422


def test_old_database_gets_the_language_column(tmp_path):
    import sqlite3

    from app.store import Store

    path = tmp_path / "old.db"
    db = sqlite3.connect(path)  # the first version's table, without "lang"
    db.execute(
        "CREATE TABLE profiles (id TEXT PRIMARY KEY, goal TEXT NOT NULL, weight_kg REAL NOT NULL, target_kg REAL,"
        " kcal INTEGER NOT NULL, protein_g INTEGER NOT NULL, tz TEXT NOT NULL, times TEXT NOT NULL, push TEXT)"
    )
    db.execute("INSERT INTO profiles VALUES ('old-user-1','lose',72,NULL,1800,110,'Asia/Kolkata','{}',NULL)")
    db.commit()
    db.close()
    assert Store(str(path)).get_profile("old-user-1")["lang"] == "hinglish"


def test_every_write_calls_the_hook(tmp_path):
    from app.store import Store

    st = Store(str(tmp_path / "h.db"))
    calls = []
    st.after_write = lambda: calls.append(1)
    st.save_profile("hook-user-1", "lose", 72, None, 1800, 110, "Asia/Kolkata")
    st.set_lang("hook-user-1", "en")
    assert len(calls) == 2


# ---- Telugu (spoken by the phone; Earshot doesn't know Telugu yet) ----


@pytest.mark.parametrize(
    ("text", "expect"),
    [
        ("రెండు చపాతీలు, పప్పు తిన్నాను", {"Roti": 2, "Dal": 1}),
        ("మూడు ఇడ్లీలు సాంబార్", {"Idli": 3, "Sambar": 1}),
        ("అన్నం పప్పుతో, కొంచెం పెరుగు", {"Rice": 1, "Dal": 1, "Curd": 0.5}),  # "పప్పుతో" = "with dal"
        ("2 గుడ్లు, ఒక టీ", {"Egg": 2, "Chai": 1}),
    ],
)
async def test_telugu_foods(text, expect):
    from datetime import datetime

    from app.parser import SimulatedParser

    out = await SimulatedParser().parse(text, datetime(2026, 12, 27, 13, 0))
    assert {i["name"]: i["qty"] for i in out["items"]} == expect


def test_telugu_talk_lines():
    s = TalkSession(id="t", user_id="u", meal="lunch", lang="te")
    assert opening_line("breakfast", "te") == "నమస్కారం! టిఫిన్‌కి ఏం తిన్నారు?"
    assert says_done("అంతే") and says_done("చాలు")
    assert reply_to(s, "రెండు చపాతీలు", {"items": [{"name": "Roti", "qty": 2.0}], "kcal": 240}, 1560).startswith("సరే: ")


def test_telugu_talk_uses_the_phone_not_earshot(client):
    client.put("/api/language", json={"lang": "te"}, headers=H)
    t = client.get("/api/today", headers=H).json()
    assert t["voice"] == {"engine": "phone", "phone_lang": "te-IN"}
    before = len(client.spoken)
    r = client.post("/api/talk/start", json={"meal": "lunch"}, headers=H).json()
    assert r["say"] == "నమస్కారం! మధ్యాహ్న భోజనంలో ఏం తిన్నారు?" and r["audio"] is None
    r = client.post(f"/api/talk/{r['session_id']}/text", json={"text": "రెండు చపాతీలు పప్పు"}, headers=H).json()
    assert r["say"].startswith("సరే: 2 roti, dal.") and r["today"]["eaten"]["kcal"] == 420
    assert len(client.spoken) == before  # Earshot's voice was never called for Telugu


def test_english_bowls_are_counted_in_bowls():
    items = [{"name": "Sambar", "qty": 2.0, "unit": "bowl"}, {"name": "Egg", "qty": 2.0, "unit": "piece"}]
    assert spoken_items(items, "en") == "2 bowls of sambar, 2 eggs"
