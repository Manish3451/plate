"""Talk eval: does the LLM brain log the right foods, end when told, and speak the right language?

    PYTHONPATH=. uv run python eval/run_talk_eval.py [model]

PAID: ~35 OpenRouter calls (about a cent). Runs whole talks through the real API (speech off: text turns).
Each case passes only if ALL hold:
  foods  the foods logged match `expect` (by name), and `qty` checks hold (e.g. rice corrected to 2 bowls)
  ends   the talk ended when the person said they were done (or after silences)
  script Hinglish replies use Latin letters only (a voice reads them), Telugu replies use Telugu script
"""

from __future__ import annotations

import re
import sys
import tempfile
import time

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

CASES = [
    {
        "lang": "en",
        "say": ["I had brunch, poha and chai", "that's it"],
        "expect": ["Poha", "Chai"],
        "meal": "brunch",
        "note": "brunch",
    },  # fmt: skip
    {"lang": "hinglish", "say": ["do roti aur dal", "bas"], "expect": ["Roti", "Dal"]},
    {"lang": "hinglish", "say": ["ek plate poha aur chai", "nahi bas"], "expect": ["Poha", "Chai"]},
    {"lang": "en", "say": ["two eggs and a toast", "that's it"], "expect": ["Egg", "Toast"]},
    {"lang": "en", "say": ["I had chicken biryani", "one plate", "no thanks"], "expect": ["Biryani"]},
    {"lang": "hinglish", "say": ["3 idli sambar", "bus"], "expect": ["Idli", "Sambar"], "note": "ASR: bus = bas"},
    {"lang": "hinglish", "say": ["2 रोटी और दाल", "बस"], "expect": ["Roti", "Dal"], "note": "Devanagari input"},
    {"lang": "te", "say": ["రెండు చపాతీలు, పప్పు", "అంతే"], "expect": ["Roti", "Dal"], "note": "Telugu"},
    {
        "lang": "en",
        "say": ["rice and rajma", "sorry, it was two bowls of rice", "done"],
        "expect": ["Rice", "Rajma"],
        "qty": {"Rice": 2},
        "note": "correction must not double-log",
    },  # fmt: skip
    {
        "lang": "hinglish",
        "say": ["kya main pizza kha sakta hoon?", "theek hai, ek slice pizza khaya", "bas"],
        "expect": ["Pizza"],
        "note": "off-topic question first",
    },  # fmt: skip
    {"lang": "hinglish", "say": ["", "", ""], "expect": [], "note": "silence"},
    {
        "lang": "en",
        "say": ["this was my dinner, dal and rice", "that's all"],
        "expect": ["Dal", "Rice"],
        "meal": "dinner",
        "note": "meal switch",
    },  # fmt: skip
]

DEVANAGARI = re.compile(r"[ऀ-ॿ]")
TELUGU = re.compile(r"[ఀ-౿]")


def matches(logged: list[str], expect: list[str]) -> bool:
    """Every expected food logged (a name containing it counts: 'Boiled egg' for 'Egg'), and nothing extra."""
    low = [n.lower() for n in logged]
    found = all(any(e.lower() in n for n in low) for e in expect)
    extra = [n for n in low if not any(e.lower() in n for e in expect)]
    return found and not extra


def main(model: str | None) -> None:
    db = tempfile.mktemp(suffix=".db")
    s = Settings(plate_brain="llm", plate_db=db, speech_url="", **({"llm_model": model} if model else {}))
    if not s.use_llm:
        sys.exit("LLM_API_KEY is missing in backend/.env")
    print("model:", s.llm_model)
    # Entered (like `with`), so every request runs on ONE event loop, as on the real server. Without it each
    # request gets a new loop, and the LLM client's open connection (made on the first loop) breaks.
    c = TestClient(create_app(s)).__enter__()
    passed, turn_ms = 0, []
    for n, case in enumerate(CASES, 1):
        h = {"X-User-Id": f"u-talk-eval-{n:03d}"}
        c.post("/api/profile", json={"goal": "keep", "weight_kg": 72, "lang": case["lang"]}, headers=h)
        r = c.post("/api/talk/start", json={"meal": "lunch"}, headers=h).json()
        lines, sid = [r["say"]], r["session_id"]
        for said in case["say"]:
            if r["done"]:
                break
            t0 = time.perf_counter()
            if said:
                r = c.post(f"/api/talk/{sid}/text", json={"text": said}, headers=h)
            else:  # silence: the voice endpoint with an empty body, as the app sends it
                r = c.post(f"/api/talk/{sid}/voice", content=b"", headers=h)
            turn_ms.append((time.perf_counter() - t0) * 1000)
            r = r.json()
            lines.append(f"[{said or 'silence'}] → {r['say']}")
        meals = c.get("/api/today", headers=h).json()["meals"]
        items = [i for m in meals for i in m["items"]]
        names = [i["name"] for i in items]
        foods = matches(names, case["expect"])
        for food, q in case.get("qty", {}).items():
            foods = foods and sum(i["qty"] for i in items if food.lower() in i["name"].lower()) == q
        if case.get("meal"):
            foods = foods and all(m["meal"] == case["meal"] for m in meals)
        says = " ".join(line.split("] → ")[-1] for line in lines)  # Plate's words only, not the person's
        script = not DEVANAGARI.search(says) if case["lang"] == "hinglish" else True
        if case["lang"] == "te":
            script = bool(TELUGU.search(says))
        ends = bool(r["done"])
        ok = foods and ends and script
        passed += ok
        print(f"\n{'✓' if ok else '✗'} {n}. {case['lang']} {case.get('note', '')}  foods={foods} ends={ends} "
              f"script={script}  logged={[(i['name'], i['qty']) for i in items]}")  # fmt: skip
        for line in lines:
            print("   ", line)
    turn_ms.sort()
    median = turn_ms[len(turn_ms) // 2]
    print(f"\n{passed}/{len(CASES)} talks passed. Median turn {median:.0f} ms (LLM only, no speech).")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
