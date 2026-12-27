// Small shared pieces, so every screen looks the same.
import type { ReactNode } from "react";

export function Screen({ children }: { children: ReactNode }) {
  return (
    <main className="mx-auto flex min-h-dvh max-w-md flex-col gap-5 px-6 pt-12 pb-7 font-sans">{children}</main>
  );
}

export function PrimaryButton(props: { children: ReactNode; onClick?: () => void; disabled?: boolean }) {
  return (
    <button
      type="button"
      onClick={props.onClick}
      disabled={props.disabled}
      className="h-[52px] w-full rounded-full bg-accent text-[15px] font-semibold text-white disabled:opacity-50"
    >
      {props.children}
    </button>
  );
}

export function SecondaryButton(props: { children: ReactNode; onClick?: () => void }) {
  return (
    <button
      type="button"
      onClick={props.onClick}
      className="h-[52px] w-full rounded-full border border-[#d6d3ca] bg-card text-[15px] font-semibold"
    >
      {props.children}
    </button>
  );
}

export function Steps({ at }: { at: 1 | 2 | 3 }) {
  return (
    <div className="flex gap-1.5" aria-label={`Step ${at} of 3`}>
      {[1, 2, 3].map((n) => (
        <div key={n} className={`h-[3px] flex-1 rounded ${n <= at ? "bg-accent" : "bg-[#e2e0d8]"}`} />
      ))}
    </div>
  );
}

export function Card({ children }: { children: ReactNode }) {
  return <div className="flex flex-col rounded-2xl border border-line bg-card">{children}</div>;
}

export function ErrorLine({ text }: { text: string | null }) {
  if (!text) return null;
  return (
    <p role="alert" className="m-0 text-[13px] text-[#8a4b2a]">
      {text}
    </p>
  );
}
