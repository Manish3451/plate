// The other way to hear: the phone's own speech recognition (Google's, built into Chrome on Android).
// Used for languages Earshot's models don't know yet (Telugu today). It finds the end of your turn by itself.
//
// Android quirks this file works around (Telugu "speaks but can't hear", 2026-12-27):
//   1. Starting the recognizer the instant the phone's voice stops often fails silently (the speaker still
//      holds the audio): we wait a moment first.
//   2. Android sometimes never sends a "final" result, only partial ones: we keep the last partial.
//   3. It gives up after a few seconds of quiet, often before people start talking: we try once more.
//   4. Real errors (language not installed, no internet) used to look like "nothing heard": now they say so.

type Result = ArrayLike<{ transcript: string }> & { isFinal: boolean };
type Recognition = {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  maxAlternatives: number;
  onresult: ((e: { resultIndex: number; results: ArrayLike<Result> }) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  abort: () => void;
};

const Ctor =
  typeof window === "undefined"
    ? undefined
    : ((window as unknown as { SpeechRecognition?: new () => Recognition }).SpeechRecognition ??
      (window as unknown as { webkitSpeechRecognition?: new () => Recognition }).webkitSpeechRecognition);

export const phoneCanHear = !!Ctor;

/** The phone can't listen in this language right now; the message says why, in plain words. */
export class HearingError extends Error {}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

function hearOnce(lang: string, signal?: AbortSignal, onPartial?: (text: string) => void): Promise<string | null> {
  if (!Ctor) return Promise.reject(new HearingError("This browser can't recognise speech. Type instead."));
  return new Promise((resolve, reject) => {
    const r = new Ctor();
    r.lang = lang;
    r.interimResults = true; // partial words: shown while you talk, and kept if no final result comes (quirk 2)
    r.continuous = false; // stop after one sentence and a pause
    r.maxAlternatives = 1;
    let final = "";
    let partial = "";
    let failed: Error | null = null;
    r.onresult = (e) => {
      final = "";
      partial = "";
      for (const res of Array.from(e.results)) {
        if (res.isFinal) final += " " + (res[0]?.transcript ?? "");
        else partial += " " + (res[0]?.transcript ?? "");
      }
      onPartial?.((final + partial).trim());
    };
    r.onerror = (e) => {
      if (e.error === "not-allowed" || e.error === "service-not-allowed")
        failed = new DOMException("microphone blocked", "NotAllowedError");
      else if (e.error === "language-not-supported")
        failed = new HearingError(
          `This phone can't listen in ${lang} yet. Add the language in Google's voice typing settings, or type instead.`,
        );
      else if (e.error === "network") failed = new HearingError("Listening in this language needs the internet.");
      else if (e.error === "audio-capture") failed = new HearingError("Another app is using the microphone.");
      // "no-speech" and "aborted" just mean nothing was heard: onend resolves with null
    };
    r.onend = () => (failed ? reject(failed) : resolve((final || partial).trim() || null));
    signal?.addEventListener("abort", () => r.abort());
    r.start();
  });
}

/** Listen once in `lang` (e.g. "te-IN"). Resolves with the words, or null if nothing was said. */
export async function hearWithPhone(
  lang: string,
  signal?: AbortSignal,
  onPartial?: (text: string) => void,
): Promise<string | null> {
  await sleep(400); // quirk 1: let the phone's voice let go of the audio
  if (signal?.aborted) return null;
  const started = Date.now();
  const text = await hearOnce(lang, signal, onPartial);
  if (text || signal?.aborted || Date.now() - started > 8000) return text;
  return hearOnce(lang, signal, onPartial); // quirk 3: it stopped early, before you spoke: one more try
}
