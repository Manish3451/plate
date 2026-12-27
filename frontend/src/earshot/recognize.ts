// The other way to hear: the phone's own speech recognition (Google's, built into Chrome on Android).
// Used for languages Earshot's models don't know yet (Telugu today). It finds the end of your turn by itself.

type Recognition = {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onresult: ((e: { results: ArrayLike<ArrayLike<{ transcript: string }> & { isFinal: boolean }> }) => void) | null;
  onerror: ((e: { error: string }) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  abort: () => void;
};

const Ctor =
  (window as unknown as { SpeechRecognition?: new () => Recognition }).SpeechRecognition ??
  (window as unknown as { webkitSpeechRecognition?: new () => Recognition }).webkitSpeechRecognition;

export const phoneCanHear = !!Ctor;

/** Listen once in `lang` (e.g. "te-IN"). Resolves with the words, or null if nothing was said. */
export function hearWithPhone(lang: string, signal?: AbortSignal): Promise<string | null> {
  if (!Ctor) return Promise.reject(new Error("This browser can't recognise speech"));
  return new Promise((resolve, reject) => {
    const r = new Ctor();
    r.lang = lang;
    r.interimResults = false;
    r.continuous = false; // stop after one sentence and a pause
    let text = "";
    r.onresult = (e) => {
      text = Array.from(e.results)
        .map((res) => res[0]?.transcript ?? "")
        .join(" ")
        .trim();
    };
    r.onerror = (e) => {
      if (e.error === "not-allowed") reject(new DOMException("microphone blocked", "NotAllowedError"));
      // "no-speech" and "aborted" just mean nothing was heard: onend resolves with null
    };
    r.onend = () => resolve(text || null);
    signal?.addEventListener("abort", () => r.abort());
    r.start();
  });
}
