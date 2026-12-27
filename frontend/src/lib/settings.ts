// Settings that live on this phone only (not on the server).

export const LANGUAGES = [
  // sample: how Plate sounds in it, shown on the first screen so people pick by what they read
  {
    code: "hinglish",
    label: "Hinglish",
    sample: "Hindi + English: “Aaj lunch mein kya khaya?”",
  },
  { code: "en", label: "English", sample: "“What did you have for lunch?”" },
  { code: "te", label: "తెలుగు", sample: "Telugu: “మధ్యాహ్నం ఏం తిన్నారు?”" },
  // Tamil, Kannada: next (backend/app/languages.py)
];

/** Should Plate start talking by itself at meal times? On by default. */
export function autoTalkOn(): boolean {
  return localStorage.getItem("plate-auto-talk") !== "off";
}

export function setAutoTalk(on: boolean): void {
  localStorage.setItem("plate-auto-talk", on ? "on" : "off");
}

/** Remember that Plate already started a talk for this meal today, so it asks once, not every time. */
export function alreadyAsked(day: string, meal: string): boolean {
  return localStorage.getItem(`plate-asked-${day}-${meal}`) === "1";
}

export function markAsked(day: string, meal: string): void {
  localStorage.setItem(`plate-asked-${day}-${meal}`, "1");
}
