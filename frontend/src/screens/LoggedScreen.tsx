import type { Logged } from "../lib/api";
import { amount } from "../lib/format";
import { Card, PrimaryButton, Screen, SecondaryButton } from "../components/ui";

export function LoggedScreen(props: { result: Logged; onBack: () => void; onFix: () => void }) {
  const { result } = props;
  const p = result.parsed;
  const found = p.items.length > 0;
  const mealName = p.meal[0]?.toUpperCase() + p.meal.slice(1);

  return (
    <Screen>
      <div className="flex items-center gap-3">
        <button
          type="button"
          aria-label="Back to today"
          onClick={props.onBack}
          className="flex h-11 w-11 items-center justify-center rounded-full border border-[#e2e0d8] bg-card"
        >
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#1a1a17" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M15 5l-7 7 7 7" />
          </svg>
        </button>
        <h1 className="m-0 text-[22px] font-semibold tracking-tight">{found ? mealName : "Not logged"}</h1>
      </div>

      <div className="flex max-w-[290px] flex-col gap-1.5 self-end">
        <span className="self-end text-xs text-muted">You said</span>
        <p className="m-0 rounded-[18px_18px_4px_18px] bg-accent px-4 py-3 text-[15px] leading-snug text-white">
          {result.heard}
        </p>
      </div>

      {found && (
        <Card>
          {p.items.map((it) => (
            <div key={it.name} className="flex items-center gap-3 border-b border-[#f0eee7] px-4 py-3.5">
              <div className="flex flex-1 flex-col gap-0.5">
                <span className="text-[15px] font-medium">{it.name}</span>
                <span className="text-[13px] text-muted">
                  {amount(it.qty, it.unit)}
                </span>
              </div>
              <div className="flex flex-col items-end gap-0.5">
                <span className="text-sm font-medium">{it.kcal} kcal</span>
                <span className="text-xs text-muted">{it.protein_g} g protein</span>
              </div>
            </div>
          ))}
          <div className="flex justify-between px-4 py-3.5 text-[15px] font-semibold">
            <span>Total</span>
            <span>
              {p.kcal} kcal · {p.protein_g} g protein
            </span>
          </div>
        </Card>
      )}

      <div className="flex items-start gap-3 rounded-2xl bg-tint px-4 py-3.5">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#1f4238" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="mt-px shrink-0">
          <path d="M4 10v4h3l5 4V6L7 10H4z" />
          <path d="M16 9a4 4 0 0 1 0 6M18.5 6.5a7.5 7.5 0 0 1 0 11" />
        </svg>
        <p className="m-0 text-[15px] leading-snug text-accent-dark">{result.say}</p>
      </div>

      <p className="m-0 text-xs leading-normal text-muted">
        These are estimates and can be off by about 20%.
        {p.brain === "simulated" && " Worked out by the simple offline brain, which only knows common foods."}
      </p>

      <div className="flex-1" />
      <div className="flex gap-3">
        <SecondaryButton onClick={props.onFix}>{found ? "Fix it" : "Try again"}</SecondaryButton>
        {found && <PrimaryButton onClick={props.onBack}>Looks right</PrimaryButton>}
      </div>
    </Screen>
  );
}
