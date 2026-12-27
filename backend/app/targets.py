"""Goal → daily calorie and protein targets. Plain arithmetic, no AI.

A rough rule of thumb (it only needs weight, so onboarding stays one screen):
    maintenance ≈ 30 kcal per kg of body weight
    lose  = 83% of maintenance (a gentle deficit, about 350–450 kcal for most people)
    gain  = 115% of maintenance
Protein per kg: lose 1.5 g (keeps muscle while dieting), gain 2.0 g, keep 1.2 g.

Example (72 kg, lose):  72 × 30 = 2,160  → × 0.83 = 1,793 → rounded 1,800 kcal;  72 × 1.5 = 108 → 110 g protein.
Later, with height, age and sex, the Mifflin-St Jeor formula would be more accurate.
"""

from __future__ import annotations

from typing import Literal

Goal = Literal["lose", "gain", "keep"]

KCAL_PER_KG = 30
KCAL_FACTOR = {"lose": 0.83, "gain": 1.15, "keep": 1.0}
PROTEIN_PER_KG = {"lose": 1.5, "gain": 2.0, "keep": 1.2}


def round_to(x: float, step: int) -> int:
    return int(round(x / step) * step)


def daily_targets(goal: Goal, weight_kg: float) -> dict[str, int]:
    if not 30 <= weight_kg <= 250:
        raise ValueError("weight must be between 30 and 250 kg")
    kcal = weight_kg * KCAL_PER_KG * KCAL_FACTOR[goal]
    protein = weight_kg * PROTEIN_PER_KG[goal]
    return {"kcal": round_to(kcal, 50), "protein_g": round_to(protein, 10)}
