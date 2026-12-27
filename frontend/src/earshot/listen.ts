// Listen until the person stops talking: no button to hold.
//
// How it knows you've stopped (a simple "voice activity detector"):
//   every 50 ms, measure how loud the mic is (RMS = the average size of the sound wave)
//   background noise = the QUIETEST recent moments (so your voice, or the echo of Plate's, never counts as noise)
//   3 of the last 5 moments louder than noise × 3 → you started talking (gaps between syllables are fine)
//   quieter again for `silenceMs` (default 1.4 s) → you finished: stop and return the recording
//   nothing said for `waitMs` (default 8 s) → return null ("heard nothing")
//   `finish` aborted (the person tapped "done") → stop now and send what was recorded
//
// Fixed 2026-12-27 ("not listening properly"): the old version learned noise from the first 300 ms, so a quick
// reply or Plate's echo raised the bar above the person's own voice; one quiet frame reset "talking"; and a
// 1 s pause ("2 roti... aur dal") cut the turn short.

import { toWav16k } from "./wav";

export interface ListenOptions {
  silenceMs?: number; // how long a pause ends your turn
  waitMs?: number; // how long to wait for you to start
  maxMs?: number; // the longest one turn may be
  onLevel?: (level: number) => void; // 0..1, for a live "I can hear you" animation
  signal?: AbortSignal; // stop early (the person pressed End): returns null
  finish?: AbortSignal; // "I'm done talking" (tapped): returns what was recorded
}

/** Opens the mic once for a whole conversation (one permission prompt, no delay between turns). */
export async function openMic(): Promise<MediaStream> {
  return navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  });
}

/** Record one turn from an open mic. Resolves with a 16 kHz WAV, or null if the person said nothing. */
export async function listenOnce(stream: MediaStream, opts: ListenOptions = {}): Promise<Blob | null> {
  const { silenceMs = 1400, waitMs = 8000, maxMs = 25000, onLevel, signal, finish: finishNow } = opts;
  const ctx = new AudioContext();
  const analyser = ctx.createAnalyser();
  analyser.fftSize = 1024;
  ctx.createMediaStreamSource(stream).connect(analyser);
  const samples = new Float32Array(analyser.fftSize);

  const rec = new MediaRecorder(stream);
  const chunks: Blob[] = [];
  rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
  rec.start();

  const spoke = await new Promise<boolean>((resolve) => {
    const t0 = performance.now();
    const recent: number[] = []; // the last ~2 s of loudness, to find the room's quiet level
    const window: boolean[] = []; // loud or not, for the last 5 moments
    let quietFor = 0;
    let talking = false;
    const tick = setInterval(() => {
      analyser.getFloatTimeDomainData(samples);
      const rms = Math.sqrt(samples.reduce((s, x) => s + x * x, 0) / samples.length);
      const elapsed = performance.now() - t0;
      onLevel?.(Math.min(1, rms * 8));
      const finish = (result: boolean) => {
        clearInterval(tick);
        resolve(result);
      };
      if (signal?.aborted) return finish(false);
      if (finishNow?.aborted) return finish(true); // they tapped "done": trust them, send it
      recent.push(rms);
      if (recent.length > 40) recent.shift();
      const sorted = [...recent].sort((a, b) => a - b);
      const noise = sorted[Math.floor(sorted.length * 0.2)] ?? 0; // quiet 20th percentile
      const loud = rms > Math.max(0.006, noise * 3);
      window.push(loud);
      if (window.length > 5) window.shift();
      if (window.filter(Boolean).length >= 3 && elapsed > 150) talking = true;
      quietFor = loud ? 0 : quietFor + 50;
      if (talking && quietFor >= silenceMs) return finish(true);
      if (!talking && elapsed > waitMs) return finish(false);
      if (elapsed > maxMs) return finish(talking);
    }, 50);
  });

  const recorded = await new Promise<Blob>((resolve) => {
    rec.onstop = () => resolve(new Blob(chunks, { type: rec.mimeType }));
    rec.stop();
  });
  await ctx.close();
  onLevel?.(0);
  return spoke ? toWav16k(recorded) : null;
}
