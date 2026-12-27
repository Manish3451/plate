// Plate's service worker: a small script the browser keeps alive in the background.
// It does two jobs:
//   1. offline shell: keeps a copy of the app so it opens instantly (and without network)
//   2. reminders: receives a Web Push from our server and shows the notification, even when the app is closed

const CACHE = "plate-v1";
const SHELL = ["/", "/manifest.webmanifest", "/icon-192.png"];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)));
  self.skipWaiting(); // a new version takes over right away
});

self.addEventListener("activate", (event) => {
  // delete caches from older versions
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))),
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || url.origin !== location.origin || url.pathname.startsWith("/api/")) {
    return; // API calls always go to the network: your meal log must be live, never a stale copy
  }
  if (event.request.mode === "navigate") {
    // pages: try the network first, fall back to the saved app when offline
    event.respondWith(fetch(event.request).catch(() => caches.match("/")));
    return;
  }
  // files (JS, CSS, icons): answer from the cache, refresh it in the background
  event.respondWith(
    caches.match(event.request).then((hit) => {
      const fresh = fetch(event.request).then((res) => {
        if (res.ok) caches.open(CACHE).then((c) => c.put(event.request, res.clone()));
        return res;
      });
      return hit || fresh;
    }),
  );
});

self.addEventListener("push", (event) => {
  // the server sent {"title", "body", "url", "meal"} (backend/app/push.py)
  const data = event.data ? event.data.json() : { title: "What did you eat?", body: "", url: "/" };
  event.waitUntil(
    self.registration.showNotification(data.title, {
      body: data.body,
      icon: "/icon-192.png",
      badge: "/icon-192.png",
      tag: `meal-${data.meal || "any"}`, // a second reminder for the same meal replaces the first
      data: { url: data.url || "/" },
      actions: [{ action: "talk", title: "Talk" }],
    }),
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const target = event.notification.data?.url || "/";
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((wins) => {
      const open = wins.find((w) => new URL(w.url).origin === location.origin);
      if (open) return open.navigate(target).then((w) => w && w.focus());
      return self.clients.openWindow(target);
    }),
  );
});
