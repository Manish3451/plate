"""Score a brain on 10 meals: is its calorie number within 25% of the expected one?

    PYTHONPATH=. uv run python eval/run_eval.py                 free: the simulated brain
    PYTHONPATH=. uv run python eval/run_eval.py --brain llm     PAID: 10 short OpenRouter calls,
                                                       well under a cent; only with Manish's OK

Writes eval/results_<brain>.json and prints a table.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from datetime import datetime
from pathlib import Path

from app.config import get_settings
from app.parser import LLMParser, SimulatedParser

HERE = Path(__file__).parent
TOLERANCE = 0.25
NOON = datetime(2026, 12, 27, 13, 0)  # fixed clock, so meal guesses are repeatable


async def main(brain: str) -> None:
    cases = json.loads((HERE / "meals.json").read_text())["cases"]
    if brain == "llm":
        s = get_settings()
        if s.llm_api_key is None:
            raise SystemExit("LLM_API_KEY is not set in backend/.env")
        parser = LLMParser(s)
    else:
        parser = SimulatedParser()

    rows, passed = [], 0
    for c in cases:
        t0 = time.perf_counter()
        out = await parser.parse(c["text"], NOON)
        ms = round((time.perf_counter() - t0) * 1000)
        err = (out["kcal"] - c["expected_kcal"]) / c["expected_kcal"]
        ok = abs(err) <= TOLERANCE
        passed += ok
        rows.append(
            {
                "text": c["text"],
                "expected": c["expected_kcal"],
                "got": out["kcal"],
                "error_pct": round(err * 100),
                "pass": ok,
                "items": [i["name"] for i in out["items"]],
                "ms": ms,
            }
        )
        print(f"{'pass' if ok else 'FAIL'}  {out['kcal']:>4} vs {c['expected_kcal']:>4} ({err:+.0%})  {c['text']}")

    print(f"\n{brain}: {passed}/{len(cases)} within ±{TOLERANCE:.0%}")
    (HERE / f"results_{brain}.json").write_text(
        json.dumps({"brain": brain, "score": f"{passed}/{len(cases)}", "rows": rows}, indent=2)
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--brain", choices=["simulated", "llm"], default="simulated")
    asyncio.run(main(ap.parse_args().brain))
