# Eval

10 spoken-style meals (English, Hindi, Hinglish). Pass = the calorie total is within ±25% of the expected value.
Expected values are typical home portions from common nutrition tables, rounded: **estimates, not lab measurements**.
Cases: [backend/eval/meals.json](backend/eval/meals.json). Run: `cd backend && PYTHONPATH=. uv run python eval/run_eval.py`.

## Simulated brain (free, rules + 33-food table), 2026-12-27, v0.1.0

| # | input | expected kcal | got | error | pass? |
|---|---|---|---|---|---|
| 1 | Breakfast: two eggs and a toast | 235 | 236 | +0% | yes |
| 2 | Lunch me 2 roti, dal aur thodi salad | 430 | 460 | +7% | yes |
| 3 | nashta mein poha aur ek chai | 350 | 330 | −6% | yes |
| 4 | 3 idli with a bowl of sambar | 300 | 304 | +1% | yes |
| 5 | dinner: 1 bowl rice, rajma and curd | 505 | 500 | −1% | yes |
| 6 | do aloo paratha with dahi | 670 | 690 | +3% | yes |
| 7 | a protein shake with a banana | 225 | 225 | +0% | yes |
| 8 | 2 slices of pizza and a coke | 710 | 570 | −20% | yes (barely) |
| 9 | chicken biryani ek plate | 550 | 665 | +21% | yes (barely) |
| 10 | dinner mein pav bhaji khayi | 420 | 0 | −100% | no |

Score: **9 / 10** (simulated brain).

What failed and why:
- **This score flatters the rules.** I wrote the food table and these cases, so most foods are ones the table knows.
  On real people's sentences it will miss far more. Treat 9/10 as "the plumbing works", not "it's accurate".
- #10: pav bhaji is not in the table, so nothing was found (0 kcal). The app says "I didn't catch any food" instead of logging 0.
- #8: "coke" is not in the table; pizza alone was counted. A silent miss: the user isn't told a drink was skipped.
- #9: "chicken" and "biryani" were counted as two foods (chicken breast + biryani). Double counting.
- The LLM brain should fix #8–#10. Its run is **pending**: 10 short calls (well under a cent; I will check the model price first) and it needs your OK and key.

## LLM brain: not run yet (paid)

## Photo brain: which vision model (2026-12-27, real paid calls, measured)

12 public food photos (Wikipedia lead images, listed in `backend/eval/photos.json`), one right answer each. Four are
look-alike traps: sambar (vs dal), upma and pongal (vs rice/each other), a thali with six foods. **They are clean,
well-lit photos, not real home meals, so these scores are kinder than real use.** Run:
`cd backend && PYTHONPATH=. uv run python eval/run_photo_eval.py <model> …`

- **hit**: the right food is in the model's list. **safe**: hit, or the voice would ask "is it X or Y?" with the
  right food as an option. **time**: whole call, measured from here (India → OpenRouter). **cost**: OpenRouter's own figure.

| Model (OpenRouter) | Hit | Safe | Median time | Cost / photo |
|---|---|---|---|---|
| **openai/gpt-6-luna** (chosen) | **11/12** | 11/12 | 2.4 s | $0.00020 |
| deepseek/deepseek-v4.1-flash | 11/12 | 11/12 | 1.6 s | $0.00017 |
| qwen/qwen3.7-flash | 10/12 | 11/12 | 2.6 s | $0.00006 |
| google/gemma-4-26b-a4b-it | 9/12 | 10/12 | 1.1 s | $0.00006 |
| openai/gpt-4.1-nano | 7/12 | 7/12 | 1.9 s | $0.00023 |
| mistralai/mistral-5-nano | 1/12 | 1/12 | 4.4 s | $0.00001 (runs out of tokens: broken here) |

Why gpt-6-luna: ties for most accurate, the user prefers OpenAI; ~$0.20 per 1,000 photos. DeepSeek is equally
accurate and 0.8 s faster: one setting (`VISION_MODEL`) to switch.

What the runs taught (each became a fix):
1. First run scored 0–4/12: "thinking" models spent the whole 600-token budget thinking and returned nothing.
   Fix: `reasoning: {enabled: false}` (also faster), and retry without it if a model refuses it (error 400).
2. Gemma wrote "Roti (piece)", copying the unit from our food table, so it didn't match. Fix: strip "(…)" from names.
3. Every model called ven pongal "upma". Fix: pongal added to the look-alike list, so the voice asks when unsure.
   gpt-6-luna was very sure (≥ 0.9) about "upma", so it still wasn't asked: models are overconfident, and a
   correct-sounding wrong answer is the case the voice question can't catch.
4. Portion size was not scored (no ground truth in public photos). Needs real meals weighed on a kitchen scale.

Total spent on these runs: under $0.01. Results: `backend/eval/results_photo_run2.json`, `results_photo_run3.json`.

## Talking brain: LLM understands and decides (2026-12-27, real paid calls, measured)

`openai/gpt-6-luna` runs every turn (app/brain.py); the server checks its numbers and saves. 12 scripted talks
through the real API, text turns (no speech), in Hinglish, English, Devanagari input and Telugu, with traps: a
correction, silence, an off-topic question, a meal switch, brunch. Run: `cd backend && PYTHONPATH=. uv run python
eval/run_talk_eval.py`. A talk passes only if the right foods are logged, it ends when told, and the script is right.

| Run | Passed | Median turn (LLM only) | What it found → fix |
|---|---|---|---|
| 1 | 9/11 | 0.9 s | correction couldn't change a logged food → `unlog`; it logged rice while asking "how much rice?" → never log while asking; "1,310 left" should be 1,730 (meal subtracted twice) |
| 2 | 10/11 | 1.0 s | still wrong sums (said 1,150 left, right is 1,650) → the server fills `{MEAL}`/`{LEFT}`; "Rajma bowl" missed the food table (400 kcal instead of 210) → strip units; dal logged twice → server refuses repeats |
| 3 | **12/12** | 1.0 s | English talks closed in Hinglish (copied the prompt's example) → per-language example; one per-turn total said 360 for 420 → server fills `{ADDED}` too |

### Same 12 talks on `anthropic/claude-haiku-5.5` (the model the app uses now)

| Run | Passed | Median turn | What it found → fix |
|---|---|---|---|
| 1 | 10/12 | 1.2 s | English talks answered in Hinglish → stricter English rule; a correction said "changed" but saved nothing (it re-sent "Rice 2" and the no-repeats check dropped it) → same food + new amount = a correction, done by the server; silence never ended |
| 2 | 11/12 | 1.1 s | after "that's all" it asked "anything else?" → worked example in the prompt |
| 3 | 10/12 | 1.2 s | some turns fell back to the rules: Haiku replied in **plain text, not JSON** 3 times out of 4 once the history had plain-text replies → past replies are sent back as JSON |
| 4 | **11/12** | 1.0 s | 0 plain-text replies after the fix. Still fails: the correction talk (it asked "how much rice and rajma?", then lost rajma) |

Haiku vs gpt-6-luna on this test: 11/12 vs 12/12, both about 1 s a turn. The weak spot is corrections in a talk
where it asked an amount first; the edit screen (tap a meal on Today) is the backup. Runs vary by ±1 talk.

Lesson: never let the LLM do arithmetic you show the user. It decides *what* happened; the server computes numbers.
Cost: about a cent per run of 12 talks. Not measured yet: real speech (hearing errors), and real users.
