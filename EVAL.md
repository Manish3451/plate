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
