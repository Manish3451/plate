// Conversation mode: Plate plugs its two server calls into the Earshot voice loop, and draws the transcript.

import { useEffect, useRef, useState } from "react";
import { AutoplayBlocked, type State, startConversation } from "../earshot";
import { type TalkReply, type Today, type Voice, api } from "../lib/api";
import { ErrorLine, PrimaryButton, Screen } from "../components/ui";

type Line = { who: "app" | "you"; text: string };

const STATUS: Record<State, string> = {
  starting: "Starting…",
  speaking: "Speaking…",
  listening: "Listening… tap the circle when you're done",
  thinking: "Thinking…",
  ended: "Done",
};

export function TalkScreen(props: {
  meal: string | null;
  voice: Voice;
  mode?: "meal" | "greet"; // greet: "I'm Plate: tell me what you ate, or say photo"
  first?: TalkReply; // a photo already started this talk (the server's first line)
  photoUrl?: string; // that photo, shown at the top
  onEnd: (today: Today | null) => void;
  onPhoto: () => void; // the talk ended with "open the camera"
}) {
  const onPhoto = useRef(props.onPhoto); // a ref: a new function from App must not restart the talk
  onPhoto.current = props.onPhoto;
  const [lines, setLines] = useState<Line[]>([]);
  const [state, setState] = useState<State>("starting");
  const [level, setLevel] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [slow, setSlow] = useState(false);
  const [blocked, setBlocked] = useState(false); // the browser wants one tap before it may speak
  const [attempt, setAttempt] = useState(0); // bumping this restarts the talk
  const [partial, setPartial] = useState(""); // words heard so far (phone hearing)
  const lastToday = useRef<Today | null>(props.first?.today ?? null);
  const action = useRef<string | null>(null);
  const first = useRef(props.first); // a photo's first line is used once (a restart asks the server again)
  const stopRef = useRef<() => void>(() => undefined);
  const endTurnRef = useRef<() => void>(() => undefined);
  const bottom = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let sid = "";
    const slowTimer = setTimeout(() => setSlow(true), 4000); // the GPU may be waking up
    const convo = startConversation({
      // Plate's part: two calls to Plate's server. Everything else is the Earshot loop.
      start: async () => {
        const photoReply = first.current;
        first.current = undefined;
        const r = photoReply ?? (await api.talkStart(props.meal, props.mode ?? "meal"));
        sid = r.session_id ?? "";
        clearTimeout(slowTimer);
        setSlow(false);
        return r;
      },
      turn: async (heard) => {
        const r =
          heard && "text" in heard ? await api.talkText(sid, heard.text) : await api.talkVoice(sid, heard?.audio ?? null);
        if (r.today) lastToday.current = r.today;
        return r;
      },
      voice: props.voice.engine === "phone" ? { phone: props.voice.phone_lang } : "earshot",
      onState: (st) => {
        setState(st);
        if (st !== "listening") setPartial("");
      },
      onPartial: setPartial,
      onLevel: setLevel,
      onReply: (r) => {
        action.current = r.action ?? null;
        setLines((ls) => [
          ...ls,
          ...(r.heard !== undefined ? [{ who: "you" as const, text: r.heard || "(nothing heard)" }] : []),
          { who: "app" as const, text: r.say },
        ]);
      },
    });
    stopRef.current = convo.stop;
    endTurnRef.current = convo.endTurn;
    convo.finished
      .then(() => {
        if (action.current === "photo") onPhoto.current(); // "photo" was said: straight to the camera
      })
      .catch((e: unknown) => {
      clearTimeout(slowTimer);
      if (e instanceof AutoplayBlocked) {
        setBlocked(true);
        return;
      }
      setError(
        e instanceof DOMException && e.name === "NotAllowedError"
          ? "I need the microphone. Allow it for this site, then try again."
          : e instanceof Error
            ? e.message
            : "The conversation stopped.",
      );
    });
    return () => {
      clearTimeout(slowTimer);
      convo.stop(); // leaving the screen ends the talk and turns the mic off
    };
  }, [props.meal, props.mode, props.voice.engine, props.voice.phone_lang, attempt]);

  // Braces matter: whatever an effect returns, React calls as cleanup. scrollIntoView() returns a Promise
  // in newer Chrome, and returning it crashed the screen ("destroy is not a function").
  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth" });
  }, [lines]);

  const ended = state === "ended";
  const ring = state === "listening" ? 8 + level * 26 : 8; // the circle grows with your voice

  return (
    <Screen>
      <div className="flex items-center justify-between">
        <h1 className="m-0 text-[22px] font-semibold tracking-tight">Talk to Plate</h1>
        {!ended && (
          <button
            type="button"
            onClick={() => stopRef.current()}
            className="h-11 rounded-full border border-[#d6d3ca] bg-card px-5 text-[15px] font-semibold"
          >
            End
          </button>
        )}
      </div>

      <div className="flex flex-1 flex-col gap-3 overflow-y-auto">
        {props.photoUrl && (
          <figure className="m-0 flex flex-col gap-2">
            <img src={props.photoUrl} alt="Your plate" className="aspect-[4/3] w-full rounded-2xl object-cover" />
            {!!props.first?.seen?.length && (
              <figcaption className="text-[13px] text-muted">
                Seen: {props.first.seen.map((x) => x.name.toLowerCase()).join(", ")}
              </figcaption>
            )}
          </figure>
        )}
        {lines.map((l, i) => (
          <p
            key={i}
            className={`m-0 max-w-[290px] px-4 py-2.5 text-[15px] leading-snug ${
              l.who === "you"
                ? "self-end rounded-[18px_18px_4px_18px] bg-accent text-white"
                : "self-start rounded-[18px_18px_18px_4px] border border-line bg-card"
            }`}
          >
            {l.text}
          </p>
        ))}
        {partial && (
          <p className="m-0 max-w-[290px] self-end rounded-[18px_18px_4px_18px] bg-accent/60 px-4 py-2.5 text-[15px] text-white">
            {partial}
          </p>
        )}
        <div ref={bottom} />
      </div>

      <ErrorLine text={error} />

      {blocked ? (
        <PrimaryButton
          onClick={() => {
            setBlocked(false);
            setLines([]);
            setAttempt((a) => a + 1); // this tap counts: now the browser lets Plate speak
          }}
        >
          Tap to start talking
        </PrimaryButton>
      ) : ended ? (
        <PrimaryButton onClick={() => props.onEnd(lastToday.current)}>Back to today</PrimaryButton>
      ) : (
        <div className="flex flex-col items-center gap-3 pb-2">
          <button
            type="button"
            aria-label="I'm done talking"
            disabled={state !== "listening" || props.voice.engine === "phone"}
            onClick={() => endTurnRef.current()}
            className="flex h-[76px] w-[76px] items-center justify-center rounded-full bg-accent transition-shadow duration-100 disabled:cursor-default"
            style={{ boxShadow: `0 0 0 ${ring}px ${state === "listening" ? "#d5e1db" : "#e3eae6"}` }}
          >
            {state === "speaking" ? (
              <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="#fff" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                <path d="M4 10v4h3l5 4V6L7 10H4z" />
                <path d="M16 9a4 4 0 0 1 0 6M18.5 6.5a7.5 7.5 0 0 1 0 11" />
              </svg>
            ) : (
              <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="#fff" strokeWidth="1.8" strokeLinecap="round">
                <rect x="9" y="3" width="6" height="11" rx="3" />
                <path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21" />
              </svg>
            )}
          </button>
          <span className="text-sm font-medium" aria-live="polite">
            {slow && state === "starting"
              ? "Waking up the voice, the first time takes about a minute…"
              : state === "listening" && props.voice.engine === "phone"
                ? "Listening… just talk" // the phone's recognizer ends the turn itself
                : STATUS[state]}
          </span>
        </div>
      )}
    </Screen>
  );
}
