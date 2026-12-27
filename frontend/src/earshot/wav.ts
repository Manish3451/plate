// Audio → the WAV file Earshot's speech service reads (16 kHz, mono, 16-bit).

/**
 * Chrome records WebM, but Earshot's speech service reads WAV (it uses soundfile, which can't open WebM).
 * So: let the browser decode its own recording, resample to 16 kHz mono (what the speech model wants),
 * and write a WAV file: a 44-byte header followed by 16-bit samples.
 */
export async function toWav16k(recorded: Blob): Promise<Blob> {
  const RATE = 16_000;
  const ctx = new AudioContext();
  const decoded = await ctx.decodeAudioData(await recorded.arrayBuffer()).finally(() => ctx.close());
  const seconds = Math.min(decoded.duration, 30); // the model takes at most 30 s
  const offline = new OfflineAudioContext(1, Math.ceil(seconds * RATE), RATE);
  const src = offline.createBufferSource();
  src.buffer = decoded;
  src.connect(offline.destination);
  src.start();
  const samples = (await offline.startRendering()).getChannelData(0);

  const buf = new ArrayBuffer(44 + samples.length * 2);
  const v = new DataView(buf);
  const text = (at: number, s: string) => [...s].forEach((c, i) => v.setUint8(at + i, c.charCodeAt(0)));
  text(0, "RIFF");
  v.setUint32(4, 36 + samples.length * 2, true);
  text(8, "WAVEfmt ");
  v.setUint32(16, 16, true); // format chunk size
  v.setUint16(20, 1, true); // PCM
  v.setUint16(22, 1, true); // mono
  v.setUint32(24, RATE, true);
  v.setUint32(28, RATE * 2, true); // bytes per second
  v.setUint16(32, 2, true); // bytes per sample
  v.setUint16(34, 16, true); // bits per sample
  text(36, "data");
  v.setUint32(40, samples.length * 2, true);
  samples.forEach((s, i) => v.setInt16(44 + i * 2, Math.max(-1, Math.min(1, s)) * 0x7fff, true));
  return new Blob([buf], { type: "audio/wav" });
}
