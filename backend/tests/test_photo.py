"""Photo logging: the question rules (pure) and whole photo talks through the API with a fake vision brain."""

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app import photo
from app.config import Settings
from app.main import create_app
from app.photo import Look, Seen, answer, plan_questions, priced, read_look
from app.talk import TalkSession, photo_opening, reply_to

H = {"X-User-Id": "u-photo-test-1"}
JPEG = {"Content-Type": "image/jpeg"}


def seen(name, qty=1, sure=0.95, maybe=None, amount_sure=True):
    return Seen(priced(name, qty), sure, maybe, amount_sure)


# ---- which questions get asked ----


def test_sure_and_no_lookalike_asks_nothing():
    assert plan_questions(Look(items=[seen("Roti", 2), seen("Banana")])) == []


def test_known_lookalike_is_asked_even_if_the_model_did_not_flag_it():
    qs = plan_questions(Look(items=[seen("Sambar", sure=0.8)]))
    assert qs == [{"kind": "which", "item": 0, "options": ["Sambar", "Dal"]}]


def test_very_sure_lookalike_is_not_asked():
    assert plan_questions(Look(items=[seen("Sambar", sure=0.95)])) == []


def test_unsure_name_with_a_maybe_is_asked():
    qs = plan_questions(Look(items=[seen("Khichdi", sure=0.5, maybe="Pongal")]))
    assert qs[0]["options"] == ["Khichdi", "Pongal"]


def test_names_come_before_amounts_and_at_most_three():
    look = Look(
        items=[
            seen("Rice", amount_sure=False),
            seen("Dal", sure=0.6),
            seen("Roti", 2, amount_sure=False),
            seen("Paratha", sure=0.6),
        ]
    )
    kinds = [q["kind"] for q in plan_questions(look)]
    assert kinds == ["which", "which", "amount"]


# ---- answers ----


def test_answer_which_switches_the_food_and_its_calories():
    items = [priced("Sambar", 1)]
    assert answer({"kind": "which", "item": 0, "options": ["Sambar", "Dal"]}, items, "dal hai")
    assert items[0]["name"] == "Dal" and items[0]["kcal"] == 180


def test_answer_which_in_hindi_script():
    items = [priced("Sambar", 1)]
    answer({"kind": "which", "item": 0, "options": ["Sambar", "Dal"]}, items, "यह दाल है")
    assert items[0]["name"] == "Dal"


def test_answer_yes_keeps_the_guess():
    items = [priced("Sambar", 1)]
    assert not answer({"kind": "which", "item": 0, "options": ["Sambar", "Dal"]}, items, "haan")
    assert items[0]["name"] == "Sambar"


def test_answer_amount():
    items = [priced("Rice", 1)]
    assert answer({"kind": "amount", "item": 0}, items, "do katori")
    assert items[0]["qty"] == 2 and items[0]["kcal"] == 400


def test_answer_amount_for_an_unknown_food_scales_its_guess():
    items = [priced("Pongal", 1, 300, 8)]
    answer({"kind": "amount", "item": 0}, items, "half")
    assert items[0]["kcal"] == 150 and items[0]["protein_g"] == 4


# ---- reading the model's JSON ----


def test_read_look_drops_nonsense():
    look = read_look(
        {
            "problem": None,
            "items": [
                {"name": "Rice", "sure": 0.9, "qty": 1, "kcal": 210},
                {"name": "", "kcal": 100},
                {"name": "Mystery", "kcal": 99999},
                {"name": "Pongal", "sure": "x", "kcal": 300},
            ],
        }
    )
    assert [s.item["name"] for s in look.items] == ["Rice"]
    assert look.items[0].item["kcal"] == 200  # known food: our table's number, not the model's


def test_read_look_strips_copied_units():
    look = read_look({"items": [{"name": "Roti (piece)", "qty": 2, "kcal": 240}]})
    assert look.items[0].item["name"] == "Roti" and look.items[0].item["kcal"] == 240


def test_read_look_problem():
    assert read_look({"problem": "not_food"}).ok is False


# ---- the opening line ----


def test_photo_opening_lines():
    s = TalkSession(id="t", user_id="u", meal="lunch")
    assert photo_opening(s, Look()) == "Photo mil gayi. Plate mein kya kya hai?"
    s = TalkSession(id="t", user_id="u", meal="lunch")
    say = photo_opening(s, Look(items=[seen("Rice"), seen("Sambar", sure=0.8)]))
    assert say == "Photo mein dikh raha hai: rice, sambar. Yeh sambar hai ya dal?"


def test_greet_mode_photo_word_opens_the_camera():
    s = TalkSession(id="t", user_id="u", meal="lunch", mode="greet")
    assert reply_to(s, "photo", {"items": [], "kcal": 0}, 1800).startswith("Theek hai, camera")
    assert s.done and s.action == "photo"


# ---- through the API ----


class FakeVision:
    def __init__(self, look):
        self.look_result = look

    async def look(self, image, mime):
        return self.look_result


@pytest.fixture
def make_client(tmp_path):
    def make(look: Look):
        s = Settings(plate_db=str(tmp_path / "t.db"), speech_url="", _env_file=None)
        c = TestClient(create_app(s, vision=FakeVision(look)))
        c.post("/api/profile", json={"goal": "keep", "weight_kg": 72}, headers=H)
        return c

    return make


def test_photo_talk_asks_then_logs(make_client):
    c = make_client(Look(items=[seen("Rice", amount_sure=False), seen("Sambar", sure=0.8)]))
    r = c.post("/api/talk/photo?meal=lunch", content=b"fakejpeg", headers=H | JPEG).json()
    assert r["say"].endswith("Yeh sambar hai ya dal?") and not r["done"]
    assert [x["name"] for x in r["seen"]] == ["Rice", "Sambar"]
    sid = r["session_id"]
    r = c.post(f"/api/talk/{sid}/text", json={"text": "dal"}, headers=H).json()
    assert r["say"] == "Rice kitna tha? Lagbhag 1 katori?"
    r = c.post(f"/api/talk/{sid}/text", json={"text": "do"}, headers=H).json()
    assert r["say"] == "Theek hai: 2 rice, dal. 580 calories. Aur kuch?"
    meal = r["today"]["meals"][0]
    assert meal["brain"] == "photo" and meal["kcal"] == 580
    r = c.post(f"/api/talk/{sid}/text", json={"text": "bas"}, headers=H).json()
    assert r["done"]


def test_sure_photo_logs_at_once(make_client):
    c = make_client(Look(items=[seen("Roti", 2), seen("Banana")]))
    r = c.post("/api/talk/photo", content=b"fakejpeg", headers=H | JPEG).json()
    assert r["say"] == "Theek hai: 2 roti, banana. 345 calories. Aur kuch?"
    assert r["today"]["eaten"]["kcal"] == 345 and len(r["seen"]) == 2


def test_no_vision_asks_what_it_is(make_client):
    c = make_client(Look())
    r = c.post("/api/talk/photo", content=b"fakejpeg", headers=H | JPEG).json()
    assert r["say"] == "Photo mil gayi. Plate mein kya kya hai?"
    r = c.post(f"/api/talk/{r['session_id']}/text", json={"text": "2 roti aur dal"}, headers=H).json()
    assert r["today"]["eaten"]["kcal"] == 420


def test_bad_photo_offers_the_camera_again(make_client):
    c = make_client(Look(ok=False, problem="unclear"))
    r = c.post("/api/talk/photo", content=b"fakejpeg", headers=H | JPEG).json()
    assert r["done"] and r["action"] == "photo"


def test_photo_must_be_an_image(make_client):
    c = make_client(Look())
    assert c.post("/api/talk/photo", content=b"x", headers=H | {"Content-Type": "text/plain"}).status_code == 415


def test_greet_start(make_client):
    c = make_client(Look())
    r = c.post("/api/talk/start", json={"mode": "greet"}, headers=H).json()
    assert r["say"].startswith("Namaste! Main Plate hoon")


def test_llm_vision_sends_the_image_and_reads_json():
    sent = {}

    def fake(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        sent["url"] = body["messages"][1]["content"][0]["image_url"]["url"]
        content = json.dumps({"problem": None, "items": [{"name": "Dal", "sure": 0.7, "qty": 1, "kcal": 180}]})
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    s = Settings(plate_vision="llm", llm_api_key="test", _env_file=None)
    v = photo.LLMVision(s, transport=httpx.MockTransport(fake))
    import asyncio

    look = asyncio.run(v.look(b"\xff\xd8", "image/jpeg"))
    assert sent["url"].startswith("data:image/jpeg;base64,")
    assert look.items[0].item["name"] == "Dal" and plan_questions(look)[0]["options"] == ["Dal", "Sambar"]


def test_llm_vision_retries_without_the_thinking_switch():
    calls = []

    def fake(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        calls.append("reasoning" in body)
        if "reasoning" in body:
            return httpx.Response(400, json={"error": "reasoning not supported"})
        content = json.dumps({"items": [{"name": "Upma", "sure": 0.8, "qty": 1, "kcal": 250}]})
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    import asyncio

    s = Settings(plate_vision="llm", llm_api_key="test", _env_file=None)
    look = asyncio.run(photo.LLMVision(s, transport=httpx.MockTransport(fake)).look(b"\xff\xd8", "image/jpeg"))
    assert calls == [True, False]
    assert plan_questions(look)[0]["options"] == ["Upma", "Pongal"]  # the pongal/upma look-alike from the eval
