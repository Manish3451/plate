"""Settings, read from environment variables or backend/.env (never from code)."""

from __future__ import annotations

from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # The brain that turns "2 roti and dal" into numbers.
    plate_brain: str = "simulated"  # simulated (free, rules) | llm (paid, OpenRouter)
    llm_api_key: SecretStr | None = None
    llm_base_url: str = "https://openrouter.ai/api/v1"
    llm_model: str = "anthropic/claude-haiku-5.5"  # understands what you said and decides the reply (app/brain.py)
    llm_timeout_s: float = 20.0

    # The photo brain. off (free): the voice asks what's on the plate. llm (paid): a vision model guesses first.
    plate_vision: str = "off"
    vision_model: str = "openai/gpt-6-luna"  # eval/run_photo_eval.py, 2026-12-27: 11/12, 2.4 s, $0.0002/photo

    # Earshot's speech service: same URL and token as Earshot uses.
    speech_url: str = ""
    speech_token: SecretStr | None = None

    plate_db: str = "plate.db"

    # Web Push (meal reminders). Make them with scripts/make_vapid_keys.py. The private key stays secret.
    vapid_public_key: str = ""
    vapid_private_key: SecretStr | None = None
    # Who sends the pushes: "https://<domain>" with NO path, or "mailto:<address>". A path ("…/plate") is refused
    # by the push library, and that silently stopped every reminder until 2026-12-27.
    vapid_subject: str = "https://localhost"

    # The reminder job's endpoint is protected by this shared secret (the scheduler sends it).
    cron_secret: SecretStr | None = None

    static_dir: str = "static"  # the built frontend (npm run build writes it)

    @property
    def use_llm(self) -> bool:
        return self.plate_brain == "llm" and self.llm_api_key is not None

    @property
    def use_vision(self) -> bool:
        return self.plate_vision == "llm" and self.llm_api_key is not None


@lru_cache
def get_settings() -> Settings:
    return Settings()
