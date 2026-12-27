"""Talking to Earshot's speech service (the GPU on Modal): hear = audio → text, speak = text → audio.

Same two endpoints Earshot itself uses (projects/05-earshot/speech/speech/server.py):
    POST {SPEECH_URL}/stt?style=mixed&language=Hindi   body: the audio file     → {"text": "...", "ms": 412}
    POST {SPEECH_URL}/tts   {"text": "...", "language": "English"}              → raw 16-bit audio (audio/L16)
Every request carries the header x-speech-token, or the service refuses it.

The GPU sleeps when idle, so the first request after a quiet spell waits for it to wake (a cold start).
"""

from __future__ import annotations

import io
import wave
from typing import Any

import httpx

from app.config import Settings


def pcm_to_wav(pcm: bytes, rate: int) -> bytes:
    """Raw 16-bit mono samples → a WAV file a browser <audio> tag can play."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


class SpeechUnavailable(Exception):
    pass


class Speech:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        token = settings.speech_token.get_secret_value() if settings.speech_token else ""
        self.url = settings.speech_url.rstrip("/")
        self.http = httpx.AsyncClient(
            timeout=150.0,  # a cold start of the GPU took over 60 s (2026-12-27); warm calls take 1-2 s
            transport=transport,
            headers={"x-speech-token": token} if token else {},
        )

    @property
    def configured(self) -> bool:
        return bool(self.url)

    async def hear(self, audio: bytes, language: str = "Hindi") -> dict[str, Any]:
        if not self.configured:
            raise SpeechUnavailable("SPEECH_URL is not set")
        # "Hindi" + style "mixed" keeps English food words in Latin letters: "2 roti aur dal" (Hinglish)
        r = await self.http.post(f"{self.url}/stt", params={"style": "mixed", "language": language}, content=audio)
        r.raise_for_status()
        return r.json()

    async def speak(self, text: str, language: str = "hinglish", voice: str | None = "Nivedita") -> bytes:
        """Default: Maya's Hindi voice Nivedita, reading Roman Hinglish ("Theek hai, 2 roti aur dal")."""
        if not self.configured:
            raise SpeechUnavailable("SPEECH_URL is not set")
        body = {"text": text, "language": language} | ({"voice": voice} if voice else {})
        r = await self.http.post(f"{self.url}/tts", json=body)
        r.raise_for_status()
        rate = int(r.headers.get("x-sample-rate", "24000"))
        return pcm_to_wav(r.content, rate)
