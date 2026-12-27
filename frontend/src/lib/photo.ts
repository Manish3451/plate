// Photos are shrunk on the phone before upload: a 12-megapixel photo is ~4 MB, a 1024 px JPEG ~150 KB.
// Smaller is faster on mobile data and cheaper for the vision model (it is paid by image size), and the
// model can't see more detail than this anyway.

const MAX_SIDE = 1024;

function toJpeg(draw: (ctx: CanvasRenderingContext2D, w: number, h: number) => void, w: number, h: number): Promise<Blob> {
  const scale = Math.min(1, MAX_SIDE / Math.max(w, h));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(w * scale);
  canvas.height = Math.round(h * scale);
  const ctx = canvas.getContext("2d");
  if (!ctx) return Promise.reject(new Error("can't read the photo"));
  draw(ctx, canvas.width, canvas.height);
  return new Promise((resolve, reject) =>
    canvas.toBlob((b) => (b ? resolve(b) : reject(new Error("can't read the photo"))), "image/jpeg", 0.82),
  );
}

/** One frame of the live camera → JPEG. */
export function frameToJpeg(video: HTMLVideoElement): Promise<Blob> {
  return toJpeg((ctx, w, h) => ctx.drawImage(video, 0, 0, w, h), video.videoWidth, video.videoHeight);
}

/** A photo picked from the gallery → JPEG, the right way up. */
export async function fileToJpeg(file: Blob): Promise<Blob> {
  const img = await createImageBitmap(file, { imageOrientation: "from-image" });
  return toJpeg((ctx, w, h) => ctx.drawImage(img, 0, 0, w, h), img.width, img.height);
}
