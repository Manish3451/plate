"""Web Push: how the server makes a notification appear on a phone, even when the app is closed.

1. Once: make a VAPID key pair (scripts/make_vapid_keys.py). Private key → .env, public key → the app.
2. The phone taps "Allow reminders": its browser gives a subscription {endpoint, keys} → POST /api/push.
3. At meal time: we encrypt a small message for that subscription, sign it with the private key,
   and POST it to the endpoint (Google's push service for Android Chrome). Google wakes the phone,
   and our service worker (frontend/public/sw.js) shows the notification. Free: no Firebase account needed.
"""

from __future__ import annotations

import base64
import json
import logging

from pywebpush import webpush

from app.config import Settings
from app.reminders import Reminder

log = logging.getLogger("plate.push")


class PushOff(Exception):
    pass


def make_sender(settings: Settings):
    """Returns send(subscription, reminder). Raises PushOff when no keys are set."""
    if not (settings.vapid_private_key and settings.vapid_public_key):
        raise PushOff("VAPID keys are not set: run scripts/make_vapid_keys.py")
    private = settings.vapid_private_key.get_secret_value()

    def send(subscription: dict, r: Reminder) -> bool:
        payload = {"title": r.title, "body": "Tap and just say it.", "url": f"/?talk={r.meal}", "meal": r.meal}
        try:
            webpush(
                subscription_info=subscription,
                data=json.dumps(payload),
                vapid_private_key=private,
                vapid_claims={"sub": settings.vapid_subject},
                ttl=30 * 60,  # if the phone is off, still deliver within 30 min; after that the reminder is stale
            )
            return True
        except Exception as e:  # noqa: BLE001 (WebPushException, or a bad key/subject: one person must not stop the rest)
            log.warning("push failed for %s: %r", r.user_id, e)
            return False

    return send


def new_keys() -> tuple[str, str]:
    """(private, public), both base64url. The public one is what the browser's subscribe() needs."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec

    key = ec.generate_private_key(ec.SECP256R1())
    raw_private = key.private_numbers().private_value.to_bytes(32, "big")
    raw_public = key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )

    def b64(b: bytes) -> str:
        return base64.urlsafe_b64encode(b).rstrip(b"=").decode()

    return b64(raw_private), b64(raw_public)
