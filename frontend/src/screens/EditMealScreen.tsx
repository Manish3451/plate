// Edit one meal of today: change amounts, remove a food, or reset the whole meal.
// Every change is saved right away (no Save button to forget); calories update from the server.

import { useState } from "react";
import { type Item, type Meal, type Today, api } from "../lib/api";
import { amount } from "../lib/format";
import { Card, ErrorLine, PrimaryButton, Screen } from "../components/ui";

const TITLES: Record<string, string> = {
  breakfast: "Breakfast",
  brunch: "Brunch",
  lunch: "Lunch",
  dinner: "Dinner",
  snack: "Snacks",
};

function Stepper(props: { label: string; onClick: () => void; disabled?: boolean; children: string }) {
  return (
    <button
      type="button"
      aria-label={props.label}
      onClick={props.onClick}
      disabled={props.disabled}
      className="flex h-9 w-9 items-center justify-center rounded-full border border-[#e2e0d8] bg-card text-lg leading-none disabled:opacity-40"
    >
      {props.children}
    </button>
  );
}

export function EditMealScreen(props: { meal: string; today: Today; onDone: (today: Today) => void }) {
  const [today, setToday] = useState(props.today);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmReset, setConfirmReset] = useState(false);
  const entries = today.meals.filter((m) => m.meal === props.meal);
  const title = TITLES[props.meal] ?? props.meal;
  const kcal = entries.reduce((s, m) => s + m.kcal, 0);

  async function save(run: () => Promise<Today>) {
    setBusy(true);
    setError(null);
    try {
      const t = await run();
      setToday(t);
      if (!t.meals.some((m) => m.meal === props.meal)) props.onDone(t); // nothing left to edit
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't save. Try again.");
    } finally {
      setBusy(false);
    }
  }

  // New amounts for one entry: `change` maps each food to its new qty (0 = remove).
  function update(entry: Meal, food: Item, qty: number) {
    const items = entry.items
      .map((i) => ({ name: i.name, qty: i.name === food.name ? qty : i.qty }))
      .filter((i) => i.qty > 0);
    return save(() => api.editMeal(entry.id, items));
  }

  return (
    <Screen>
      <div className="flex items-center justify-between">
        <div className="flex flex-col gap-1">
          <p className="m-0 text-[13px] text-muted">{kcal.toLocaleString("en-IN")} kcal</p>
          <h1 className="m-0 text-[28px] font-semibold tracking-tight">{title}</h1>
        </div>
        <button
          type="button"
          onClick={() => props.onDone(today)}
          className="h-11 rounded-full border border-[#d6d3ca] bg-card px-5 text-[15px] font-semibold"
        >
          Done
        </button>
      </div>

      <Card>
        {entries.flatMap((entry) =>
          entry.items.map((food) => {
            const step = food.qty <= 1 ? 0.5 : 1;
            return (
              <div key={`${entry.id}-${food.name}`} className="flex items-center gap-3 border-b border-[#f0eee7] px-4 py-3 last:border-b-0">
                <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                  <span className="text-[15px] font-medium">{food.name}</span>
                  <span className="text-[13px] text-muted">
                    {amount(food.qty, food.unit)} · {Math.round(food.kcal)} kcal
                  </span>
                </div>
                <Stepper label={`Less ${food.name}`} disabled={busy || food.qty <= 0.5} onClick={() => update(entry, food, food.qty - step)}>
                  −
                </Stepper>
                <Stepper label={`More ${food.name}`} disabled={busy || food.qty >= 20} onClick={() => update(entry, food, food.qty + step)}>
                  +
                </Stepper>
                <button
                  type="button"
                  aria-label={`Remove ${food.name}`}
                  disabled={busy}
                  onClick={() => update(entry, food, 0)}
                  className="h-9 px-2 text-[13px] font-medium text-[#8a4b2a] disabled:opacity-40"
                >
                  Remove
                </button>
              </div>
            );
          }),
        )}
      </Card>

      <ErrorLine text={error} />
      <div className="flex-1" />

      {confirmReset ? (
        <div className="flex flex-col gap-2.5">
          <p className="m-0 text-center text-[15px]">
            Remove everything from {title.toLowerCase()}? {kcal.toLocaleString("en-IN")} kcal go back to your day.
          </p>
          <PrimaryButton disabled={busy} onClick={() => save(() => api.clearMeal(props.meal))}>
            Reset {title.toLowerCase()}
          </PrimaryButton>
          <button type="button" onClick={() => setConfirmReset(false)} className="h-10 text-[15px] text-accent">
            Keep it
          </button>
        </div>
      ) : (
        <button
          type="button"
          onClick={() => setConfirmReset(true)}
          className="h-[52px] w-full rounded-full border border-[#d6d3ca] bg-card text-[15px] font-semibold text-[#8a4b2a]"
        >
          Reset {title.toLowerCase()}
        </button>
      )}
    </Screen>
  );
}
