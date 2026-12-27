"""Plate on Modal: the app (API + built PWA) and the reminder job. Same pattern as Earshot's modal_app.py.

    phone ──HTTPS──► plate web (CPU, sleeps when idle) ──► earshot-speech (GPU: hear + speak)
                          │  writes /data/plate.db (a Modal Volume)
    every 5 min:   plate reminders (tiny CPU job) ── reads /data/plate.db ──► Web Push ──► 🔔 on the phone

Why a separate job for reminders: if the job called the web app every 5 minutes, the web app would never get
to sleep (it waits 5 minutes before sleeping) and would bill all day. The job reads the saved database instead.

Deploy (from projects/10-plate):
    cd frontend && npm run build && cd ..          # writes backend/static
    ~/.local/bin/modal deploy modal_app.py
Secrets live in the Modal secret "plate-app" (SPEECH_TOKEN, VAPID_PRIVATE_KEY, VAPID_PUBLIC_KEY, CRON_SECRET, LLM_API_KEY for the photo brain),
never in this file.
"""

from __future__ import annotations

from pathlib import Path

import modal

HERE = Path(__file__).parent
SPEECH_URL = "https://manishmandal192--earshot-speech-speech-web.us-east.modal.run"  # Earshot's speech GPU
DB = "/data/plate.db"

app = modal.App("plate")
data = modal.Volume.from_name("plate-data", create_if_missing=True)

image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install("uv")
    .add_local_file(HERE / "backend" / "pyproject.toml", "/app/pyproject.toml", copy=True)
    .add_local_file(HERE / "backend" / "uv.lock", "/app/uv.lock", copy=True)
    .run_commands(
        "cd /app && uv export --frozen --no-dev --no-hashes --no-emit-project -o requirements.txt"
        " && uv pip install --system -r requirements.txt"
    )
    .env(
        {
            "SPEECH_URL": SPEECH_URL,
            "PLATE_DB": DB,
            "PLATE_BRAIN": "llm",
            "PLATE_VISION": "llm",
            "PYTHONUNBUFFERED": "1",
            "VAPID_SUBJECT": "https://manishmandal192--plate.us-east.modal.run",  # no path: the push library refuses one
        }
    )
    .add_local_dir(HERE / "backend" / "app", "/app/app", ignore=["__pycache__"])
    .add_local_dir(HERE / "backend" / "static", "/app/static")
)


@app.function(
    image=image,
    secrets=[modal.Secret.from_name("plate-app")],
    volumes={"/data": data},
    cpu=0.5,
    memory=512,
    scaledown_window=300,  # stays awake 5 minutes after the last request, then sleeps (costs nothing asleep)
    min_containers=0,
    max_containers=1,  # one copy: SQLite and the talks in progress live in it
    timeout=600,
)
@modal.concurrent(max_inputs=20)
@modal.asgi_app(label="plate")
def web():
    import os
    import sys

    sys.path.insert(0, "/app")
    os.chdir("/app")
    from app.main import app as fastapi_app

    # Save the database to the volume after every write, so the reminder job sees new meals at once.
    fastapi_app.state.store.after_write = data.commit
    return fastapi_app


@app.function(
    image=image,
    secrets=[modal.Secret.from_name("plate-app")],
    volumes={"/data": data},
    cpu=0.25,
    memory=256,
    schedule=modal.Cron("*/5 * * * *"),  # 13:30, 13:35, …: must match reminders.WINDOW (5 minutes)
    timeout=120,
)
def reminders():
    import os
    import sys
    from datetime import UTC, datetime

    sys.path.insert(0, "/app")
    os.chdir("/app")
    data.reload()  # the newest saved copy of the database
    if not os.path.exists(DB):
        print("no database yet: nobody has signed up")
        return
    from app.config import get_settings
    from app.jobs import run_reminders
    from app.push import make_sender
    from app.store import Store

    sent = run_reminders(Store(DB), datetime.now(UTC), make_sender(get_settings()))
    print(f"sent {len(sent)} reminders: {[(r.user_id[:6], r.meal) for r in sent]}")
