import { useState } from "react";
import { isIPhone, useInstall } from "../lib/install";

/** "Install Plate": a card (setup, settings) or a small pill (Today's header). Hidden once installed. */
export function InstallCard({ dismissible = true, pill = false }: { dismissible?: boolean; pill?: boolean }) {
  const { installed, canPrompt, install } = useInstall();
  const [steps, setSteps] = useState(false);
  const [hidden, setHidden] = useState(dismissible && localStorage.getItem("plate-install-hidden") === "1");

  if (installed || hidden) return null;

  async function onInstall() {
    if (canPrompt) {
      await install();
    } else {
      setSteps((s) => !s); // no install dialog in this browser: show the manual steps
    }
  }

  const stepsText = isIPhone
    ? "In Safari, tap the Share button, then Add to Home Screen."
    : "In Chrome, tap the ⋮ menu at the top right, then Install app (or Add to Home screen).";

  if (pill) {
    return (
      <div className="relative">
        <button
          type="button"
          onClick={onInstall}
          className="flex h-11 items-center gap-1.5 rounded-full border border-[#e2e0d8] bg-card px-4 text-sm font-semibold text-accent"
        >
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M12 4v11M7.5 10.5 12 15l4.5-4.5M5 20h14" />
          </svg>
          Install
        </button>
        {steps && (
          <p className="absolute top-12 right-0 z-10 m-0 w-64 rounded-xl border border-line bg-card p-3 text-[13px] leading-normal text-muted shadow-[0_6px_20px_rgba(26,26,23,0.08)]">
            {stepsText}
          </p>
        )}
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-2 rounded-2xl border border-line bg-card px-4 py-3">
      <div className="flex items-center gap-3">
        <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#2f5d50" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="shrink-0">
          <rect x="6" y="2.5" width="12" height="19" rx="2.5" />
          <path d="M12 7.5v7M9 11.5l3 3 3-3M10.5 18.5h3" />
        </svg>
        <span className="flex min-w-0 flex-1 flex-col">
          <span className="text-[15px] font-medium">Install Plate</span>
          <span className="text-[13px] text-muted">Works like an app. No Play Store needed.</span>
        </span>
        <button
          type="button"
          onClick={onInstall}
          className="h-10 shrink-0 rounded-full bg-accent px-4 text-sm font-semibold text-white"
        >
          Install
        </button>
        {dismissible && (
          <button
            type="button"
            aria-label="Hide"
            onClick={() => {
              localStorage.setItem("plate-install-hidden", "1");
              setHidden(true);
            }}
            className="flex h-10 w-8 shrink-0 items-center justify-center text-muted"
          >
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
              <path d="M6 6l12 12M18 6L6 18" />
            </svg>
          </button>
        )}
      </div>
      {steps && (
        <p className="m-0 text-[13px] leading-normal text-muted">
          {stepsText}
        </p>
      )}
    </div>
  );
}
