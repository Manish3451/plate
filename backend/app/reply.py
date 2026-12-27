"""The one line the app says back after logging. Short, because it is spoken aloud."""

from __future__ import annotations

from typing import Any


def reply_line(parsed: dict[str, Any], kcal_left: int) -> str:
    if not parsed["items"]:
        return "Sorry, I didn't catch any food. Could you say it again, or type it?"
    left = f"You have {kcal_left:,} left today." if kcal_left >= 0 else f"You're {-kcal_left:,} over today."
    return f"Logged. {parsed['kcal']:,} kcal, {parsed['protein_g']:g} g protein. {left}"
