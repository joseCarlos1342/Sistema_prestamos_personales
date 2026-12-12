/* JS mínimo, sin dependencias externas ni frameworks. */
(() => {
  "use strict";

  const STORAGE_KEY = "theme";
  const root = document.documentElement;

  const applyTheme = (theme) => {
    if (theme === "light" || theme === "dark") {
      root.dataset.theme = theme;
    } else {
      delete root.dataset.theme;
    }
  };

  try {
    applyTheme(localStorage.getItem(STORAGE_KEY));
  } catch {
    /* almacenamiento no disponible: se usa la preferencia del sistema */
  }

  // Menús <details> de navegación: se cierran al hacer clic fuera o con
  // Escape. Solo los menús de la barra (menu-details): las secciones
  // plegables internas conservan su estado mientras el menú está abierto.
  document.addEventListener("click", (event) => {
    for (const details of document.querySelectorAll("details.menu-details[open]")) {
      if (!details.contains(event.target) || event.target.closest?.(".menu-backdrop")) {
        details.open = false;
      }
    }
  });
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    for (const details of document.querySelectorAll("details.menu-details[open]")) {
      details.open = false;
      details.querySelector("summary")?.focus();
    }
  });

  // Estado de carga en formularios: feedback inmediato sin bloquear el envío.
  document.addEventListener("submit", (event) => {
    if (event.defaultPrevented) return;
    const form = event.target;
    const button = form.querySelector?.('button[type="submit"]');
    if (!button || button.dataset.loading === "true") return;
    button.dataset.loading = "true";
    button.setAttribute("aria-busy", "true");
  });

  // Confirmación de formularios destructivos declarada en HTML
  // (`data-confirm`), compatible con la CSP sin scripts inline.
  document.addEventListener(
    "submit",
    (event) => {
      const form = event.target.closest("form[data-confirm]");
      if (form && !window.confirm(form.dataset.confirm)) {
        event.preventDefault();
      }
    },
    true,
  );

  document.addEventListener("click", (event) => {
    const toggle = event.target.closest("[data-theme-toggle]");
    if (!toggle) return;
    const current =
      root.dataset.theme ||
      (window.matchMedia("(prefers-color-scheme: dark)").matches
        ? "dark"
        : "light");
    const next = current === "dark" ? "light" : "dark";
    applyTheme(next);
    try {
      localStorage.setItem(STORAGE_KEY, next);
    } catch {
      /* sin persistencia */
    }
  });

  // ---------------------------------------------------------------------
  // Cola offline: las operaciones financieras no se dan por confirmadas
  // hasta que el servidor las valida (idempotencia por `offline_id`).
  // ---------------------------------------------------------------------
  const QUEUE_KEY = "offline_queue";

  const readQueue = () => {
    try {
      return JSON.parse(localStorage.getItem(QUEUE_KEY) || "[]");
    } catch {
      return [];
    }
  };

  const writeQueue = (queue) => {
    try {
      localStorage.setItem(QUEUE_KEY, JSON.stringify(queue));
    } catch {
      /* sin almacenamiento: no se puede encolar */
    }
  };

  const newId = () =>
    (crypto.randomUUID && crypto.randomUUID()) ||
    `off-${Date.now()}-${Math.random().toString(36).slice(2)}`;

  const banner = () => {
    let element = document.getElementById("offline-banner");
    if (!element) {
      element = document.createElement("div");
      element.id = "offline-banner";
      element.className = "offline-banner";
      element.setAttribute("role", "status");
      document.body.appendChild(element);
    }
    const queue = readQueue();
    if (!queue.length) {
      element.hidden = true;
      return;
    }
    element.hidden = false;
    element.textContent = "";
    const text = document.createElement("span");
    text.textContent = `${queue.length} operación(es) pendiente(s) de sincronizar. `;
    const retry = document.createElement("button");
    retry.type = "button";
    retry.className = "button button--secondary button--small";
    retry.textContent = "Sincronizar ahora";
    retry.addEventListener("click", () => processQueue());
    element.append(text, retry);
    if (!navigator.onLine) {
      const note = document.createElement("span");
      note.textContent = " Sin conexión; se reintentará al volver.";
      element.append(note);
    }
  };

  const processQueue = async () => {
    if (!navigator.onLine) return;
    const now = Date.now();
    const MAX_AGE_MS = 7 * 24 * 60 * 60 * 1000;
    const queue = readQueue();
    const expired = queue.filter(
      (item) => item.queuedAt && now - Date.parse(item.queuedAt) > MAX_AGE_MS,
    );
    const remaining = [];
    let sessionLost = false;
    for (const item of queue) {
      if (expired.includes(item)) continue;
      if (sessionLost) {
        remaining.push(item);
        continue;
      }
      try {
        const response = await fetch(item.endpoint, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(item.payload),
        });
        const type = response.headers.get("content-type") || "";
        // Solo se descarta cuando el servidor confirma en JSON. Una
        // redirección al login llega como 200 HTML: la sesión se perdió y la
        // operación NO debe borrarse (OFF-01).
        if (response.ok && type.includes("application/json")) {
          continue;
        }
        if (
          response.status === 401 ||
          response.status === 403 ||
          (response.ok && type.includes("text/html"))
        ) {
          sessionLost = true;
          remaining.push(item);
          continue;
        }
        if (response.status >= 400 && response.status < 500) {
          // Conflicto de negocio: no se reintenta en bucle; se avisa.
          const data = await response.json().catch(() => ({}));
          window.alert(`No se pudo sincronizar "${item.title}": ${data.error || response.status}`);
          continue;
        }
        remaining.push(item); // error del servidor o red: reintentar
      } catch {
        remaining.push(item);
      }
    }
    writeQueue(remaining);
    banner();
    if (expired.length) {
      window.alert(
        `${expired.length} operación(es) en cola caducaron (más de 7 días) y se descartaron.`,
      );
    }
    if (sessionLost) {
      window.alert(
        "Tu sesión expiró: inicia sesión de nuevo para sincronizar las operaciones pendientes.",
      );
    } else if (queue.length && !remaining.length) {
      window.location.reload();
    }
  };

  // Al cerrar sesión se descarta la cola (no debe sincronizarse nunca bajo
  // otra cuenta, OFF-02), avisando si hay operaciones pendientes.
  document.addEventListener(
    "submit",
    (event) => {
      const form = event.target.closest?.('form[action="/logout"]');
      if (!form) return;
      const queue = readQueue();
      if (
        queue.length &&
        !window.confirm(
          `Tienes ${queue.length} operación(es) sin sincronizar. Si cierras sesión se descartarán. ¿Continuar?`,
        )
      ) {
        event.preventDefault();
        return;
      }
      try {
        localStorage.removeItem(QUEUE_KEY);
      } catch {
        /* sin almacenamiento */
      }
    },
    true,
  );

  document.addEventListener(
    "submit",
    (event) => {
      const form = event.target.closest("form[data-offline-queue]");
      if (!form || navigator.onLine) return;
      event.preventDefault();
      const data = Object.fromEntries(new FormData(form).entries());
      const payload = { ...data, offline_id: newId() };
      if (form.dataset.loanId) payload.prestamo_id = Number(form.dataset.loanId);
      if (form.dataset.offlineQueue === "loan" && payload.frecuencia) {
        payload.frecuencia_pago = payload.frecuencia;
      }
      const queue = readQueue();
      queue.push({
        endpoint: form.dataset.offlineEndpoint,
        title: form.dataset.offlineTitle || "operación",
        payload,
        queuedAt: new Date().toISOString(),
      });
      writeQueue(queue);
      banner();
      form.reset();
      window.alert("Sin conexión: la operación quedó en cola y se confirmará cuando el servidor la valide.");
    },
    true,
  );

  window.addEventListener("online", () => processQueue());
  window.addEventListener("offline", () => banner());
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => {
      banner();
      processQueue();
    });
  } else {
    banner();
    processQueue();
  }
})();
