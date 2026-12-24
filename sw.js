const CACHE_NAME = "futbol-analiz-20261225034500";
const STATIC_ASSETS = [
  "/manifest.json",
  "/icon-192.png?v=2",
  "/icon-512.png?v=2",
  "/apple-touch-icon.png"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(STATIC_ASSETS)).catch(() => {})
  );
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;

  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  // Canli skor ve tum JSON dosyalari dogrudan agdan alinsin
  if (url.pathname.endsWith(".json") || url.pathname === "/sw.js") {
    return;
  }

  // HTML ve diger kaynaklar: once ag, baglanti yoksa cache
  event.respondWith(
    fetch(req)
      .then((res) => {
        if (res && res.ok && req.destination === "image") {
          const copy = res.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(req, copy)).catch(() => {});
        }
        return res;
      })
      .catch(() => caches.match(req))
  );
});









