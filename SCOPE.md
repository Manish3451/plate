# Scope (filled 2026-12-27)

- Problem: food tracking apps make you search menus and type grams. People quit after a few days, and they forget to log meals at all.
- Who it is for: health enthusiasts (lose weight, gain muscle, maintain) who would rather say "2 rotis and dal" than fill a form. English, Hindi and Hinglish.
- The ONE core feature: you speak or type a meal, and it is logged against your goal, with a reminder at each meal time so you don't forget.
- Done means (a check anyone could run):
  1. Open the link on an Android phone and install it ("Add to Home screen"). No Play Store.
  2. First screen asks your goal (lose / gain / maintain, weight, target) and sets a daily calorie + protein target.
  3. Hold the mic, say "breakfast: 2 eggs and toast" (or type it). It shows the items with calories and protein, and today's total vs the target updates.
  4. It speaks a one-line reply back ("Logged. 320 kcal, 18 g protein. 1,480 left today.").
  5. In settings you pick your own breakfast, lunch and dinner times (e.g. 08:30, 13:30, 20:30) and can switch each reminder on or off.
     At exactly those times (in your own time zone) the phone shows "Lunch time, what did you eat?". Tapping it opens the mic.
     No other notifications. If you already logged that meal, the reminder is skipped.
  6. EVAL.md: 10 meals (Indian + Western, Hinglish included) with expected calories, scored within ±25%.
- Out of scope (not this sprint): food photos (v2), charts and history beyond today, Play Store / APK, coaching or meal plans, iPhone testing.
- Day 1 / Day 2 / Day 3 plan:
  - Day 1: backend. Goal → targets (math, no AI). Meal sentence → nutrition JSON (LLM, with a free simulated fallback). Supabase tables. Earshot speech client (hear + speak). Eval of 10 meals.
  - Day 2: PWA. Goal screen, mic button, today's log, install manifest, service worker, web-push reminders. Read every file; break one thing on purpose.
  - Day 3: deploy on Modal (app + reminder cron), install on your phone, README, write-up, LEARN.md.

## How it fits together

```
 Phone (PWA)                     plate-app on Modal (CPU, sleeps)         earshot-speech (GPU, existing)
 ┌──────────────┐  audio  ┌─────────────────────────────┐  audio  ┌────────────────────┐
 │ 🎤 hold mic  │────────▶│ /api/meal/voice             │────────▶│ hear: Maya (STT)   │
 │              │         │   text → LLM → items, kcal  │◀── text │ speak: Kokoro (TTS)│
 │ 🔊 reply     │◀────────│   save to Supabase          │────────▶│                    │
 │ today 1,240/ │  audio  │                             │◀─ audio └────────────────────┘
 │       1,800  │         │ cron every 5 min:           │
 │ 🔔 "Lunch?"  │◀── push─│   whose meal time is now?   │
 └──────────────┘         └─────────────────────────────┘
```

## Decisions and trade-offs
- PWA, not Play Store: free to distribute, same React stack. Wrap with Capacitor later if needed.
- Voice = Earshot's speech service (user's choice, 2026-12-27): good Hindi/Hinglish hearing and a natural voice.
  Cost: it is a GPU billed while awake, and the first request after it sleeps waits for a cold start.
  Fallback: the browser's free speech recognition when the GPU is off or slow, so logging never breaks.
- Reminders = Web Push (free, works on Android Chrome for an installed PWA), only at the 3 meal times each user sets.
  A Modal cron job wakes every 5 minutes and sends a push only to users whose chosen meal time just arrived
  (and who have not logged that meal yet). Times are stored with the user's time zone.
- Paid calls (LLM, GPU) only with the user's OK. Without a key, a simulated parser runs and is labelled as simulated.
