"""The LLM brain: the server trusts its decisions but checks its numbers. A fake LLM plays the model here."""

import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app import brain
from app.brain import Decision, read_decision, system_prompt
from app.config import Settings
from app.main import create_app
from app.photo import Look, Seen, priced

H = {"X-User-Id": "u-brain-test-1"}


def test_read_decision_prices_known_foods_from_our_table():
    d = read_decision({"say": "Got it.", "log": [{"name": "Roti", "qty": 2, "kcal": 999, "protein_g": 1}]})
    assert d.log[0]["kcal"] == 240  # our table, not the model's 999


def test_read_decision_keeps_unknown_foods_and_drops_nonsense():
    d = read_decision(
        {
            "say": "Okay.",
            "log": [
                {"name": "Pongal", "qty": 1, "kcal": 300, "protein_g": 8},
                {"name": "Air", "qty": 1, "kcal": -5},
                {"name": "", "qty": 1, "kcal": 100},
                {"name": "Cake", "qty": 0, "kcal": 300},
            ],
            "meal": "elevenses",
        }
    )
    assert [i["name"] for i in d.log] == ["Pongal"] and d.meal is None


def test_empty_reply_is_an_error():
    with pytest.raises(ValueError):
        read_decision({"say": "  "})


def test_prompt_carries_language_and_situation():
    p = system_prompt({"mode": "photo", "meal": "lunch", "lang": "te", "left": 1500, "seen": '[{"name": "Dal"}]'})
    assert "Telugu script" in p and '"name": "Dal"' in p and "{LEFT}" in p  # the server fills the numbers


class ScriptedTalker:
    """Plays back decisions in order and records what it was asked."""

    def __init__(self, *decisions):
        self.decisions = list(decisions)
        self.calls = []

    async def reply(self, history, heard, ctx):
        self.calls.append({"history": list(history), "heard": heard, "ctx": ctx})
        d = self.decisions.pop(0)
        if isinstance(d, Exception):
            raise d
        return d


class FakeVision:
    async def look(self, image, mime):
        return Look(items=[Seen(priced("Sambar", 1), 0.8, "Dal", True)], brain="llm")


def client(tmp_path, talker, vision=None):
    s = Settings(plate_db=str(tmp_path / "t.db"), speech_url="", _env_file=None)
    c = TestClient(create_app(s, talker=talker, vision=vision))
    c.post("/api/profile", json={"goal": "keep", "weight_kg": 72}, headers=H)
    return c


def test_a_talk_run_by_the_llm(tmp_path):
    roti = {"name": "Roti", "qty": 2, "unit": "piece", "kcal": 240, "protein_g": 6}
    t = ScriptedTalker(
        Decision("Namaste! Lunch mein kya khaya?"),
        Decision("Theek hai, 2 roti. 240 calories. Aur kuch?", log=[priced("Roti", 2)]),
        Decision("Done! Lunch mein 240 calories. Bye!", done=True),
    )
    c = client(tmp_path, t)
    r = c.post("/api/talk/start", json={"meal": "lunch"}, headers=H).json()
    assert r["say"] == "Namaste! Lunch mein kya khaya?"
    sid = r["session_id"]
    r = c.post(f"/api/talk/{sid}/text", json={"text": "do roti"}, headers=H).json()
    assert r["today"]["eaten"]["kcal"] == 240 and r["today"]["meals"][0]["brain"] == "llm"
    r = c.post(f"/api/talk/{sid}/text", json={"text": "bas"}, headers=H).json()
    assert r["done"]
    last = t.calls[-1]
    assert last["heard"] == "bas" and last["ctx"]["logged"] == "2 Roti" and last["ctx"]["left"] == 2150 - 240
    assert [m["role"] for m in last["history"]] == ["assistant", "user", "assistant"]
    assert roti["kcal"] == 240


def test_llm_failure_falls_back_to_the_rules(tmp_path):
    t = ScriptedTalker(httpx.ConnectError("down"), ValueError("bad json"))
    c = client(tmp_path, t)
    r = c.post("/api/talk/start", json={"meal": "lunch"}, headers=H).json()
    assert r["say"] == "Namaste! Lunch mein kya khaya?"  # the fixed opening line
    r = c.post(f"/api/talk/{r['session_id']}/text", json={"text": "2 roti aur dal"}, headers=H).json()
    assert r["today"]["eaten"]["kcal"] == 420  # the rules parser logged it


def test_greet_open_camera(tmp_path):
    t = ScriptedTalker(Decision("Hi, I'm Plate."), Decision("Opening the camera.", done=True, open_camera=True))
    c = client(tmp_path, t)
    r = c.post("/api/talk/start", json={"mode": "greet"}, headers=H).json()
    assert t.calls[0]["ctx"]["mode"] == "greet"
    r = c.post(f"/api/talk/{r['session_id']}/text", json={"text": "photo"}, headers=H).json()
    assert r["done"] and r["action"] == "photo"


def test_photo_goes_to_the_llm_with_what_was_seen(tmp_path):
    t = ScriptedTalker(Decision("I can see a bowl of sambar. Is it sambar or dal?"))
    c = client(tmp_path, t, FakeVision())
    r = c.post("/api/talk/photo", content=b"jpeg", headers=H | {"Content-Type": "image/jpeg"}).json()
    ctx = t.calls[0]["ctx"]
    assert ctx["mode"] == "photo" and json.loads(ctx["seen"])[0] == {
        "name": "Sambar", "qty": 1, "unit": "bowl", "sure": 0.8, "maybe": "Dal", "amount_sure": True,
    }  # fmt: skip
    assert r["seen"][0]["name"] == "Sambar" and not r["done"]


def test_talk_always_ends_after_max_turns(tmp_path):
    t = ScriptedTalker(*[Decision("Aur kuch?") for _ in range(brain.MAX_TURNS + 1)])
    c = client(tmp_path, t)
    sid = c.post("/api/talk/start", json={"meal": "lunch"}, headers=H).json()["session_id"]
    for _ in range(brain.MAX_TURNS - 1):
        r = c.post(f"/api/talk/{sid}/text", json={"text": "hmm"}, headers=H).json()
    assert r["done"]


def test_llm_talker_sends_history_and_reads_json():
    seen = {}

    def fake(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen["messages"] = body["messages"]
        content = json.dumps({"say": "Got it: 2 roti.", "log": [{"name": "Roti", "qty": 2, "kcal": 240}]})
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    import asyncio

    s = Settings(plate_brain="llm", llm_api_key="test", _env_file=None)
    talker = brain.LLMTalker(s, transport=httpx.MockTransport(fake))
    ctx = {"mode": "meal", "meal": "lunch", "lang": "hinglish", "left": 2000}
    d = asyncio.run(talker.reply([{"role": "assistant", "content": "Lunch mein kya khaya?"}], "", ctx))
    assert seen["messages"][0]["role"] == "system" and seen["messages"][-1]["content"] == "(silence)"
    assert d.log[0]["kcal"] == 240


def test_a_correction_replaces_what_was_logged(tmp_path):
    t = ScriptedTalker(
        Decision("Lunch?"),
        Decision("Added rice and rajma, 410 calories.", log=[priced("Rice", 1), priced("Rajma", 1)]),
        Decision("Fixed: two bowls of rice.", log=[priced("Rice", 2)], unlog=[("rice", None)]),
    )
    c = client(tmp_path, t)
    sid = c.post("/api/talk/start", json={"meal": "lunch"}, headers=H).json()["session_id"]
    c.post(f"/api/talk/{sid}/text", json={"text": "rice and rajma"}, headers=H)
    r = c.post(f"/api/talk/{sid}/text", json={"text": "two bowls of rice"}, headers=H).json()
    items = sorted((i["name"], i["qty"]) for m in r["today"]["meals"] for i in m["items"])
    assert items == [("Rajma", 1), ("Rice", 2)]
    assert r["today"]["eaten"]["kcal"] == 210 + 400


def test_same_food_with_a_new_amount_is_a_correction(tmp_path):
    t = ScriptedTalker(  # the LLM forgot "unlog": the server still replaces 1 rice with 2
        Decision("Lunch?"),
        Decision("Added rice and rajma.", log=[priced("Rice", 1), priced("Rajma", 1)]),
        Decision("Fixed: two bowls of rice.", log=[priced("Rice", 2)]),
    )
    c = client(tmp_path, t)
    sid = c.post("/api/talk/start", json={"meal": "lunch"}, headers=H).json()["session_id"]
    c.post(f"/api/talk/{sid}/text", json={"text": "rice and rajma"}, headers=H)
    r = c.post(f"/api/talk/{sid}/text", json={"text": "it was two bowls of rice"}, headers=H).json()
    items = sorted((i["name"], i["qty"]) for m in r["today"]["meals"] for i in m["items"])
    assert items == [("Rajma", 1), ("Rice", 2)]


def test_three_silences_end_the_talk(tmp_path):
    t = ScriptedTalker(*[Decision("Sorry, I didn't hear you.") for _ in range(5)])
    c = client(tmp_path, t)
    sid = c.post("/api/talk/start", json={"meal": "lunch"}, headers=H).json()["session_id"]
    done = [c.post(f"/api/talk/{sid}/text", json={"text": " "}, headers=H).json()["done"] for _ in range(3)]
    assert done == [False, False, True]


def test_units_are_stripped_from_names():
    assert brain.plain_name("Dal bowl") == "Dal" and brain.plain_name("Rajma (bowl)") == "Rajma"
    assert brain.plain_name("Plate") == "Plate"
    d = read_decision({"say": "ok", "log": [{"name": "Rajma bowl", "qty": 1, "kcal": 400}]})
    assert d.log[0] == priced("Rajma", 1)  # found in our table: 210 kcal, not the model's 400


def test_the_server_fills_in_the_numbers(tmp_path):
    t = ScriptedTalker(
        Decision("Lunch?"),
        Decision(
            "{ADDED} add. Lunch mein {MEAL} calories. Aaj {LEFT} calories baaki.", log=[priced("Roti", 2)], done=True
        ),
    )
    c = client(tmp_path, t)
    sid = c.post("/api/talk/start", json={"meal": "lunch"}, headers=H).json()["session_id"]
    r = c.post(f"/api/talk/{sid}/text", json={"text": "2 roti"}, headers=H).json()
    assert r["say"] == "240 add. Lunch mein 240 calories. Aaj 1,910 calories baaki."


def test_the_same_food_is_not_logged_twice(tmp_path):
    t = ScriptedTalker(
        Decision("Lunch?"), Decision("Dal.", log=[priced("Dal", 1)]), Decision("Dal.", log=[priced("Dal", 1)])
    )
    c = client(tmp_path, t)
    sid = c.post("/api/talk/start", json={"meal": "lunch"}, headers=H).json()["session_id"]
    c.post(f"/api/talk/{sid}/text", json={"text": "dal"}, headers=H)
    r = c.post(f"/api/talk/{sid}/text", json={"text": "dal and rice"}, headers=H).json()
    assert r["today"]["eaten"]["kcal"] == 180


# ---- which meal is it? ----


@pytest.mark.parametrize(
    ("hhmm", "logged", "meal", "sure"),
    [
        ("08:30", set(), "breakfast", True),
        ("11:15", set(), "brunch", False),  # in between: ask "brunch or lunch?"
        ("11:15", {"breakfast"}, "lunch", False),
        ("13:00", set(), "lunch", True),
        ("13:00", {"lunch"}, "lunch", False),  # a second lunch? ask
        ("13:00", {"brunch"}, "lunch", False),  # brunch already covered lunch
        ("17:00", set(), "snack", False),
        ("20:00", set(), "dinner", True),
        ("01:00", set(), "breakfast", False),  # 1 am "breakfast": ask
        ("23:30", set(), "snack", False),
    ],
)
def test_expected_meal(hhmm, logged, meal, sure):
    from datetime import datetime

    from app.parser import expected_meal

    h, m = map(int, hhmm.split(":"))
    assert expected_meal(datetime(2026, 12, 27, h, m), logged) == (meal, sure)


def test_unsure_meal_tells_the_llm_to_ask():
    p = system_prompt({"mode": "meal", "meal": "brunch", "lang": "en", "left": 1, "meal_sure": False, "time": "11:15"})
    assert "NOT sure" in p and "brunch or lunch" in p and "11:15" in p


def test_naming_the_meal_moves_what_was_logged(tmp_path):
    t = ScriptedTalker(
        Decision("Is this your brunch or lunch?"),
        Decision("Added poha. Brunch or lunch?", log=[priced("Poha", 1)]),
        Decision("Got it, brunch.", meal="brunch", done=True),
    )
    c = client(tmp_path, t)
    sid = c.post("/api/talk/start", json={"meal": "lunch"}, headers=H).json()["session_id"]
    c.post(f"/api/talk/{sid}/text", json={"text": "poha"}, headers=H)
    r = c.post(f"/api/talk/{sid}/text", json={"text": "brunch"}, headers=H).json()
    assert [m["meal"] for m in r["today"]["meals"]] == ["brunch"]


def test_brunch_skips_breakfast_and_lunch_reminders(tmp_path):
    from app.store import Store

    st = Store(str(tmp_path / "s.db"))
    st.save_profile("u1", "keep", 72, None, 2150, 90, "Asia/Kolkata")
    st.add_meal("u1", "2026-12-27", {"meal": "brunch", "items": [], "kcal": 0, "protein_g": 0, "brain": "llm"}, "x")
    assert {m for _, _, m in st.logged_on({"2026-12-27"})} == {"brunch", "breakfast", "lunch"}


# ---- reset and edit ----


def test_read_decision_unlog_and_clear():
    d = read_decision(
        {
            "say": "Done.",
            "unlog": [{"name": "Roti (piece)", "meal": "breakfast"}, "dal bowl", {"name": ""}],
            "clear_meals": ["lunch", "elevenses"],
        }
    )
    assert d.unlog == [("roti", "breakfast"), ("dal", None)] and d.clear_meals == ["lunch"]


def test_reset_breakfast_by_voice(tmp_path):
    t = ScriptedTalker(
        Decision("Breakfast?"),
        Decision("Added.", log=[priced("Roti", 2)]),
        Decision("Hi again."),
        Decision("Breakfast cleared.", clear_meals=["breakfast"], done=True),
    )
    c = client(tmp_path, t)
    sid = c.post("/api/talk/start", json={"meal": "breakfast"}, headers=H).json()["session_id"]
    c.post(f"/api/talk/{sid}/text", json={"text": "2 roti"}, headers=H)
    sid2 = c.post("/api/talk/start", json={"meal": "lunch"}, headers=H).json()["session_id"]
    assert "breakfast: 2 Roti" in t.calls[-1]["ctx"]["today_log"]  # the LLM sees today's log
    r = c.post(f"/api/talk/{sid2}/text", json={"text": "reset my breakfast"}, headers=H).json()
    assert r["today"]["meals"] == [] and r["today"]["eaten"]["kcal"] == 0


def test_fix_another_meal_by_voice(tmp_path):
    fixed = priced("Roti", 3)
    fixed["meal"] = "breakfast"
    t = ScriptedTalker(
        Decision("Breakfast?"),
        Decision("Added.", log=[priced("Roti", 2), priced("Chai", 1)]),
        Decision("Lunch?"),
        Decision("Fixed breakfast: 3 roti.", log=[fixed], unlog=[("roti", "breakfast")]),
    )
    c = client(tmp_path, t)
    sid = c.post("/api/talk/start", json={"meal": "breakfast"}, headers=H).json()["session_id"]
    c.post(f"/api/talk/{sid}/text", json={"text": "2 roti and chai"}, headers=H)
    sid2 = c.post("/api/talk/start", json={"meal": "lunch"}, headers=H).json()["session_id"]
    r = c.post(f"/api/talk/{sid2}/text", json={"text": "breakfast was 3 roti"}, headers=H).json()
    items = sorted((m["meal"], i["name"], i["qty"]) for m in r["today"]["meals"] for i in m["items"])
    assert items == [("breakfast", "Chai", 1), ("breakfast", "Roti", 3)]


def test_edit_screen_changes_amounts_and_removes(tmp_path):
    c = client(tmp_path, ScriptedTalker())
    t = c.post("/api/meal/text", json={"text": "breakfast 2 roti aur chai"}, headers=H).json()["today"]
    mid = t["meals"][0]["id"]
    t = c.put(f"/api/meal/{mid}", json={"items": [{"name": "Roti", "qty": 3}]}, headers=H).json()
    assert t["meals"][0]["items"][0]["qty"] == 3 and t["eaten"]["kcal"] == 360  # chai removed
    t = c.put(f"/api/meal/{mid}", json={"items": []}, headers=H).json()
    assert t["meals"] == []  # nothing left: the entry is gone
    assert c.put(f"/api/meal/{mid}", json={"items": []}, headers=H).status_code == 404


def test_reset_button_clears_a_meal(tmp_path):
    c = client(tmp_path, ScriptedTalker())
    c.post("/api/meal/text", json={"text": "breakfast 2 roti"}, headers=H)
    c.post("/api/meal/text", json={"text": "breakfast ek chai"}, headers=H)
    c.post("/api/meal/text", json={"text": "lunch dal"}, headers=H)
    t = c.delete("/api/meals/breakfast", headers=H).json()
    assert [m["meal"] for m in t["meals"]] == ["lunch"]


def test_camera_talk_shoots_by_voice_and_logs_nothing(tmp_path):
    t = ScriptedTalker(
        Decision("Got it, pongal. Say click when ready.", log=[priced("Pongal", 2)]),  # a log here is ignored
        Decision("Taking it.", camera="shoot"),
    )
    c = client(tmp_path, t)
    r = c.post("/api/talk/start", json={"mode": "camera"}, headers=H).json()
    assert "click" in r["say"].lower() and not t.calls  # a fixed first line: no LLM wait before the camera
    sid = r["session_id"]
    quiet = c.post(f"/api/talk/{sid}/text", json={"text": " "}, headers=H).json()
    assert quiet["say"] == "" and not quiet["done"] and not t.calls  # quiet while aiming: no word, no LLM call
    r = c.post(f"/api/talk/{sid}/text", json={"text": "it's pongal, 2 bowls"}, headers=H).json()
    assert r["action"] is None and not r["done"]
    r = c.post(f"/api/talk/{sid}/text", json={"text": "click"}, headers=H).json()
    assert r["action"] == "shoot" and r["done"]
    assert t.calls[1]["ctx"]["said"] == "it's pongal, 2 bowls click"
    assert c.get("/api/today", headers=H).json()["meals"] == []


def test_camera_talk_cancel(tmp_path):
    c = client(tmp_path, ScriptedTalker(Decision("Okay, closing.", camera="cancel")))
    sid = c.post("/api/talk/start", json={"mode": "camera"}, headers=H).json()["session_id"]
    r = c.post(f"/api/talk/{sid}/text", json={"text": "band karo"}, headers=H).json()
    assert r["action"] == "cancel" and r["done"]


def test_photo_step_hears_what_was_said_while_aiming(tmp_path):
    t = ScriptedTalker(Decision("Got it: 2 bowls of pongal."))
    c = client(tmp_path, t, FakeVision())
    c.post("/api/talk/photo?said=it%27s%20pongal", content=b"jpeg", headers=H | {"Content-Type": "image/jpeg"})
    assert t.calls[0]["ctx"]["said"] == "it's pongal"
    assert "it's pongal" in brain.system_prompt(t.calls[0]["ctx"])


def test_read_decision_camera():
    assert brain.read_decision({"say": "Taking it.", "camera": "shoot"}).camera == "shoot"
    assert brain.read_decision({"say": "Hm.", "camera": "explode"}).camera is None


def test_camera_say_drops_number_placeholders():
    assert brain.camera_say("Theek hai, 2 balls add kar diye, {ADDED} calories. Aur kuch?", "Okay.") == "Aur kuch?"
    assert brain.camera_say("{ADDED} calories.", "Okay.") == "Okay."


def test_plain_text_reply_gets_one_json_retry():
    replies = iter(["Theek hai, baad mein baat karte hain.", json.dumps({"say": "Theek hai.", "done": True})])
    calls = []

    def fake(request: httpx.Request) -> httpx.Response:
        calls.append(json.loads(request.content)["messages"])
        return httpx.Response(200, json={"choices": [{"message": {"content": next(replies)}}]})

    import asyncio

    s = Settings(plate_brain="llm", llm_api_key="test", _env_file=None)
    talker = brain.LLMTalker(s, transport=httpx.MockTransport(fake))
    d = asyncio.run(talker.reply([], "", {"mode": "meal", "meal": "lunch", "lang": "hinglish", "left": 2000}))
    assert d.done and len(calls) == 2 and "JSON" in calls[1][-1]["content"]
