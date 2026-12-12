/* Service worker : garde une copie des pages et fichiers consultes pour les relire sans connexion.
   Toujours le reseau d'abord ; la copie ne sert que si le serveur ne repond pas.
   Changer VERSION a chaque modification de ce fichier efface les anciennes copies. */
const VERSION = "4";
const CACHE = `commande-v${VERSION}`;
const STATIQUES = [
  "/static/commandes/style.css?v=4",
  "/static/commandes/app.js?v=4",
  "/static/commandes/icone.svg",
  "/static/commandes/polices/plus-jakarta-sans-latin-600-normal.woff2",
  "/hors-ligne/",
];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(STATIQUES)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((cles) => Promise.all(cles.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET" || new URL(req.url).origin !== location.origin) return;

  const statique = req.url.includes("/static/");
  if (!statique && req.mode !== "navigate") return;

  e.respondWith(fetch(req).then((r) => {
    if (r.ok) {
      const clone = r.clone();
      caches.open(CACHE).then((c) => c.put(req, clone));
    }
    return r;
  }).catch(() => caches.match(req).then((copie) => copie || (statique ? Response.error() : caches.match("/hors-ligne/")))));
});
