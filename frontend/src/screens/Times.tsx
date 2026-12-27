import { useState } from "react";
import { type MealName, type Times, api } from "../lib/api";
import { enableReminders, type PushResult } from "../lib/push";
import { autoTalkOn, setAutoTalk } from "../lib/settings";
import { ErrorLine, PrimaryButton, SecondaryButton, Screen, Steps } from "../components/ui";
import { LanguagePicker } from "./Goal";
import { InstallCard } from "../components/InstallCard";

const MEALS: { id: MealName; name: string }[] = [
  { id: "breakfast", name: "Breakfast" },
  { id: "lunch", name: "Lunch" },
  { id: "dinner", name: "Dinner" },
];

const PUSH_MESSAGES: Record<Exclude<PushResult, "on">, string> = {
  denied: "Notifications are blocked. Allow them in your phone's settings for Plate.",
  unsupported: "This browser can't show reminders. Install Plate from Chrome: menu › Add to Home screen.",
  "server-off": "Reminders aren't set up on the server yet (no VAPID keys). Your times are saved.",
};

/** Used twice: as step 2 of setup, and later from the settings button on Today. */
export function TimesScreen(props: {
  mode: "setup" | "settings";
  initial: Times;
  lang: string;
  vapidKey: string;
  onDone: () => void;
}) {
  const [times, setTimes] = useState<Times>(props.initial);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [lang, setLang] = useState(props.lang);
  const [autoTalk, setAutoTalkState] = useState(autoTalkOn());

  const change = (id: MealName, patch: Partial<Times[MealName]>) =>
    setTimes((t) => ({ ...t, [id]: { ...t[id], ...patch } }));

  async function save(askForPush: boolean) {
    setBusy(true);
    setError(null);
    try {
      await api.setTimes(times);
      if (askForPush && MEALS.some((m) => times[m.id].on)) {
        const result = await enableReminders(props.vapidKey);
        if (result !== "on") {
          setNote(PUSH_MESSAGES[result]);
          setBusy(false);
          return; // stay, so they can read why
        }
      }
      props.onDone();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save");
      setBusy(false);
    }
  }

  async function test() {
    setNote(null);
    try {
      const r = await api.testPush();
      setNote(r.sent ? "Sent. It should appear in a few seconds." : "The push service refused it. Try Allow again.");
    } catch (e) {
      setNote(e instanceof Error ? e.message : "Could not send");
    }
  }

  return (
    <Screen>
      {props.mode === "setup" && <Steps at={3} />}
      <div className="flex flex-col gap-2">
        {props.mode === "setup" && <p className="m-0 text-[13px] text-muted">Step 3 of 3</p>}
        <h1 className="m-0 text-[28px] font-semibold tracking-tight">
          {props.mode === "setup" ? "When do you eat?" : "Settings"}
        </h1>
        <p className="m-0 text-[15px] leading-normal text-muted">
          I'll remind you only at these times, and skip a meal you've already logged.
        </p>
      </div>

      <div className="flex flex-col rounded-2xl border border-line bg-card">
        {MEALS.map((m, i) => {
          const cfg = times[m.id];
          return (
            <div
              key={m.id}
              className={`flex items-center gap-3 px-4 py-3 ${i < MEALS.length - 1 ? "border-b border-[#f0eee7]" : ""}`}
            >
              <span className="flex-1 text-[15px] font-medium">{m.name}</span>
              <label>
                <span className="sr-only">{m.name} time</span>
                <input
                  type="time"
                  step={300}
                  value={cfg.time}
                  onChange={(e) => change(m.id, { time: roundTo5(e.target.value) })}
                  className={`h-10 w-[132px] rounded-[10px] border border-[#e2e0d8] bg-ground px-2.5 text-[15px] ${
                    cfg.on ? "text-ink" : "text-muted"
                  }`}
                />
              </label>
              <Switch on={cfg.on} label={`${m.name} reminder`} onToggle={() => change(m.id, { on: !cfg.on })} />
            </div>
          );
        })}
      </div>

      {props.mode === "settings" && (
        <>
          <div className="flex items-center gap-3 rounded-2xl border border-line bg-card px-4 py-3">
            <span className="flex flex-1 flex-col gap-0.5">
              <span className="text-[15px] font-medium">Plate starts the talk</span>
              <span className="text-[13px] text-muted">At your meal time, while the app is open</span>
            </span>
            <Switch
              on={autoTalk}
              label="Plate starts the talk"
              onToggle={() => {
                setAutoTalk(!autoTalk);
                setAutoTalkState(!autoTalk);
              }}
            />
          </div>
          <InstallCard dismissible={false} />
          <LanguagePicker
            value={lang}
            onChange={(code) => {
              setLang(code);
              api.setLanguage(code).catch(() => setError("Could not change the language"));
            }}
          />
        </>
      )}

      {note && <p className="m-0 rounded-xl bg-tint p-3 text-[13px] leading-normal text-accent-dark">{note}</p>}
      <ErrorLine text={error} />
      <div className="flex-1" />

      {props.mode === "settings" && (
        <SecondaryButton onClick={test}>Send me a test reminder</SecondaryButton>
      )}
      <PrimaryButton onClick={() => save(true)} disabled={busy}>
        {busy ? "Saving…" : props.mode === "setup" ? "Allow reminders" : "Save"}
      </PrimaryButton>
      {props.mode === "setup" && (
        <button type="button" onClick={() => save(false)} className="h-11 text-[13px] text-accent">
          Not now
        </button>
      )}
    </Screen>
  );
}

function Switch(props: { on: boolean; label: string; onToggle: () => void }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={props.on}
      aria-label={props.label}
      onClick={props.onToggle}
      className="flex h-11 w-12 shrink-0 items-center justify-center"
    >
      <span
        className={`box-border flex h-[26px] w-11 items-center rounded-full p-[3px] ${
          props.on ? "justify-end bg-accent" : "justify-start bg-[#d6d3ca]"
        }`}
      >
        <span className="h-5 w-5 rounded-full bg-white" />
      </span>
    </button>
  );
}

// Reminders run every 5 minutes, so times must be on a 5-minute step (13:32 → 13:30).
export function roundTo5(hhmm: string): string {
  const [h = 0, m = 0] = hhmm.split(":").map(Number);
  const total = (h * 60 + Math.round(m / 5) * 5) % (24 * 60);
  return `${String(Math.floor(total / 60)).padStart(2, "0")}:${String(total % 60).padStart(2, "0")}`;
}
