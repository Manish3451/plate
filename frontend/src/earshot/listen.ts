// Listen until the person stops talking: no button to hold.
//
// How it knows you've stopped (a simple "voice activity detector"):
//   every 50 ms, measure how loud the mic is (RMS = the average size of the sound wave)
//   first 300 ms  → learn the room's background noise
//   louder than noise × 2.5 for 150 ms → you started talking
//   quieter again for `silenceMs` (default 1 s) → you finished: stop and return the recording
//   nothing said for `waitMs` (default 7 s) → return null ("heard nothing")

import { toWav16k } from "./wav";

export interface ListenOptions {
  silenceMs?: number; // how long a pause ends your turn
  waitMs?: number; // how long to wait for you to start
  maxMs?: number; // the longest one turn may be
  onLevel?: (level: number) => void; // 0..1, for a live "I can hear you" animation
  signal?: AbortSignal; // stop early (the person pressed End)
}

/** Opens the mic once for a whole conversation (one permission prompt, no delay between turns). */
export async function openMic(): Promise<MediaStream> {
  return navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  });
}

/** Record one turn from an open mic. Resolves with a 16 kHz WAV, or null if the person said nothing. */
export async function listenOnce(stream: MediaStream, opts: ListenOptions = {}): Promise<Blob | null> {
  const { silenceMs = 1000, waitMs = 7000, maxMs = 20000, onLevel, signal } = opts;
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
    let noise = 0;
    let noiseN = 0;
    let loudFor = 0;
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
      if (elapsed < 300) {
        noise += rms;
        noiseN += 1;
        return;
      }
      const threshold = Math.max(0.015, (noise / Math.max(1, noiseN)) * 2.5);
      if (rms > threshold) {
        loudFor += 50;
        quietFor = 0;
        if (loudFor >= 150) talking = true;
      } else {
        loudFor = 0;
        quietFor += 50;
      }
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
