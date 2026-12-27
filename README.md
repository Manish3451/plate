# Plate

**Say what you ate. Plate logs it against your goal.**

Plate is a voice-first food log for Android. You talk to it in Hinglish, English or Telugu, or show it a photo of
your plate, and it keeps track of your calories and protein. It reminds you at your own meal times and installs from
a link: no Play Store, no account.

**Try it:** https://manishmandal192--plate.us-east.modal.run
On Android Chrome, open the link, then menu › *Add to Home screen*.

```
Plate:  "Namaste! Aaj lunch mein kya khaya?"
You:    "do roti aur dal"
Plate:  "Theek hai, 2 roti aur dal add kar diya, 420 calories. Aur kuch?"
You:    "bas"
Plate:  "Lunch mein 420 calories. Aaj 1,730 baaki hain."
```
<sub>Replies copied from a real talk-eval run (Claude Haiku 5.5, run 4); the opening line is shortened.</sub>

## Features

- **Talk, don't type.** A real back-and-forth: Plate asks a follow-up only when it matters ("how much rice?"),
  takes corrections ("it was two bowls") and ends when you say you're done.
- **Plate speaks first.** Open the app and it greets you with two choices: tell it what you ate, or say "photo".
- **Photo logging with voice.** The camera shows a ring to fit the plate in. That ring is also the ruler for
  portion size. While you aim, you can talk: "it's pongal, two bowls", then "click" takes the photo hands-free.
  If something looks like something else (sambar or dal? upma or pongal?), Plate asks instead of guessing.
  Photos are looked at once and never stored.
- **Knows which meal it is.** The clock and today's log guess the meal. At in-between times it asks "Is this your
  brunch or lunch?", so brunch and intermittent fasting work too.
- **Fix anything.** Say "reset my breakfast", or tap a meal on the Today screen to change amounts or remove items.
- **Reminders at your times.** Push notifications at the breakfast, lunch and dinner times you set, skipped if that
  meal is already logged. Tapping one opens Plate already talking.
- **Your language first.** Setup starts by picking a language. Hinglish and English use Earshot's voice; Telugu
  uses the phone's own Google speech for now.

## How it works

```
Phone (PWA)                                  Server (FastAPI on Modal)
───────────                                  ─────────────────────────
mic ─► voice loop (frontend/src/earshot) ──► /api/talk/…  ──► speech-to-text (Earshot GPU)
                                                  │
                                                  ▼
                                       LLM brain: Claude Haiku 5.5    decides what to say,
                                       (backend/app/brain.py)         what to log, when to end
                                                  │
                                                  ▼
                                       the server checks and saves:   prices known foods, does
                                       (backend/app/main.py)          all the sums, refuses repeats
                                                  │
speaker ◄──────────────────────────────── reply + voice ◄── text-to-speech (Earshot GPU)

camera ─► photo + what you said ─► vision model (gpt-6-luna) ─► the brain asks only what's unclear
```

One rule runs through the design: **the LLM decides, the server does the arithmetic.** In early tests the model got
totals wrong (it said "1,310 left" when the truth was 1,730), so now it writes placeholders like `{LEFT}` and the
server fills in the real numbers. If the LLM fails, fixed rules answer that turn, so a talk never breaks.

`frontend/src/earshot/` imports nothing from Plate: it is the first draft of a reusable voice SDK.

## Measured results

From real runs, recorded in [EVAL.md](EVAL.md).

| What | Result |
|---|---|
| Talk eval: 12 scripted talks (Hinglish, English, Devanagari input, Telugu, a correction, silence, a meal switch, brunch) | **11/12** with Claude Haiku 5.5, about 1 s per turn (LLM only) |
| Same 12 talks with `openai/gpt-6-luna` | 12/12, about 1 s per turn |
| Photo eval: 12 public food photos, 6 low-cost vision models | `gpt-6-luna`: 11/12 foods right, 2.4 s, about $0.0002 a photo |
| One live voice turn (speech GPU awake) | about 2 to 4 s |
| First request after the speech GPU sleeps (10 min idle) | over 60 s |

## Tech stack

- **Frontend:** React 19, Vite, Tailwind 4, TypeScript; an installable PWA with a service worker and Web Push.
- **Backend:** Python, FastAPI, SQLite, uv; 122 tests with pytest.
- **AI:** Claude Haiku 5.5 (talking and deciding) and `openai/gpt-6-luna` (photos), both through OpenRouter.
- **Voice:** the Earshot speech service on a Modal GPU (Maya Transcribe hears, Maya 2 speaks).
- **Hosting:** Modal: the web app, plus a reminder job every 5 minutes.

## Project layout

```
backend/app/brain.py       the LLM brain: prompt, situations, reading its JSON decision
backend/app/main.py        the API: talks, photos, meals, edit/reset, reminders
backend/app/talk.py        talk sessions + the rule-based fallback
backend/app/photo.py       vision model, look-alike foods, follow-up questions
backend/app/parser.py      meal guessing from the clock and today's log
backend/app/foods.py       33 common Indian foods with calories and protein per serving
backend/app/languages.py   every language's lines and voice settings
backend/eval/              talk and photo evals (real, paid API calls)
frontend/src/earshot/      voice loop: mic, silence detection, playback (no Plate code)
frontend/src/screens/      Goal, Times, Today, Talk, Camera, Edit meal
modal_app.py               deployment
```

## Run it locally

You need [uv](https://docs.astral.sh/uv/) and Node.js.

```bash
cd frontend && npm install && npm run build            # the build goes to backend/static
cd ../backend && cp ../.env.example .env                # then fill it in (see below)
PYTHONPATH=. uv run python scripts/make_vapid_keys.py   # keys for push reminders
uv run uvicorn app.main:app --port 8010                 # open http://localhost:8010
uv run pytest                                           # run the tests
```

With an empty `.env` it still runs, on free fallbacks: a rule-based brain, the phone's speech recognition, and a voice
that asks "what's on your plate?" instead of reading photos. To use the LLM brain, set `LLM_API_KEY` (an OpenRouter
key: set a credit limit on it), `PLATE_BRAIN=llm`, and optionally `PLATE_VISION=llm`.

## Deploy

```bash
cd frontend && npm run build && cd .. && modal deploy modal_app.py
```

Secrets live in the Modal secret `plate-app`; data lives in the Modal volume `plate-data`.

**Logs.** Each talk turn writes one `transcript` line (what speech recognition heard, and Plate's answer) and one
`timing` line (seconds spent in speech-to-text, the LLM and the voice):

```bash
modal app logs plate | grep transcript    # the last 100 log lines; add -f to watch live
modal app logs plate | grep timing
```

Transcripts are what people said about their meals, so they stay in the server logs only and are never committed.

## Known limits

- **No login yet.** Each phone gets a random id, so clearing the browser's data loses your log.
- **Real-phone testing is thin.** Reminders, Telugu listening, and the camera and mic running together still need
  more testing on real Android phones.
- **Telugu lines** have not been checked by a native speaker.
- **Portion size from a photo is rough.** The photo test used clean public photos, not home meals, and did not score
  amounts. The voice question ("about one bowl?") is the main tool.
- **Corrections** are Haiku's weak spot in the talk eval. The edit screen is the backup.
- **A closed web app can't start talking.** The reminder notification is the bridge, and it takes one tap.

## Roadmap

- Telugu speech on Earshot with AI4Bharat's open models (IndicConformer, Indic Parler-TTS)
- Tamil and Kannada
- Login and sync (Supabase)
