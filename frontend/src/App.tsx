// The whole app is one small state machine: which screen, plus the data it needs.
//
//   loading ──(no goal yet: 404)──▶ goal ──▶ times(setup) ──▶ today ◀──▶ logged
//      └────────(has a goal)───────────────────────────────▶ today ◀──▶ times(settings)
//                                                                   today ◀──▶ talk (conversation mode)
//                                                                   today ◀──▶ camera ──▶ talk (about the photo)
// Opening the app: Plate greets you ("tell me what you ate, or say photo"), once per visit.

import { useCallback, useEffect, useState } from "react";
import { ApiError, type Health, type Logged, type TalkReply, type Times, type Today, api } from "./lib/api";
import { autoTalkOn, markAsked } from "./lib/settings";
import { phoneCanHear } from "./earshot";
import { sayAloud } from "./lib/voice";
import { GoalScreen } from "./screens/Goal";
import { LoggedScreen } from "./screens/LoggedScreen";
import { TimesScreen } from "./screens/Times";
import { TalkScreen } from "./screens/TalkScreen";
import { CameraScreen } from "./screens/CameraScreen";
import { EditMealScreen } from "./screens/EditMealScreen";
import { TodayScreen } from "./screens/Today";
import { Screen } from "./components/ui";

type View =
  | { name: "loading" }
  | { name: "offline"; message: string }
  | { name: "goal" }
  | { name: "times"; mode: "setup" | "settings" }
  | { name: "today"; draft: string }
  | { name: "logged"; result: Logged }
  | { name: "talk"; meal: string | null; mode?: "meal" | "greet"; first?: TalkReply; photoUrl?: string }
  | { name: "camera"; meal: string | null }
  | { name: "edit"; meal: string };

const DEFAULT_TIMES: Times = {
  breakfast: { time: "08:30", on: true },
  lunch: { time: "13:30", on: true },
  dinner: { time: "20:30", on: true },
};

// Opened from a reminder? The notification links to /?talk=lunch.
const prompt = new URLSearchParams(location.search).get("talk");
let pendingTalk = prompt; // used once: later reloads of the data must not start another talk

/** Can we hold a spoken conversation? Earshot languages need Earshot on; phone languages need the phone's ears. */
function canTalk(h: Health, t: Today): boolean {
  return t.voice?.engine === "phone" ? phoneCanHear : h.speech;
}

export function App() {
  const [view, setView] = useState<View>({ name: "loading" });
  const [today, setToday] = useState<Today | null>(null);
  const [health, setHealth] = useState<Health>({ brain: "simulated", speech: false, vapid_public_key: "" });

  const load = useCallback(async () => {
    try {
      const h = await api.health();
      setHealth(h);
      const t = await api.today();
      setToday(t);
      // Opened from a meal reminder: the agent starts talking right away, no tap needed.
      const talkNow = canTalk(h, t) ? pendingTalk : null;
      pendingTalk = null;
      if (talkNow) markAsked(t.day, talkNow); // so the app doesn't ask the same meal again later
      // Agent mode: opening the app, Plate speaks first and offers both ways (talk, or a photo). Once per visit.
      const greet = !talkNow && canTalk(h, t) && autoTalkOn() && !sessionStorage.getItem("plate-greeted");
      if (greet) sessionStorage.setItem("plate-greeted", "1");
      setView(
        talkNow
          ? { name: "talk", meal: talkNow }
          : greet
            ? { name: "talk", meal: null, mode: "greet" }
            : { name: "today", draft: "" },
      );
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) setView({ name: "goal" });
      else setView({ name: "offline", message: "Can't reach Plate. Check your connection and reopen the app." });
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  function logged(result: Logged) {
    setToday(result.today);
    setView({ name: "logged", result });
    sayAloud(result.say, health.speech); // speak the reply; never blocks the screen
  }

  async function fix(result: Logged) {
    if (result.meal_id !== null) setToday(await api.deleteMeal(result.meal_id));
    setView({ name: "today", draft: result.heard }); // put their words back in the box to edit
  }

  switch (view.name) {
    case "loading":
      return <Screen>{null}</Screen>;
    case "offline":
      return (
        <Screen>
          <p className="m-auto text-center text-[15px] text-muted">{view.message}</p>
        </Screen>
      );
    case "goal":
      return <GoalScreen onDone={() => setView({ name: "times", mode: "setup" })} />;
    case "times":
      return (
        <TimesScreen
          mode={view.mode}
          initial={today?.times ?? DEFAULT_TIMES}
          lang={today?.lang ?? "hinglish"}
          vapidKey={health.vapid_public_key}
          onDone={load}
        />
      );
    case "edit":
      return today ? (
        <EditMealScreen
          meal={view.meal}
          today={today}
          onDone={(t) => {
            setToday(t);
            setView({ name: "today", draft: "" });
          }}
        />
      ) : null;
    case "camera":
      return (
        <CameraScreen
          meal={view.meal}
          voice={today && canTalk(health, today) ? today.voice : null}
          onTaken={(first, photoUrl) => {
            if (first.today) setToday(first.today);
            setView({ name: "talk", meal: view.meal, first, photoUrl });
          }}
          onCancel={() => setView({ name: "today", draft: "" })}
        />
      );
    case "talk":
      return (
        <TalkScreen
          key={view.first?.session_id ?? view.mode ?? "talk"}
          meal={view.meal}
          mode={view.mode}
          first={view.first}
          photoUrl={view.photoUrl}
          onPhoto={() => setView({ name: "camera", meal: view.meal })}
          voice={today?.voice ?? { engine: "earshot", phone_lang: "en-IN" }}
          onEnd={(t) => {
            if (t) setToday(t);
            history.replaceState(null, "", "/"); // drop ?talk=… so a reload doesn't start it again
            setView({ name: "today", draft: "" });
          }}
        />
      );
    case "logged":
      return <LoggedScreen result={view.result} onBack={() => setView({ name: "today", draft: "" })} onFix={() => fix(view.result)} />;
    case "today":
      return today ? (
        <TodayScreen
          key={view.draft}
          today={today}
          earshotOn={today ? canTalk(health, today) : false}
          prompt={prompt}
          draft={view.draft}
          onLogged={logged}
          onSettings={() => setView({ name: "times", mode: "settings" })}
          onTalk={(meal) => setView({ name: "talk", meal })}
          onPhoto={(meal) => setView({ name: "camera", meal })}
          onEdit={(meal) => setView({ name: "edit", meal })}
        />
      ) : null;
  }
}
