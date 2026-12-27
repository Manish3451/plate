// Say one reply and wait until it has finished (so we never listen while the app is talking).

/** The browser refused to play sound because nobody has tapped the page yet (autoplay rules).
 *  Installed apps on Android are allowed; a plain browser tab may not be. The app shows "Tap to start". */
export class AutoplayBlocked extends Error {
  constructor() {
    super("Tap to start: the browser needs one tap before it can speak");
  }
}

/** base64 WAV from the server → plays it. Falls back to the phone's own voice when there is no audio. */
export async function playReply(
  text: string,
  audioBase64: string | null,
  signal?: AbortSignal,
  phoneLang = "hi-IN", // the phone voice's language when there is no Earshot audio (e.g. "te-IN")
): Promise<void> {
  if (signal?.aborted || (!text.trim() && !audioBase64)) return; // nothing to say: the app stays quiet this turn
  if (audioBase64) {
    const bytes = Uint8Array.from(atob(audioBase64), (c) => c.charCodeAt(0));
    const url = URL.createObjectURL(new Blob([bytes], { type: "audio/wav" }));
    const audio = new Audio(url);
    try {
      await new Promise<void>((resolve, reject) => {
        audio.onended = () => resolve();
        audio.onerror = () => reject(new Error("could not play"));
        signal?.addEventListener("abort", () => {
          audio.pause();
          resolve();
        });
        audio.play().catch(reject);
      });
      return;
    } catch (e) {
      if (e instanceof DOMException && e.name === "NotAllowedError")
        throw new AutoplayBlocked();
      // any other problem: fall through to the phone's voice
    } finally {
      URL.revokeObjectURL(url);
    }
  }
  if (!("speechSynthesis" in window)) return;
  await new Promise<void>((resolve) => {
    const u = new SpeechSynthesisUtterance(text);
    u.lang = phoneLang;
    // Pick a voice for this language if the phone has one (else the browser picks, sometimes the wrong one).
    const voice = speechSynthesis
      .getVoices()
      .find((v) => v.lang.replace("_", "-") === phoneLang);
    if (voice) u.voice = voice;
    // Android Chrome sometimes never fires "end": don't wait forever (about 90 ms a letter, plus 3 s).
    const safety = setTimeout(resolve, text.length * 90 + 3000);
    const done = () => {
      clearTimeout(safety);
      resolve();
    };
    u.onend = done;
    u.onerror = done;
    signal?.addEventListener("abort", () => {
      speechSynthesis.cancel();
      done();
    });
    speechSynthesis.speak(u);
  });
}
