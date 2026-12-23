/* Service worker del sistema de préstamos (V2 — shell estático público). */
"use strict";

const CACHE_VERSION = "__SW_CACHE_VERSION__";
const OFFLINE_URL = "/offline";
const PRECACHE = [
  "/static/css/app.css",
  "/static/css/tokens.css",
  "/static/css/base.css",
  "/static/css/layout.css",
  "/static/css/components.css",
  "/static/fonts/onest-latin.woff2",
  "/static/fonts/onest-latin-ext.woff2",
  "/static/fonts/chivo-mono-latin.woff2",
  "/static/js/theme.js",
  "/static/js/app.js",
  "/static/js/portal.js",
  "/static/js/portal_push.js",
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
      fetch(request)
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
        .catch(() => caches.match(request)),
    );
  }
});
