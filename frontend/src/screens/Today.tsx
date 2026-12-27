import { useEffect, useRef, useState } from "react";
import { type Logged, type MealName, type Today, api } from "../lib/api";
import { type Listener, canRecognize, canRecord, startRecognition, startRecording } from "../lib/voice";
import { qtyShort } from "../lib/format";
import { alreadyAsked, autoTalkOn, markAsked } from "../lib/settings";
import { Ring } from "../components/Ring";
import { InstallCard } from "../components/InstallCard";
import { Card, ErrorLine, Screen } from "../components/ui";

type Phase = "idle" | "listening" | "working";

const ROWS: { id: MealName | "snack" | "brunch"; name: string }[] = [
  { id: "breakfast", name: "Breakfast" },
  { id: "brunch", name: "Brunch" },
  { id: "lunch", name: "Lunch" },
  { id: "snack", name: "Snacks" },
  { id: "dinner", name: "Dinner" },
];

export function TodayScreen(props: {
  today: Today;
  earshotOn: boolean;
  prompt: string | null; // e.g. "lunch" when opened from a reminder
  draft: string; // text to put back in the box after "Fix it"
  onLogged: (r: Logged) => void;
  onSettings: () => void;
  onTalk: (meal: string | null) => void; // conversation mode (only when Earshot's voice is on)
  onPhoto: (meal: string | null) => void; // show Plate the plate
  onEdit: (meal: string) => void; // change amounts, remove a food, reset the meal
}) {
  const { today } = props;
  const [phase, setPhase] = useState<Phase>("idle");
  const [typing, setTyping] = useState(props.draft !== "");
  const [text, setText] = useState(props.draft);
  const [error, setError] = useState<string | null>(null);
  const listener = useRef<Listener | null>(null);
  const held = useRef(false); // is the finger still on the button?
  const [slow, setSlow] = useState(false); // Earshot's GPU was asleep: the first answer can take ~1 minute

  // Agent mode: while the app is open, Plate speaks up by itself at your meal time (once per meal per day),
  // from the reminder time until 90 minutes after, if that meal isn't logged yet.
  const { earshotOn, onTalk } = props;
  useEffect(() => {
    if (!earshotOn || !autoTalkOn()) return;
    const check = () => {
      const now = new Date();
      const minutes = now.getHours() * 60 + now.getMinutes();
      for (const [meal, cfg] of Object.entries(today.times)) {
        if (!cfg.on || alreadyAsked(today.day, meal) || today.meals.some((m) => m.meal === meal)) continue;
        const [h = 0, m = 0] = cfg.time.split(":").map(Number);
        const at = h * 60 + m;
        if (minutes >= at && minutes < at + 90) {
          markAsked(today.day, meal);
          onTalk(meal);
          return;
        }
      }
    };
    check(); // right away (you just opened the app at lunch time)…
    const timer = setInterval(check, 30_000); // …and every 30 s while it stays open
    return () => clearInterval(timer);
  }, [earshotOn, onTalk, today]);

  const voiceWay = props.earshotOn && canRecord ? "earshot" : canRecognize ? "phone" : null;

  // Hold to talk: start on press…
  async function press() {
    if (phase !== "idle") return;
    held.current = true;
    setError(null);
    if (!voiceWay) {
      setTyping(true);
      setError("This browser can't listen. Type it instead.");
      return;
    }
    try {
      const l = voiceWay === "earshot" ? await startRecording() : startRecognition();
      if (!held.current) {
        // let go before the mic was ready (a quick tap): throw this recording away
        await l.stop();
        setError("Hold the button while you talk.");
        return;
      }
      listener.current = l;
      setPhase("listening");
    } catch {
      setError("I need the microphone. Allow it in the browser, or type instead.");
    }
  }

  // …stop and send on release.
  async function release() {
    held.current = false;
    const l = listener.current;
    listener.current = null;
    if (!l) return;
    setPhase("working");
    const timer = setTimeout(() => setSlow(true), 4000);
    try {
      const got = await l.stop();
      if (got.audio) props.onLogged(await api.logVoice(got.audio));
      else if (got.text) props.onLogged(await api.logText(got.text));
      else throw new Error("I didn't hear anything. Hold the button while you talk.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
      setPhase("idle");
    } finally {
      clearTimeout(timer);
      setSlow(false);
    }
  }

  async function sendTyped() {
    if (!text.trim()) return;
    setPhase("working");
    setError(null);
    try {
      props.onLogged(await api.logText(text.trim()));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong");
      setPhase("idle");
    }
  }

  const proteinPct = Math.min(100, (today.eaten.protein_g / today.target.protein_g) * 100);
  const date = new Date(today.day + "T12:00").toLocaleDateString("en-IN", {
    weekday: "long",
    day: "numeric",
    month: "long",
  });

  return (
    <Screen>
      <div className="flex items-center justify-between">
        <div className="flex flex-col gap-1">
          <p className="m-0 text-[13px] text-muted">{date}</p>
          <h1 className="m-0 text-[28px] font-semibold tracking-tight">Today</h1>
        </div>
        <div className="flex items-center gap-2">
        <InstallCard pill />
        <button
          type="button"
          aria-label="Settings"
          onClick={props.onSettings}
          className="flex h-11 w-11 items-center justify-center rounded-full border border-[#e2e0d8] bg-card"
        >
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="#1a1a17" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true">
            <path d="M4 7h10M18 7h2M4 17h4M12 17h8" />
            <circle cx="16" cy="7" r="2" />
            <circle cx="10" cy="17" r="2" />
          </svg>
        </button>
        </div>
      </div>

      <Ring eaten={today.eaten.kcal} target={today.target.kcal} left={today.left_kcal} />

      <div className="flex flex-col gap-2 px-2">
        <div className="flex justify-between text-[13px]">
          <span className="text-muted">Protein</span>
          <span className="font-medium">
            {Math.round(today.eaten.protein_g)} of {today.target.protein_g} g
          </span>
        </div>
        <div className="h-1 rounded bg-line">
          <div className="h-1 rounded bg-accent" style={{ width: `${proteinPct}%` }} />
        </div>
      </div>

      <Card>
        {ROWS.map((row) => {
          const meals = today.meals.filter((m) => m.meal === row.id);
          // snacks and brunch only show once you have some (brunch is for people who skip breakfast)
          if ((row.id === "snack" || row.id === "brunch") && meals.length === 0) return null;
          const kcal = meals.reduce((s, m) => s + m.kcal, 0);
          const what = meals.flatMap((m) => m.items.map((i) => i.name + qtyShort(i.qty)));
          const reminder = row.id !== "snack" && row.id !== "brunch" ? today.times[row.id] : null;
          return (
            <button
              type="button"
              key={row.id}
              disabled={meals.length === 0}
              onClick={() => props.onEdit(row.id)}
              aria-label={meals.length ? `Edit ${row.name.toLowerCase()}` : undefined}
              className="flex w-full items-center gap-3 border-b border-[#f0eee7] px-4 py-3.5 text-left last:border-b-0 disabled:cursor-default"
            >
              <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                <span className="text-[15px] font-medium">{row.name}</span>
                <span className="truncate text-[13px] text-muted">
                  {what.length ? what.join(", ") : reminder?.on ? `Reminder at ${reminder.time}` : "Not logged yet"}
                </span>
              </div>
              {meals.length > 0 && (
                <span className="flex items-center gap-1.5 text-sm font-medium">
                  {kcal.toLocaleString("en-IN")} kcal
                  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#6b6a64" strokeWidth="2" strokeLinecap="round" aria-hidden="true">
                    <path d="m9 6 6 6-6 6" />
                  </svg>
                </span>
              )}
            </button>
          );
        })}
      </Card>

      <div className="flex-1" />
      <ErrorLine text={error} />

      {typing ? (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            sendTyped();
          }}
          className="flex items-center gap-2.5 rounded-full border border-[#e2e0d8] bg-card py-1.5 pr-1.5 pl-4"
        >
          <label className="flex flex-1">
            <span className="sr-only">What did you eat?</span>
            <input
              autoFocus
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder="e.g. 2 roti, dal and salad"
              maxLength={500}
              className="w-full bg-transparent text-[15px] outline-none"
            />
          </label>
          <button
            type="submit"
            disabled={phase === "working" || !text.trim()}
            className="h-12 rounded-full bg-accent px-5 text-[15px] font-semibold text-white disabled:opacity-50"
          >
            {phase === "working" ? "…" : "Log"}
          </button>
        </form>
      ) : (
        <div className="flex flex-col items-center gap-2.5">
          {props.prompt && phase === "idle" && (
            <p className="m-0 text-[15px] font-medium text-accent-dark">
              {props.prompt[0]?.toUpperCase() + props.prompt.slice(1)} time. Tap and tell me what you ate.
            </p>
          )}
          <div className="flex items-center justify-center gap-6">
          <button
            type="button"
            aria-label="Type instead"
            onClick={() => setTyping(true)}
            className="flex h-14 w-14 items-center justify-center rounded-full border border-[#e2e0d8] bg-card"
          >
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#1a1a17" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true">
              <rect x="3" y="6" width="18" height="12" rx="2.5" />
              <path d="M7 10h.01M11 10h.01M15 10h.01M8 14h8" />
            </svg>
          </button>
          <button
            type="button"
            aria-label={props.earshotOn ? "Talk to Plate" : "Hold to talk"}
            // Earshot on: one tap starts a back-and-forth conversation. Off: hold to talk (phone's recognition).
            onClick={props.earshotOn ? () => props.onTalk(props.prompt) : undefined}
            onPointerDown={props.earshotOn ? undefined : press}
            onPointerUp={props.earshotOn ? undefined : release}
            onPointerLeave={props.earshotOn ? undefined : release}
            onPointerCancel={props.earshotOn ? undefined : release}
            onContextMenu={(e) => e.preventDefault()}
            disabled={phase === "working"}
            className={`flex h-[76px] w-[76px] touch-none select-none items-center justify-center rounded-full bg-accent transition-transform ${
              phase === "listening" ? "scale-110 shadow-[0_0_0_14px_#d5e1db]" : "shadow-[0_0_0_8px_#e3eae6]"
            }`}
          >
            <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="#fff" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
              <rect x="9" y="3" width="6" height="11" rx="3" />
              <path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21" />
            </svg>
          </button>
          <button
            type="button"
            aria-label="Take a photo of your plate"
            onClick={() => props.onPhoto(props.prompt)}
            disabled={phase !== "idle"}
            className="flex h-14 w-14 items-center justify-center rounded-full border border-[#e2e0d8] bg-card"
          >
            <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#1a1a17" strokeWidth="1.6" strokeLinejoin="round" aria-hidden="true">
              <path d="M4 8.5A1.5 1.5 0 0 1 5.5 7h2l1.5-2h6l1.5 2h2A1.5 1.5 0 0 1 20 8.5v9a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 17.5z" />
              <circle cx="12" cy="13" r="3.5" />
            </svg>
          </button>
          </div>
          <span className="text-sm font-medium" aria-live="polite">
            {phase === "listening" ? "Listening… let go when done" : phase === "working" ? (slow ? "Waking up the voice, the first time takes about a minute…" : "Working it out…") : props.earshotOn ? "Tap to talk, or show me your plate" : "Hold to talk, or show me your plate"}
          </span>
        </div>
      )}
    </Screen>
  );
}
