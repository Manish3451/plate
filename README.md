# Plate

Say what you ate; Plate logs it against your goal. A voice agent that talks back and forth in Hinglish or English,
reminds you at your own meal times, and installs on Android from a link (no Play Store).

**Live:** https://manishmandal192--plate.us-east.modal.run. On Android Chrome: open it, then menu › Add to Home screen.

## What works (tested 2026-12-27)
- Goal (lose / gain / keep) and weight → daily calorie and protein target.
- **Conversation mode:** tap once, or let Plate start by itself at meal time. An LLM (`openai/gpt-6-luna`) runs
  every turn: it understands what you said, asks follow-ups, takes corrections, and decides when to end
  (app/brain.py). The server checks its numbers: foods priced from our table, calorie totals filled in by the server.
  Fixed rules remain only as a fallback. Talk eval: 12/12, ~1 s per turn (EVAL.md). Voice = Earshot's speech GPU.
- **Which meal:** the clock and today's log guess the meal; at in-between times (or a repeat meal) Plate asks
  "Is this your brunch or lunch?". Brunch is a meal (counts as breakfast + lunch for reminders).
- **Languages:** Hinglish and English (Earshot's voice), and Telugu (తెలుగు), heard and spoken by the phone's own
  Google speech, because Earshot's models don't know Telugu yet (tested: `language=Telugu` → error 500). Telugu lines
  are drafted, not yet checked by a native speaker. Tamil, Kannada: next (one entry each in `backend/app/languages.py`).
- **Agent mode:** a reminder notification opens Plate and it starts talking without a tap; if the app is open at
  your meal time it speaks up by itself (once per meal per day; can be switched off in Settings).
- **Plate speaks first:** opening the app, it greets you and offers both ways: "tell me what you ate, or say
  photo and I'll open the camera" (once per visit; the "Plate starts the talk" switch turns it off).
- **Photo logging:** a camera with a ring to fit the plate in (the plate is the ruler for size). The voice then asks
  only what the photo can't settle: "Is this sambar or dal?", "How much rice? About 1 bowl?" (at most 3 questions),
  then logs it. Known look-alikes (sambar/dal, rice/upma, roti/paratha, chole/rajma…) are asked about even when the
  model sounds sure. The photo is looked at once and never stored. Vision model: `openai/gpt-6-luna` via OpenRouter,
  picked by a measured test of 6 cheap models (11/12 foods right, 2.4 s, $0.0002 a photo; see EVAL.md). Without a
  key (`PLATE_VISION=off`) the voice asks "What's on your plate?" instead.
- **Reminders:** Web Push at your breakfast / lunch / dinner times, skipped if that meal is already logged.
- Fallbacks: hold-to-talk with the phone's own speech recognition when Earshot is off; typing always works.

Measured on the live app (real Earshot GPU, warm): one conversation turn ≈ 2–4 s. First request after the GPU
sleeps (10 min idle): over 60 s. Calorie numbers come from the simple offline brain (33 foods): see EVAL.md.

## How it fits together
```
frontend/src/earshot/   voice loop: mic → silence detection → WAV → app's server → play reply → repeat
                         (imports nothing from Plate: the draft of an Earshot SDK)
frontend/src/screens/   Goal, Times/Settings, Today (ring), Talk, Logged
backend/app/talk.py     the conversation rules;  languages.py  every language's lines and voice
backend/app/parser.py   "2 roti aur dal" → items + calories (simulated brain, or LLM brain with a key)
backend/app/reminders.py who is due right now (time zones, on/off, already logged)
modal_app.py            web app (sleeps when idle) + reminder job every 5 minutes
```

## Run locally
```
cd frontend && npm install && npm run build
cd ../backend && cp ../.env.example .env   # fill in; make VAPID keys: PYTHONPATH=. uv run python scripts/make_vapid_keys.py
uv run uvicorn app.main:app --port 8010    # open http://localhost:8010
uv run pytest                              # 110 tests
```

## Deploy
`cd frontend && npm run build && cd .. && ~/.local/bin/modal deploy modal_app.py`. Secrets are in the Modal secret
`plate-app`. Data: SQLite on the Modal volume `plate-data` (Supabase later).

## Known limits
- A closed web app can't start talking by itself: the reminder notification is the bridge (one tap on it).
- No login yet: each phone gets a random id. Clearing the browser's data loses your log.
- The simple brain only knows common foods; the LLM brain (paid) is built but not switched on.
- Reminders on a real phone are not yet tested end to end (needs your phone + "Allow reminders").
- The vision test used 12 clean public photos, not real home meals, and did not score portion size. Portion size
  from one photo is rough even in research systems: the voice question is the main tool, not an extra.
- Telugu listening could not be tested in an automated browser (no Google speech there): test it on a phone.
