"""Photo eval: which cheap vision model on OpenRouter names Indian food best, fastest, for the least money?

    PYTHONPATH=. uv run python eval/run_photo_eval.py qwen/qwen3.7-flash google/gemma-4-26b-a4b-it …

PAID: one call per photo per model (fractions of a cent each). Uses LLM_API_KEY from backend/.env.
Photos: eval/photos.json lists 12 public Wikipedia food photos (downloaded into eval/photos/, not committed:
they are other people's CC-licensed photos). They are NOT user meal photos: clean, well-lit, one dish each.

Per photo it records:
  hit   the right food is in the model's list
  safe  hit, or the voice would ask "is it X or Y?" with the right food as an option (you'd fix it in one word)
  ms    time for the whole call, measured here
  cost  what OpenRouter says the call cost (usage.cost)
"""

from __future__ import annotations

import asyncio
import base64
import json
import sys
import time
import urllib.request
from pathlib import Path

import httpx

from app.config import Settings
from app.foods import FOODS
from app.photo import PROMPT, plan_questions, read_look

HERE = Path(__file__).parent
UA = {"User-Agent": "PlateEval/0.1 (test script)"}


def photo_bytes(case: dict) -> bytes:
    path = HERE / "photos" / f"{case['id']}.jpg"
    if not path.exists():
        req = urllib.request.Request(case["url"], headers=UA)
        path.write_bytes(urllib.request.urlopen(req, timeout=30).read())
        time.sleep(1)
    return path.read_bytes()


async def one(http: httpx.AsyncClient, model: str, case: dict) -> dict:
    table = "; ".join(f"{f.name} ({f.unit})" for f in FOODS)
    url = "data:image/jpeg;base64," + base64.b64encode(photo_bytes(case)).decode()
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": PROMPT.replace("{table}", table)},
            {"role": "user", "content": [{"type": "image_url", "image_url": {"url": url}}]},
        ],
        "response_format": {"type": "json_object"},
        "max_tokens": 600,
        "temperature": 0,
        "usage": {"include": True},
        "reasoning": {"enabled": False},  # same as the app
    }
    start = time.perf_counter()
    try:
        r = await http.post("/chat/completions", json=body)
        if r.status_code == 400:  # same as the app: retry without the "no thinking" switch
            body.pop("reasoning")
            r = await http.post("/chat/completions", json=body)
        ms = round((time.perf_counter() - start) * 1000)
        r.raise_for_status()
        data = r.json()
        raw = data["choices"][0]["message"]["content"] or ""
        if "{" not in raw:
            raise ValueError(f"no JSON (finish: {data['choices'][0].get('finish_reason')}) {raw[:60]!r}")
        look = read_look(json.loads(raw[raw.find("{") : raw.rfind("}") + 1]))
        cost = float(data.get("usage", {}).get("cost") or 0)
    except Exception as e:  # noqa: BLE001 (an eval records every failure as a miss)
        return {"id": case["id"], "model": model, "error": f"{type(e).__name__}: {str(e)[:120]}", "hit": False,
                "safe": False, "ms": round((time.perf_counter() - start) * 1000), "cost": 0.0}  # fmt: skip
    names = [s.item["name"] for s in look.items]
    accept = {a.lower() for a in case["accept"]}
    hit = any(n.lower() in accept for n in names)
    asked = [o for q in plan_questions(look) if q["kind"] == "which" for o in q["options"]]
    safe = hit or any(o.lower() in accept for o in asked)
    return {"id": case["id"], "model": model, "seen": names, "asked": asked, "hit": hit, "safe": safe, "ms": ms,
            "cost": cost}  # fmt: skip


async def main(models: list[str]) -> None:
    s = Settings()
    key = s.llm_api_key.get_secret_value() if s.llm_api_key else ""
    if not key:
        sys.exit("LLM_API_KEY is missing in backend/.env")
    cases = json.loads((HERE / "photos.json").read_text())
    (HERE / "photos").mkdir(exist_ok=True)
    rows = []
    async with httpx.AsyncClient(
        base_url=s.llm_base_url, timeout=60, headers={"Authorization": f"Bearer {key}", "X-Title": "Plate eval"}
    ) as http:
        for model in models:
            for case in cases:  # one at a time: fair timings
                row = await one(http, model, case)
                rows.append(row)
                mark = "✓" if row["hit"] else ("~" if row["safe"] else "✗")
                print(f"{mark} {model:34} {case['id']:15} {row['ms']:>6} ms  {row.get('seen') or row.get('error')}")
    print("\nmodel                               hit   safe  median ms  cost/photo")
    for model in models:
        mine = [r for r in rows if r["model"] == model]
        ms = sorted(r["ms"] for r in mine)
        cost = sum(r["cost"] for r in mine) / len(mine)
        print(f"{model:34} {sum(r['hit'] for r in mine):>2}/{len(mine)}  {sum(r['safe'] for r in mine):>2}/{len(mine)}"
              f"  {ms[len(ms) // 2]:>8}  ${cost:.6f}")  # fmt: skip
    (HERE / "results_photo.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1:] or ["qwen/qwen3.7-flash"]))
