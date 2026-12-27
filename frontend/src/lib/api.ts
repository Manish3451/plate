// Every call to the backend goes through here. Shapes match backend/app/main.py.

export type Goal = "lose" | "gain" | "keep";
export type MealName = "breakfast" | "lunch" | "dinner";
export type Times = Record<MealName, { time: string; on: boolean }>;

export interface Item {
  name: string;
  qty: number;
  unit: string;
  kcal: number;
  protein_g: number;
}

export interface Meal {
  id: number;
  meal: string;
  text: string;
  items: Item[];
  kcal: number;
  protein_g: number;
}

export interface Today {
  day: string;
  target: { kcal: number; protein_g: number };
  eaten: { kcal: number; protein_g: number };
  left_kcal: number;
  meals: Meal[];
  times: Times;
  lang: string;
  voice: Voice;
}

/** Who hears and speaks the person's language: Earshot's GPU, or the phone itself (e.g. Telugu). */
export interface Voice {
  engine: "earshot" | "phone";
  phone_lang: string;
}

export interface Logged {
  heard: string;
  meal_id: number | null;
  parsed: {
    meal: string;
    items: Item[];
    kcal: number;
    protein_g: number;
    brain: string;
  };
  say: string;
  today: Today;
}

export interface TalkReply {
  session_id?: string;
  heard?: string;
  say: string;
  audio: string | null; // base64 WAV in Earshot's Hindi voice
  done: boolean;
  action?: string | null; // "photo": open the camera
  seen?: { name: string; qty: number; unit: string }[]; // what the photo seemed to show
  today?: Today | null;
}

export interface Health {
  brain: "simulated" | "llm";
  speech: boolean;
  vapid_public_key: string;
  vision?: boolean; // true: a vision model guesses the foods in a photo (paid); false: the voice just asks
}

// Who am I? No login yet: each phone makes up a random id once and keeps it.
function userId(): string {
  let id = localStorage.getItem("plate-user");
  if (!id) {
    id = "u-" + crypto.randomUUID().replaceAll("-", "");
    localStorage.setItem("plate-user", id);
  }
  return id;
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

async function call<T>(
  method: string,
  path: string,
  body?: unknown,
  raw?: Blob,
): Promise<T> {
  const headers: Record<string, string> = { "X-User-Id": userId() };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const res = await fetch(path, {
    method,
    headers,
    body: raw ?? (body === undefined ? undefined : JSON.stringify(body)),
  });
  if (!res.ok) {
    const detail = await res.json().catch(() => ({ detail: res.statusText }));
    throw new ApiError(
      res.status,
      typeof detail.detail === "string"
        ? detail.detail
        : "Something went wrong",
    );
  }
  return res.headers.get("content-type")?.includes("json")
    ? res.json()
    : (res.blob() as Promise<T>);
}

export const api = {
  health: () => call<Health>("GET", "/api/health"),
  today: () => call<Today>("GET", "/api/today"),
  setGoal: (
    goal: Goal,
    weight_kg: number,
    target_kg: number | null,
    lang: string,
  ) =>
    call<{ target: { kcal: number; protein_g: number } }>(
      "POST",
      "/api/profile",
      {
        goal,
        weight_kg,
        target_kg,
        tz: Intl.DateTimeFormat().resolvedOptions().timeZone, // e.g. "Asia/Kolkata": reminders use it
        lang,
      },
    ),
  setLanguage: (lang: string) =>
    call<{ lang: string }>("PUT", "/api/language", { lang }),
  setTimes: (times: Times) =>
    call<{ times: Times }>("PUT", "/api/reminders", times),
  logText: (text: string) => call<Logged>("POST", "/api/meal/text", { text }),
  logVoice: (audio: Blob) =>
    call<Logged>("POST", "/api/meal/voice", undefined, audio),
  deleteMeal: (id: number) => call<Today>("DELETE", `/api/meal/${id}`),
  editMeal: (id: number, items: { name: string; qty: number }[]) =>
    call<Today>("PUT", `/api/meal/${id}`, { items }),
  clearMeal: (meal: string) => call<Today>("DELETE", `/api/meals/${meal}`),
  speak: (text: string) => call<Blob>("POST", "/api/speak", { text }),
  savePush: (sub: PushSubscriptionJSON) =>
    call<{ ok: boolean }>("POST", "/api/push", sub),
  testPush: () => call<{ sent: boolean }>("POST", "/api/push/test"),
  // conversation mode
  talkStart: (
    meal: string | null,
    mode: "meal" | "greet" | "camera" = "meal",
  ) => call<TalkReply>("POST", "/api/talk/start", { meal, mode }),
  // said: what the person told Plate while aiming the camera ("it's pongal, 2 bowls")
  talkPhoto: (jpeg: Blob, meal: string | null, said = "") => {
    const q = new URLSearchParams({
      ...(meal ? { meal } : {}),
      ...(said ? { said: said.slice(0, 500) } : {}),
    });
    return call<TalkReply>(
      "POST",
      `/api/talk/photo${q.size ? `?${q}` : ""}`,
      undefined,
      jpeg,
    );
  },
  talkVoice: (sid: string, wav: Blob | null) =>
    call<TalkReply>(
      "POST",
      `/api/talk/${sid}/voice`,
      undefined,
      wav ?? new Blob([]),
    ), // empty = silence
  talkText: (sid: string, text: string) =>
    call<TalkReply>("POST", `/api/talk/${sid}/text`, { text }),
};
