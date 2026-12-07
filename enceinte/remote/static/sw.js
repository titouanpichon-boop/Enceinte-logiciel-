// Service worker : garde l'interface en cache (ouverture instantanée).
// L'API n'est jamais mise en cache : l'état vient toujours de l'enceinte.
// Remarque : les navigateurs n'activent les service workers qu'en HTTPS ou
// sur localhost ; sur enceinte.local en HTTP simple, l'appli fonctionne sans lui.
const CACHE = "enceinte-v1";
const SHELL = ["/", "/style.css", "/app.js", "/manifest.webmanifest",
  "/icons/icon-192.png", "/icons/apple-touch-icon.png"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys()
    .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (url.pathname.startsWith("/api/") || e.request.method !== "GET") return;
  // réseau d'abord (versions à jour), cache si l'enceinte est injoignable
  e.respondWith(fetch(e.request)
    .then((r) => { const copy = r.clone(); caches.open(CACHE).then((c) => c.put(e.request, copy)); return r; })
    .catch(() => caches.match(e.request)));
});
