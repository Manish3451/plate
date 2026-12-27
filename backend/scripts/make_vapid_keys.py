"""Make the VAPID key pair for Web Push (free, offline). Prints lines to paste into backend/.env.

PYTHONPATH=. uv run python scripts/make_vapid_keys.py
"""

from app.push import new_keys

private, public = new_keys()
print(f"VAPID_PRIVATE_KEY={private}")
print(f"VAPID_PUBLIC_KEY={public}")
