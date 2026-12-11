/* Service worker del sistema de préstamos.
 *
 * Principios (ver rust/DESIGN_AUDIT.md y rust/THREAT_MODEL.md):
 * - Nunca se cachean respuestas autenticadas ni datos financieros (HTML de la
 *   app, /api/*). Solo shell estático público.
 * - Navegación: network-first con fallback a /offline.
 * - Estáticos: cache-first con actualización en segundo plano y versión de
 *   caché explícita.
 * - Escrituras (POST) no se interceptan: la cola offline vive en la página
 *   (localStorage) y solo se envía al servidor, que la valida e idempotiza.
 */
"use strict";

const CACHE_VERSION = "loan-shell-v7";
const OFFLINE_URL = "/offline";
const PRECACHE = [
  // app.css carga estos 4 con @import: sin ellos la página offline sale sin
  // estilos.
  "/static/css/app.css",
  "/static/css/tokens.css",
  "/static/css/base.css",
  "/static/css/layout.css",
  "/static/css/components.css",
  "/static/js/app.js",
  "/static/icons/icon-192x192.png",
  "/static/icons/icon-512x512.png",
  OFFLINE_URL,
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(CACHE_VERSION)
      .then((cache) => cache.addAll(PRECACHE))
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(keys.filter((key) => key !== CACHE_VERSION).map((key) => caches.delete(key))),
      )
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") {
    return;
  }
  const url = new URL(request.url);
  if (url.origin !== self.location.origin) {
    return;
  }
  // Datos financieros y HTML autenticado: siempre a la red, sin caché.
  if (url.pathname.startsWith("/api/") || request.mode === "navigate") {
    event.respondWith(
      fetch(request).catch(() =>
        request.mode === "navigate" ? caches.match(OFFLINE_URL) : Response.error(),
      ),
    );
    return;
  }
  if (url.pathname.startsWith("/static/")) {
    event.respondWith(
      caches.match(request).then((cached) => {
        // Se sirve lo cacheado y se actualiza en segundo plano; si un recurso
        // nuevo no estaba, se espera a la red.
        const fetched = fetch(request)
          .then((response) => {
            if (response.ok) {
              const copy = response.clone();
              caches
                .open(CACHE_VERSION)
                .then((cache) => cache.put(request, copy))
                .catch(() => {});
            }
            return response;
          })
          .catch(() => cached);
        return cached || fetched;
      }),
    );
  }
});
