// Turning reminders on, step by step (see backend/app/push.py for the server side):
//   1. register the service worker (public/sw.js): it will show notifications
//   2. ask permission: Android shows "Allow Plate to send notifications?"
//   3. subscribe: the browser returns an address for THIS phone, locked to our public VAPID key
//   4. send that address to our server, which uses it at your meal times

import { api } from "./api";

export const pushSupported = "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;

export function registerServiceWorker(): void {
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => undefined);
}

// The VAPID key travels as base64url text; subscribe() wants raw bytes.
function keyBytes(base64url: string): Uint8Array<ArrayBuffer> {
  const b64 = (base64url + "=".repeat((4 - (base64url.length % 4)) % 4)).replace(/-/g, "+").replace(/_/g, "/");
  return Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
}

export type PushResult = "on" | "denied" | "unsupported" | "server-off";

export async function enableReminders(vapidPublicKey: string): Promise<PushResult> {
  if (!pushSupported) return "unsupported";
  if (!vapidPublicKey) return "server-off";
  const permission = await Notification.requestPermission();
  if (permission !== "granted") return "denied";
  const reg = await navigator.serviceWorker.ready;
  const sub =
    (await reg.pushManager.getSubscription()) ??
    (await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(vapidPublicKey) }));
  await api.savePush(sub.toJSON());
  return "on";
}
