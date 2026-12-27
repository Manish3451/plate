// "Install Plate": turning the website into an app on the home screen (a PWA install), no Play Store.
//
// Chrome on Android decides by itself when a site is installable (manifest + icons + service worker + HTTPS),
// then fires `beforeinstallprompt`. We keep that event and fire it later when the person taps our button,
// which opens Android's real "Install app?" dialog. Browsers without it (iPhone Safari) get written steps.

import { useSyncExternalStore } from "react";

type InstallEvent = Event & { prompt: () => Promise<void>; userChoice: Promise<{ outcome: string }> };

let deferred: InstallEvent | null = null;
let installedNow = false;
const listeners = new Set<() => void>();
const notify = () => listeners.forEach((l) => l());

if (typeof window !== "undefined") {
  // (no window in unit tests)
  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault(); // don't let Chrome show its own mini bar; we show our button instead
    deferred = e as InstallEvent;
    notify();
  });
  window.addEventListener("appinstalled", () => {
    installedNow = true;
    deferred = null;
    notify();
  });
}

/** Already running as the installed app? (opened from the home screen icon) */
function runningInstalled(): boolean {
  return (
    installedNow ||
    matchMedia("(display-mode: standalone)").matches ||
    (navigator as Navigator & { standalone?: boolean }).standalone === true
  );
}

export const isIPhone = typeof navigator !== "undefined" && /iphone|ipad|ipod/i.test(navigator.userAgent);

type Snapshot = { installed: boolean; canPrompt: boolean };
let last: Snapshot = { installed: false, canPrompt: false };
function snapshot(): Snapshot {
  const next = { installed: runningInstalled(), canPrompt: deferred !== null };
  if (next.installed !== last.installed || next.canPrompt !== last.canPrompt) last = next;
  return last;
}

export function useInstall() {
  const state = useSyncExternalStore((l) => {
    listeners.add(l);
    return () => listeners.delete(l);
  }, snapshot);
  return {
    ...state,
    /** Opens Android's install dialog. Returns true if the person said yes. */
    install: async (): Promise<boolean> => {
      if (!deferred) return false;
      await deferred.prompt();
      const { outcome } = await deferred.userChoice;
      deferred = null; // the event can only be used once
      notify();
      return outcome === "accepted";
    },
  };
}
