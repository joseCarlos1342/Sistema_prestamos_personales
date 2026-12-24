/* Suscripción a notificaciones web push (OneSignal).
 *
 * La CSP del servidor no permite scripts inline, así que toda la lógica vive
 * aquí. El App ID se publica en <meta name="onesignal-app-id"> solo en páginas
 * autenticadas. El panel de administración añade #push-enable/#push-status.
 */
(() => {
  "use strict";

  const meta = document.querySelector('meta[name="onesignal-app-id"]');
  const appId = meta && meta.content;
  if (!appId) return;

  window.OneSignalDeferred = window.OneSignalDeferred || [];

  // Promesa que resuelve cuando el SDK terminó de inicializar (o null si el
  // CDN no cargó dentro del límite).
  let resolveReady;
  const sdkReady = new Promise((resolve) => {
    resolveReady = resolve;
  });

  window.OneSignalDeferred.push(async function (OneSignal) {
    try {
      await OneSignal.init({
        appId,
        serviceWorkerPath: "/push/onesignal/OneSignalSDKWorker.js",
        serviceWorkerParam: { scope: "/push/onesignal/" },
      });
      // Marca este dispositivo como administrador para aislarlo de los clientes PWA.
      try {
        OneSignal.User.addTag("role", "admin");
      } catch {
        /* etiqueta diferida hasta suscripción */
      }
    } catch (error) {
      console.error("OneSignal no pudo inicializar:", error);
    }
    resolveReady(OneSignal);
  });

  const withTimeout = (promise, timeoutMs) =>
    Promise.race([
      promise,
      new Promise((resolve) => setTimeout(() => resolve(null), timeoutMs)),
    ]);

  const button = document.getElementById("push-enable");
  const status = document.getElementById("push-status");
  if (!button || !status) return;

  const setStatus = (text) => {
    status.textContent = text;
  };

  const refresh = (sdk) => {
    const granted = sdk.Notifications.permission;
    const subscribed = sdk.User.PushSubscription.optedIn;
    if (granted && subscribed) {
      setStatus("Suscrito: este dispositivo recibirá los avisos.");
      button.hidden = true;
    } else if (granted) {
      setStatus("Permiso concedido, pero sin suscripción activa.");
      button.hidden = false;
      button.textContent = "Suscribir este dispositivo";
    } else {
      setStatus("Notificaciones desactivadas en este dispositivo.");
      button.hidden = false;
      button.textContent = "Activar notificaciones";
    }
  };

  button.addEventListener("click", async () => {
    button.disabled = true;
    try {
      const sdk = await withTimeout(sdkReady, 10000);
      if (!sdk) {
        setStatus(
          "El SDK de notificaciones no cargó: revisa bloqueadores, la conexión o recarga la página.",
        );
        return;
      }
      let granted = sdk.Notifications.permission;
      if (!granted) {
        granted = await sdk.Notifications.requestPermission();
      }
      if (!granted) {
        setStatus(
          "Permiso denegado: habilita las notificaciones de este sitio en el navegador.",
        );
        return;
      }
      await sdk.User.PushSubscription.optIn();
      refresh(sdk);
    } catch (error) {
      setStatus("No se pudo activar: " + (error && error.message ? error.message : error));
    } finally {
      button.disabled = false;
    }
  });

  withTimeout(sdkReady, 10000).then((sdk) => {
    if (!sdk) {
      setStatus("El SDK de notificaciones no cargó en este dispositivo.");
      return;
    }
    refresh(sdk);
    sdk.Notifications.addEventListener("permissionChange", () => refresh(sdk));
    sdk.User.PushSubscription.addEventListener("change", () => refresh(sdk));
  });
})();
