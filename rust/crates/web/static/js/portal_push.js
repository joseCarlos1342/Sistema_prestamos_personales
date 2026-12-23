/* Suscripción de recordatorios de pago para la PWA del cliente (OneSignal).
 *
 * Aislamiento estricto: etiqueta siempre el dispositivo con `role=client` e
 * inicia sesión bajo el alias `cliente:<id>` para recibir únicamente sus
 * propios recordatorios de cuota y nunca notificaciones administrativas.
 */
(() => {
  "use strict";

  const appMeta = document.querySelector('meta[name="onesignal-app-id"]');
  const aliasMeta = document.querySelector('meta[name="portal-push-alias"]');
  const appId = appMeta && appMeta.content;
  const pushAlias = aliasMeta && aliasMeta.content;
  if (!appId || !pushAlias) return;

  window.OneSignalDeferred = window.OneSignalDeferred || [];

  let resolveReady;
  const sdkReady = new Promise((resolve) => {
    resolveReady = resolve;
  });

  const tagAsClient = async (sdk) => {
    try {
      await sdk.User.addTag("role", "client");
    } catch {
      /* mejor esfuerzo */
    }
    try {
      await sdk.login(pushAlias);
    } catch {
      /* mejor esfuerzo */
    }
  };

  window.OneSignalDeferred.push(async function (OneSignal) {
    try {
      await OneSignal.init({
        appId,
        serviceWorkerPath: "/push/onesignal/OneSignalSDKWorker.js",
        serviceWorkerParam: { scope: "/push/onesignal/" },
      });
      await tagAsClient(OneSignal);
    } catch (error) {
      console.error("OneSignal (portal) no pudo inicializar:", error);
    }
    resolveReady(OneSignal);
  });

  const withTimeout = (promise, timeoutMs) =>
    Promise.race([
      promise,
      new Promise((resolve) => setTimeout(() => resolve(null), timeoutMs)),
    ]);

  const button = document.getElementById("portal-push-enable");
  const status = document.getElementById("portal-push-status");
  if (!button || !status) return;

  const setStatus = (text) => {
    status.textContent = text;
  };

  const refresh = (sdk) => {
    const granted = sdk.Notifications.permission;
    const subscribed = sdk.User.PushSubscription.optedIn;
    if (granted && subscribed) {
      setStatus("Activos: recibirás avisos antes de cada fecha de pago.");
      button.hidden = true;
    } else if (granted) {
      setStatus("Permiso concedido, pero los recordatorios están pausados.");
      button.hidden = false;
      button.textContent = "Activar recordatorios";
    } else {
      setStatus("Recibe un aviso en tu celular antes de cada fecha de pago.");
      button.hidden = false;
      button.textContent = "Activar recordatorios";
    }
  };

  button.addEventListener("click", async () => {
    button.disabled = true;
    try {
      const sdk = await withTimeout(sdkReady, 10000);
      if (!sdk) {
        setStatus("No se pudo conectar el servicio de avisos. Inténtalo de nuevo.");
        return;
      }
      await tagAsClient(sdk);
      let granted = sdk.Notifications.permission;
      if (!granted) {
        granted = await sdk.Notifications.requestPermission();
      }
      if (!granted) {
        setStatus("Permiso denegado: habilita las notificaciones de este sitio en tu navegador.");
        return;
      }
      await sdk.User.PushSubscription.optIn();
      await tagAsClient(sdk);
      refresh(sdk);
    } catch {
      setStatus("No se pudieron activar los avisos en este dispositivo.");
    } finally {
      button.disabled = false;
    }
  });

  withTimeout(sdkReady, 10000).then((sdk) => {
    if (!sdk) {
      setStatus("Recordatorios no disponibles en este navegador.");
      return;
    }
    refresh(sdk);
    sdk.Notifications.addEventListener("permissionChange", () => refresh(sdk));
    sdk.User.PushSubscription.addEventListener("change", () => refresh(sdk));
  });
})();
