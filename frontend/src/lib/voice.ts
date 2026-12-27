// Voice in and out, with a free fallback for each.
//
//   hearing:  Earshot on  → record audio (MediaRecorder) → send to /api/meal/voice → Earshot turns it into text
//             Earshot off → the phone's own speech recognition (Chrome's SpeechRecognition) → text → /api/meal/text
//   speaking: Earshot on  → /api/speak returns a WAV → play it
//             Earshot off → the phone's own voice (speechSynthesis)

import { api } from "./api";
import { toWav16k } from "../earshot/wav";

export type Listener = { stop: () => Promise<{ audio?: Blob; text?: string }> };

// Chrome names it webkitSpeechRecognition; TypeScript doesn't know either, so we describe the little we use.
type Recognition = {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
};
const RecognitionCtor = (window as unknown as { SpeechRecognition?: new () => Recognition }).SpeechRecognition ??
  (window as unknown as { webkitSpeechRecognition?: new () => Recognition }).webkitSpeechRecognition;

export const canRecord = typeof MediaRecorder !== "undefined" && !!navigator.mediaDevices?.getUserMedia;
export const canRecognize = !!RecognitionCtor;

/** Start recording while the mic button is held. Call stop() on release to get the audio. */
export async function startRecording(): Promise<Listener> {
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const rec = new MediaRecorder(stream);
  const chunks: Blob[] = [];
  rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
  rec.start();
  return {
    stop: () =>
      new Promise((resolve) => {
        rec.onstop = async () => {
          stream.getTracks().forEach((t) => t.stop()); // turn the mic light off
          const recorded = new Blob(chunks, { type: rec.mimeType });
          resolve({ audio: await toWav16k(recorded) });
        };
        rec.stop();
      }),
  };
}


/** The free fallback: the phone listens and gives text. en-IN understands Indian English and many Hindi words. */
export function startRecognition(): Listener {
  if (!RecognitionCtor) throw new Error("This browser has no speech recognition");
  const r = new RecognitionCtor();
  r.lang = "en-IN";
  r.interimResults = false;
  r.continuous = true;
  let text = "";
  r.onresult = (e) => {
    text = Array.from(e.results)
      .map((res) => res[0]?.transcript ?? "")
      .join(" ");
  };
  r.start();
  return {
    stop: () =>
      new Promise((resolve) => {
        r.onend = () => resolve({ text: text.trim() });
        r.stop();
      }),
  };
}

/** Say the reply out loud: Earshot's voice if it's on, else the phone's. Never throws. */
export async function sayAloud(text: string, earshotOn: boolean): Promise<void> {
  if (earshotOn) {
    try {
      const wav = await api.speak(text);
      const audio = new Audio(URL.createObjectURL(wav));
      await audio.play();
      return;
    } catch {
      // fall through to the phone's voice
    }
  }
  if ("speechSynthesis" in window) {
    const u = new SpeechSynthesisUtterance(text);
    u.lang = "en-IN";
    speechSynthesis.speak(u);
  }
}
