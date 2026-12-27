// Show Plate your plate: a live camera with a ring to fit the plate in, or a photo from the gallery.
// The ring is also the ruler: a dinner plate is ~26 cm across, so "the rice fills a quarter of the ring"
// tells the vision model how much rice there is. The photo goes to the server once and is not stored.
//
// Voice while aiming (camera + mic at the same time):
//   camera opens ─► Plate: "Fit your plate in the ring. Tell me what's on it, or say click."
//     "it's pongal, 2 bowls" ─► kept, sent with the photo (so Plate doesn't ask "upma or pongal?")
//     "click" / "le lo"       ─► the LLM answers camera: "shoot" ─► the photo is taken, hands-free
//     "close it"              ─► camera: "cancel"

import { useEffect, useRef, useState } from "react";
import { type State, startConversation } from "../earshot";
import { type TalkReply, type Voice, api } from "../lib/api";
import { fileToJpeg, frameToJpeg } from "../lib/photo";
import { ErrorLine, Screen } from "../components/ui";

export function CameraScreen(props: {
  meal: string | null;
  voice: Voice | null; // null: no voice here (speech is off), the buttons still work
  onTaken: (reply: TalkReply, photoUrl: string) => void;
  onCancel: () => void;
}) {
  const video = useRef<HTMLVideoElement>(null);
  const stream = useRef<MediaStream | null>(null);
  const [live, setLive] = useState<"starting" | "on" | "off">("starting");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [plateSays, setPlateSays] = useState("");
  const [youSaid, setYouSaid] = useState("");
  const [talk, setTalk] = useState<State | "off">(
    props.voice ? "starting" : "off",
  );
  const said = useRef<string[]>([]); // everything heard while aiming, sent with the photo
  const stopTalk = useRef<() => void>(() => {});
  const shoot = useRef<() => void>(() => {});
  const cancel = useRef(props.onCancel);
  cancel.current = props.onCancel;

  useEffect(() => {
    let stopped = false;
    navigator.mediaDevices
      ?.getUserMedia({
        video: { facingMode: "environment", width: { ideal: 1280 } },
        audio: false,
      })
      .then((s) => {
        if (stopped) return s.getTracks().forEach((t) => t.stop());
        stream.current = s;
        if (video.current) video.current.srcObject = s;
        setLive("on");
      })
      .catch(() => setLive("off")); // no camera or not allowed: the gallery button still works
    if (!navigator.mediaDevices) setLive("off");
    return () => {
      stopped = true;
      stream.current?.getTracks().forEach((t) => t.stop()); // camera light off
    };
  }, []);

  // The voice side: the Earshot loop runs next to the video. Its "turn" goes to the same talk endpoints.
  const voiceKey = props.voice
    ? `${props.voice.engine}-${props.voice.phone_lang}`
    : "";
  useEffect(() => {
    if (!props.voice) return;
    let sid = "";
    let action: string | null = null;
    const convo = startConversation({
      start: async () => {
        const r = await api.talkStart(props.meal, "camera");
        sid = r.session_id ?? "";
        return r;
      },
      turn: (heard) =>
        heard && "text" in heard
          ? api.talkText(sid, heard.text)
          : api.talkVoice(sid, heard?.audio ?? null),
      voice:
        props.voice.engine === "phone"
          ? { phone: props.voice.phone_lang }
          : "earshot",
      onState: setTalk,
      onPartial: setYouSaid,
      onReply: (r) => {
        action = r.action ?? null;
        if (r.heard) {
          said.current.push(r.heard);
          setYouSaid(r.heard);
        }
        if (r.say) setPlateSays(r.say);
      },
    });
    stopTalk.current = convo.stop;
    convo.finished
      .then(() => {
        if (action === "shoot") shoot.current();
        else if (action === "cancel") cancel.current();
      })
      .catch(() => setTalk("off")); // no mic or no voice service: the buttons still work
    return () => convo.stop();
  }, [props.meal, voiceKey]);

  async function takeFromCamera() {
    if (video.current && stream.current) send(await frameToJpeg(video.current));
  }
  shoot.current = takeFromCamera;

  async function send(jpeg: Blob) {
    stopTalk.current(); // the photo step talks next; the mic stops here
    setBusy(true);
    setError(null);
    try {
      const reply = await api.talkPhoto(
        jpeg,
        props.meal,
        said.current.join(". "),
      );
      stream.current?.getTracks().forEach((t) => t.stop());
      props.onTaken(reply, URL.createObjectURL(jpeg));
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Couldn't send the photo. Try again.",
      );
      setBusy(false);
    }
  }

  return (
    <Screen>
      <div className="flex items-center justify-between">
        <h1 className="m-0 text-[22px] font-semibold tracking-tight">
          Show me your plate
        </h1>
        <button
          type="button"
          onClick={props.onCancel}
          className="h-11 rounded-full border border-[#d6d3ca] bg-card px-5 text-[15px] font-semibold"
        >
          Cancel
        </button>
      </div>

      <div className="relative aspect-[3/4] w-full overflow-hidden rounded-3xl bg-ink">
        <video
          ref={video}
          autoPlay
          playsInline
          muted
          className="h-full w-full object-cover"
        />
        {live === "on" && (
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 flex items-center justify-center"
          >
            <div className="aspect-square w-[82%] rounded-full border-[1.5px] border-white/80" />
          </div>
        )}
        {live === "off" && (
          <p className="absolute inset-0 m-0 flex items-center justify-center px-8 text-center text-[15px] text-white/80">
            The camera isn't available here. Pick a photo instead.
          </p>
        )}
        {busy && (
          <p className="absolute inset-x-0 bottom-0 m-0 bg-ink/70 py-3 text-center text-sm font-medium text-white">
            Looking at your plate…
          </p>
        )}
      </div>

      {talk === "off" || !plateSays ? (
        <p className="m-0 text-center text-[13px] text-muted">
          From above, with the whole plate inside the ring.
        </p>
      ) : (
        <div
          className="flex flex-col items-center gap-1 text-center"
          aria-live="polite"
        >
          <p className="m-0 text-[15px] text-ink">{plateSays}</p>
          <p className="m-0 flex items-center gap-1.5 text-[13px] text-muted">
            {talk === "listening" && (
              <span
                className="h-2 w-2 animate-pulse rounded-full bg-accent"
                aria-hidden="true"
              />
            )}
            {youSaid
              ? `You: ${youSaid}`
              : talk === "listening"
                ? "Listening… say click when ready"
                : ""}
          </p>
        </div>
      )}
      <ErrorLine text={error} />
      <div className="flex-1" />

      <div className="flex items-center justify-center gap-6">
        <label className="flex h-14 w-14 cursor-pointer items-center justify-center rounded-full border border-[#e2e0d8] bg-card">
          <span className="sr-only">Choose from gallery</span>
          <input
            type="file"
            accept="image/*"
            className="hidden"
            disabled={busy}
            onChange={async (e) => {
              const f = e.target.files?.[0];
              if (f) send(await fileToJpeg(f).catch(() => f));
            }}
          />
          <svg
            width="22"
            height="22"
            viewBox="0 0 24 24"
            fill="none"
            stroke="#1a1a17"
            strokeWidth="1.6"
            strokeLinejoin="round"
            aria-hidden="true"
          >
            <rect x="3.5" y="4.5" width="17" height="15" rx="2.5" />
            <path d="m3.5 16 5-5 4 4 3-3 5 5" />
            <circle cx="15.5" cy="9" r="1.5" />
          </svg>
        </label>
        <button
          type="button"
          aria-label="Take photo"
          disabled={live !== "on" || busy}
          onClick={takeFromCamera}
          className="flex h-[76px] w-[76px] items-center justify-center rounded-full bg-accent shadow-[0_0_0_8px_#e3eae6] disabled:opacity-40"
        >
          <span className="h-[54px] w-[54px] rounded-full border-2 border-white" />
        </button>
        <span className="h-14 w-14" aria-hidden="true" />
      </div>
    </Screen>
  );
}
