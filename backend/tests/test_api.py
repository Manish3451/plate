"""The API end to end, with a fake Earshot speech service (no GPU, no money)."""

import json
from datetime import UTC, datetime

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.jobs import run_reminders
from app.main import create_app
from app.speech import Speech

H = {"X-User-Id": "phone-test-1234"}


def fake_earshot(request: httpx.Request) -> httpx.Response:
    """Answers like Earshot's speech service: /stt hears a fixed sentence, /tts returns 0.1 s of silence."""
    assert request.headers["x-speech-token"] == "secret"
    if request.url.path == "/stt":
        return httpx.Response(200, json={"text": "Lunch me 2 roti, dal aur thodi salad", "ms": 400})
    if request.url.path == "/tts":
        return httpx.Response(200, content=b"\x00\x00" * 2400, headers={"x-sample-rate": "24000"})
    return httpx.Response(404)


@pytest.fixture
def client(tmp_path):
    s = Settings(
        plate_db=str(tmp_path / "t.db"), speech_url="https://earshot.test", speech_token="secret", _env_file=None
    )
    app = create_app(s, speech=Speech(s, transport=httpx.MockTransport(fake_earshot)))
    with TestClient(app) as c:
        yield c


def test_goal_then_text_meal_then_today(client):
    r = client.post("/api/profile", json={"goal": "lose", "weight_kg": 72, "tz": "Asia/Kolkata"}, headers=H)
    assert r.json() == {"target": {"kcal": 1800, "protein_g": 110}}

    r = client.post("/api/meal/text", json={"text": "breakfast: two eggs and a toast"}, headers=H).json()
    assert r["parsed"]["meal"] == "breakfast"
    assert r["parsed"]["kcal"] == 236
    assert r["say"] == "Logged. 236 kcal, 15 g protein. You have 1,564 left today."

    t = client.get("/api/today", headers=H).json()
    assert t["eaten"]["kcal"] == 236 and t["left_kcal"] == 1564 and len(t["meals"]) == 1


def test_voice_meal_goes_through_earshot(client):
    client.post("/api/profile", json={"goal": "lose", "weight_kg": 72}, headers=H)
    r = client.post("/api/meal/voice", content=b"fake-audio", headers=H).json()
    assert r["heard"] == "Lunch me 2 roti, dal aur thodi salad"
    assert r["parsed"]["meal"] == "lunch" and r["parsed"]["kcal"] == 460


def test_speak_returns_a_wav(client):
    r = client.post("/api/speak", json={"text": "Logged."}, headers=H)
    assert r.headers["content-type"] == "audio/wav" and r.content[:4] == b"RIFF"


def test_voice_off_gives_503_so_the_app_falls_back(tmp_path):
    s = Settings(plate_db=str(tmp_path / "t.db"), speech_url="", _env_file=None)
    with TestClient(create_app(s)) as c:
        c.post("/api/profile", json={"goal": "keep", "weight_kg": 60}, headers=H)
        assert c.post("/api/meal/voice", content=b"x", headers=H).status_code == 503


def test_meal_needs_a_goal_first(client):
    assert client.post("/api/meal/text", json={"text": "dal"}, headers=H).status_code == 404


def test_missing_or_bad_user_id_is_refused(client):
    assert client.get("/api/today").status_code == 422
    assert client.get("/api/today", headers={"X-User-Id": "x"}).status_code == 422


def test_reminder_times_saved_and_validated(client):
    client.post("/api/profile", json={"goal": "lose", "weight_kg": 72}, headers=H)
    good = {
        "breakfast": {"time": "08:30", "on": True},
        "lunch": {"time": "13:30", "on": True},
        "dinner": {"time": "20:30", "on": False},
    }
    assert client.put("/api/reminders", json=good, headers=H).status_code == 200
    assert client.get("/api/today", headers=H).json()["times"]["dinner"]["on"] is False
    bad = good | {"lunch": {"time": "13:32", "on": True}}
    assert client.put("/api/reminders", json=bad, headers=H).status_code == 422


def test_reminder_job_sends_only_to_subscribed_people_not_yet_logged(client):
    client.post("/api/profile", json={"goal": "lose", "weight_kg": 72, "tz": "Asia/Kolkata"}, headers=H)
    client.post("/api/push", json={"endpoint": "https://push.example/abc", "keys": {}}, headers=H)
    store = client.app.state.store
    sent: list = []
    lunch_india = datetime(2026, 12, 27, 8, 0, tzinfo=UTC)  # 13:30 in India
    run_reminders(store, lunch_india, lambda sub, r: sent.append((sub["endpoint"], r.meal)))
    assert sent == [("https://push.example/abc", "lunch")]

    # once lunch is logged for that day, the same moment sends nothing
    store.add_meal(
        "phone-test-1234",
        "2026-12-27",
        {"meal": "lunch", "items": [], "kcal": 0, "protein_g": 0, "brain": "simulated"},
        "dal",
    )
    sent.clear()
    run_reminders(store, lunch_india, lambda sub, r: sent.append(r))
    assert sent == []
    assert json.dumps(store.get_profile("phone-test-1234")["push"])  # subscription kept


def test_fix_it_deletes_the_meal(client):
    client.post("/api/profile", json={"goal": "lose", "weight_kg": 72}, headers=H)
    r = client.post("/api/meal/text", json={"text": "lunch: dal"}, headers=H).json()
    assert r["meal_id"] and r["today"]["eaten"]["kcal"] == 180
    t = client.delete(f"/api/meal/{r['meal_id']}", headers=H).json()
    assert t["eaten"]["kcal"] == 0
    assert client.delete(f"/api/meal/{r['meal_id']}", headers=H).status_code == 404


def test_reminder_job_is_locked(client):
    assert client.post("/api/jobs/reminders").status_code == 403


def test_vapid_keys_have_the_right_size():
    import base64

    from app.push import new_keys

    private, public = new_keys()
    pad = lambda s: s + "=" * (-len(s) % 4)  # noqa: E731
    assert len(base64.urlsafe_b64decode(pad(private))) == 32
    assert len(base64.urlsafe_b64decode(pad(public))) == 65  # 0x04 + x + y: what subscribe() expects


def test_unknown_api_path_is_404_not_the_app(client):
    assert client.get("/api/nope").status_code == 404


def test_push_subjects_are_ones_the_push_library_accepts():
    from py_vapid import _check_sub

    from app.config import Settings

    assert _check_sub(Settings(_env_file=None).vapid_subject)
    assert _check_sub("https://manishmandal192--plate.us-east.modal.run")  # the one modal_app.py sets
    assert not _check_sub("https://example.com/plate")  # a path is refused: this stopped every reminder


def test_one_failed_push_does_not_stop_the_others(client):
    from app.config import Settings
    from app.push import make_sender
    from app.reminders import Reminder

    s = Settings(_env_file=None, vapid_public_key="x", vapid_private_key="not-a-real-key")
    send = make_sender(s)
    assert send({"endpoint": "https://push.example/1", "keys": {}}, Reminder("u1", "lunch", "Lunch?")) is False
