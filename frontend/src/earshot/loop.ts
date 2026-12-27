// The conversation loop. It knows nothing about food: an app plugs in `start` and `turn`.
//
//   start() ──▶ speak ──▶ listen ──▶ turn(audio) ──▶ speak ──▶ listen ──▶ … until a reply says done
//
// Only one side talks at a time: the mic records only after the app's reply has finished playing.

import { type ListenOptions, listenOnce, openMic } from "./listen";
import { playReply } from "./play";
import { hearWithPhone } from "./recognize";

/** What the app's server answers each turn. */
export interface Reply {
  say: string; // the words (shown on screen)
  audio: string | null; // the same words as base64 WAV in Earshot's voice (null → phone voice)
  done: boolean; // true = this was the last line
  heard?: string; // what Earshot heard the person say (shown on screen)
  action?: string | null; // the app's own next step after the talk (Plate: "photo" opens the camera)
}

/** What the person said this turn: Earshot gets the recording, the phone gives text, null = silence. */
export type Heard = { audio: Blob } | { text: string } | null;

export type State = "starting" | "speaking" | "listening" | "thinking" | "ended";

export interface ConversationOptions {
  start: () => Promise<Reply>; // the app's opening line
  turn: (heard: Heard) => Promise<Reply>; // the person's turn
  // Who hears and speaks. "earshot" (default): record → Earshot. { phone: "te-IN" }: the phone's own speech,
  // for languages Earshot doesn't know yet.
  voice?: "earshot" | { phone: string };
  onState?: (s: State) => void;
  onReply?: (r: Reply) => void; // for drawing the transcript
  onLevel?: ListenOptions["onLevel"];
  onPartial?: (text: string) => void; // phone hearing: the words so far, while the person talks
  listen?: Omit<ListenOptions, "signal" | "onLevel">;
}

/** Runs a whole conversation. stop() ends it early; endTurn() = "I'm done talking" for the current turn. */
export function startConversation(opts: ConversationOptions): {
  stop: () => void;
  endTurn: () => void;
  finished: Promise<void>;
} {
  const abort = new AbortController();
  let turnDone = new AbortController();
  const { signal } = abort;
  const set = (s: State) => opts.onState?.(s);

  const finished = (async () => {
    set("starting");
    const phone = typeof opts.voice === "object" ? opts.voice.phone : null;
    // Earshot: open the mic once for the whole talk (one prompt, no gap between turns).
    // Phone: its recognizer opens the mic itself each turn.
    const mic = phone ? null : await openMic();
    try {
      let reply = await opts.start();
      while (!signal.aborted) {
        opts.onReply?.(reply);
        set("speaking");
        await playReply(reply.say, reply.audio, signal, phone ?? "hi-IN");
        if (reply.done || signal.aborted) break;
        set("listening");
        let heard: Heard;
        if (phone) {
          const text = await hearWithPhone(phone, signal, opts.onPartial);
          heard = text ? { text } : null;
        } else {
          turnDone = new AbortController();
          const audio = await listenOnce(mic as MediaStream, {
            ...opts.listen,
            onLevel: opts.onLevel,
            signal,
            finish: turnDone.signal,
          });
          heard = audio ? { audio } : null;
        }
        if (signal.aborted) break;
        set("thinking");
        reply = await opts.turn(heard);
      }
    } finally {
      mic?.getTracks().forEach((t) => t.stop()); // mic light off
      set("ended");
    }
  })();

  return { stop: () => abort.abort(), endTurn: () => turnDone.abort(), finished };
}
