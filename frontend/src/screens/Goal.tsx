import { useState } from "react";
import { type Goal, api } from "../lib/api";
import { LANGUAGES } from "../lib/settings";
import { InstallCard } from "../components/InstallCard";
import { ErrorLine, PrimaryButton, Screen, Steps } from "../components/ui";

const GOALS: { id: Goal; label: string; hint: string }[] = [
  { id: "lose", label: "Lose weight", hint: "A gentle deficit, high protein" },
  { id: "gain", label: "Build muscle", hint: "A small surplus, more protein" },
  { id: "keep", label: "Stay where I am", hint: "Eat what you burn" },
];

// A preview only, so the number moves as you type. The server (backend/app/targets.py) decides the real one.
function preview(goal: Goal, kg: number): string | null {
  if (!(kg >= 30 && kg <= 250)) return null;
  const kcal = Math.round((kg * 30 * { lose: 0.83, gain: 1.15, keep: 1 }[goal]) / 50) * 50;
  const protein = Math.round((kg * { lose: 1.5, gain: 2, keep: 1.2 }[goal]) / 10) * 10;
  return `${kcal.toLocaleString("en-IN")} kcal · ${protein} g protein`;
}

export function GoalScreen({ onDone }: { onDone: () => void }) {
  const [goal, setGoal] = useState<Goal>("lose");
  const [weight, setWeight] = useState("");
  const [target, setTarget] = useState("");
  const [lang, setLang] = useState("hinglish");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const target_ = preview(goal, Number(weight));

  async function save() {
    setSaving(true);
    setError(null);
    try {
      await api.setGoal(goal, Number(weight), target ? Number(target) : null, lang);
      onDone();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save");
      setSaving(false);
    }
  }

  return (
    <Screen>
      <InstallCard />
      <Steps at={1} />
      <div className="flex flex-col gap-2">
        <p className="m-0 text-[13px] text-muted">Step 1 of 2</p>
        <h1 className="m-0 text-[28px] font-semibold tracking-tight">What's your goal?</h1>
        <p className="m-0 text-[15px] leading-normal text-muted">
          I'll set a daily target from this. You can change it any time.
        </p>
      </div>

      <fieldset className="m-0 flex flex-col gap-2.5 border-0 p-0">
        <legend className="sr-only">Goal</legend>
        {GOALS.map((g) => {
          const on = g.id === goal;
          return (
            <label
              key={g.id}
              className={`flex cursor-pointer items-center gap-3.5 rounded-[14px] bg-card p-4 ${
                on ? "border-[1.5px] border-accent" : "border border-[#e2e0d8]"
              }`}
            >
              <input type="radio" name="goal" checked={on} onChange={() => setGoal(g.id)} className="sr-only" />
              <span
                aria-hidden="true"
                className={`box-border h-5 w-5 shrink-0 rounded-full ${
                  on ? "border-[6px] border-accent" : "border-[1.5px] border-[#c9c6bc]"
                }`}
              />
              <span className="flex flex-col gap-0.5">
                <span className="text-[15px] font-medium">{g.label}</span>
                <span className="text-[13px] text-muted">{g.hint}</span>
              </span>
            </label>
          );
        })}
      </fieldset>

      <div className="flex gap-3">
        {[
          { label: "Weight now (kg)", value: weight, set: setWeight, ph: "72" },
          { label: "Target weight (kg)", value: target, set: setTarget, ph: "Optional" },
        ].map((f) => (
          <label key={f.label} className="flex min-w-0 flex-1 flex-col gap-1.5 text-[13px] text-muted">
            {f.label}
            <input
              inputMode="decimal"
              value={f.value}
              placeholder={f.ph}
              onChange={(e) => f.set(e.target.value.replace(/[^\d.]/g, ""))}
              className="h-12 w-full min-w-0 rounded-xl border border-[#e2e0d8] bg-card px-3.5 text-[15px] text-ink"
            />
          </label>
        ))}
      </div>

      <LanguagePicker value={lang} onChange={setLang} />

      <div className="flex-1" />

      <div className="flex flex-col gap-1 rounded-[14px] bg-tint p-4">
        <span className="text-[13px] text-[#3e4f48]">Your daily target</span>
        <span className="text-xl font-semibold text-accent-dark">{target_ ?? "Enter your weight"}</span>
      </div>
      <ErrorLine text={error} />
      <PrimaryButton onClick={save} disabled={!target_ || saving}>
        {saving ? "Saving…" : "Continue"}
      </PrimaryButton>
    </Screen>
  );
}

/** "Talk to me in: Hinglish | English". Used here and in settings. */
export function LanguagePicker({ value, onChange }: { value: string; onChange: (code: string) => void }) {
  return (
    <fieldset className="m-0 flex items-center justify-between gap-3 border-0 p-0">
      <legend className="float-left text-[13px] text-muted">Talk to me in</legend>
      <div className="flex rounded-full border border-[#e2e0d8] bg-card p-1">
        {LANGUAGES.map((l) => (
          <label
            key={l.code}
            className={`cursor-pointer rounded-full px-4 py-2 text-sm font-medium ${
              value === l.code ? "bg-accent text-white" : "text-ink"
            }`}
          >
            <input
              type="radio"
              name="lang"
              className="sr-only"
              checked={value === l.code}
              onChange={() => onChange(l.code)}
            />
            {l.label}
          </label>
        ))}
      </div>
    </fieldset>
  );
}
