/* Registro del service worker (solo en contextos seguros y navegadores que lo
 * soportan). El SW nunca cachea datos financieros. */
(() => {
  "use strict";
  if (!("serviceWorker" in navigator)) {
    return;
  }
  window.addEventListener("load", () => {
    navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(() => {
      /* sin PWA: la app sigue funcionando */
    });
  });
})();
