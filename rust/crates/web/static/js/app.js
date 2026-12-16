/* JS progresivo sin dependencias: tema, paleta de comandos (Ctrl+K / ⌘K),
 * autocompletado de importes, filtrado en vivo y cola offline idempotente. */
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
    /* sin almacenamiento */
  }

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

  // Menú inferior <details>: cerrar al tocar fuera o pulsar Escape.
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

  // Botones de importe rápido en formularios de abono (sin calcular reglas financieras).
  document.addEventListener("click", (event) => {
    const pill = event.target.closest("[data-fill-target]");
    if (!pill) return;
    const target = document.getElementById(pill.dataset.fillTarget);
    if (!target) return;
    target.value = pill.dataset.fillValue || "";
    target.focus();
    target.dispatchEvent(new Event("input", { bubbles: true }));
  });

  // Filtrado instantáneo progresivo en listas/tablas (complementa búsqueda GET).
  for (const input of document.querySelectorAll("[data-live-filter]")) {
    const scope = input.dataset.liveFilter;
    const items = () => document.querySelectorAll(`[data-filter-group="${scope}"]`);
    const counter = document.querySelector(`[data-filter-count="${scope}"]`);
    input.addEventListener("input", () => {
      const term = input.value
        .normalize("NFD")
        .replace(/[\u0300-\u036f]/g, "")
        .toLowerCase()
        .trim();
      let visible = 0;
      for (const el of items()) {
        const hay = (el.dataset.filterText || el.textContent || "")
          .normalize("NFD")
          .replace(/[\u0300-\u036f]/g, "")
          .toLowerCase();
        const match = !term || hay.includes(term);
        el.hidden = !match;
        if (match) visible += 1;
      }
      if (counter) {
        counter.textContent = `${visible} resultado(s) visibles`;
      }
    });
  }

  // Paleta de comandos global (Ctrl+K / ⌘K) respaldada por /api/search.
  const cmdk = document.getElementById("cmdk-dialog");
  if (cmdk && typeof cmdk.showModal === "function") {
    const input = cmdk.querySelector("#cmdk-input");
    const dynamicBox = cmdk.querySelector("#cmdk-dynamic");
    const staticBox = cmdk.querySelector("#cmdk-static");
    let timer = null;
    let activeIndex = -1;

    const visibleItems = () =>
      [...cmdk.querySelectorAll(".cmdk__item")].filter(
        (el) => !el.hidden && !el.closest("[hidden]"),
      );

    const setActive = (idx) => {
      const items = visibleItems();
      items.forEach((el, i) => el.classList.toggle("is-selected", i === idx));
      activeIndex = idx;
      if (items[idx]) items[idx].scrollIntoView({ block: "nearest" });
    };

    const openCmdk = () => {
      if (!cmdk.open) cmdk.showModal();
      if (input) {
        input.value = "";
        input.focus();
      }
      if (dynamicBox) {
        dynamicBox.hidden = true;
        dynamicBox.textContent = "";
      }
      if (staticBox) staticBox.hidden = false;
      for (const item of cmdk.querySelectorAll("#cmdk-static .cmdk__item")) {
        item.hidden = false;
      }
      setActive(0);
    };

    document.addEventListener("click", (event) => {
      const trigger = event.target.closest("[data-cmdk-open]");
      if (!trigger) return;
      event.preventDefault();
      openCmdk();
    });

    cmdk.addEventListener("click", (event) => {
      if (event.target === cmdk) cmdk.close();
    });

    document.addEventListener("keydown", (event) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        if (cmdk.open) cmdk.close();
        else openCmdk();
      }
    });

    input?.addEventListener("keydown", (event) => {
      if (event.key === "Escape") {
        event.preventDefault();
        cmdk.close();
        return;
      }
      const items = visibleItems();
      if (!items.length) return;
      if (event.key === "ArrowDown") {
        event.preventDefault();
        setActive((activeIndex + 1) % items.length);
      } else if (event.key === "ArrowUp") {
        event.preventDefault();
        setActive((activeIndex - 1 + items.length) % items.length);
      } else if (event.key === "Enter" && items[activeIndex]) {
        event.preventDefault();
        items[activeIndex].click();
      }
    });

    const buildItem = (href, label, meta) => {
      const a = document.createElement("a");
      a.className = "cmdk__item";
      a.href = href;
      const main = document.createElement("span");
      main.className = "cmdk__item-main";
      main.textContent = label;
      const side = document.createElement("span");
      side.className = "cmdk__item-meta";
      side.textContent = meta;
      a.append(main, side);
      return a;
    };

    input?.addEventListener("input", () => {
      const q = input.value.trim();
      const norm = q.toLowerCase();
      let staticVisible = 0;
      for (const item of cmdk.querySelectorAll("#cmdk-static .cmdk__item")) {
        const hay = (item.textContent || "").toLowerCase();
        const hide = Boolean(norm) && !hay.includes(norm);
        item.hidden = hide;
        if (!hide) staticVisible += 1;
      }
      if (staticBox) {
        staticBox.hidden = Boolean(norm) && staticVisible === 0;
      }
      clearTimeout(timer);
      if (q.length < 2) {
        if (dynamicBox) {
          dynamicBox.hidden = true;
          dynamicBox.textContent = "";
        }
        setActive(0);
        return;
      }
      timer = setTimeout(async () => {
        try {
          const res = await fetch(`/api/search?q=${encodeURIComponent(q)}`, {
            headers: { Accept: "application/json" },
          });
          if (!res.ok) return;
          const data = await res.json();
          if (!dynamicBox) return;
          dynamicBox.textContent = "";
          let count = 0;
          if (data.clients?.length) {
            const title = document.createElement("p");
            title.className = "cmdk__group-title";
            title.textContent = "Clientes";
            dynamicBox.appendChild(title);
            for (const c of data.clients.slice(0, 5)) {
              dynamicBox.appendChild(
                buildItem(
                  `/clientes/${encodeURIComponent(c.name)}`,
                  c.name,
                  `Puntaje ${c.score}`,
                ),
              );
              count++;
            }
          }
          if (data.loans?.length) {
            const title = document.createElement("p");
            title.className = "cmdk__group-title";
            title.textContent = "Préstamos";
            dynamicBox.appendChild(title);
            for (const l of data.loans.slice(0, 5)) {
              dynamicBox.appendChild(
                buildItem(
                  `/prestamos/${l.id}`,
                  `Préstamo #${l.id} · ${l.client}`,
                  l.status,
                ),
              );
              count++;
            }
          }
          dynamicBox.appendChild(
            buildItem(`/buscar?q=${encodeURIComponent(q)}`, `Ver todos los resultados para «${q}»`, "Buscar"),
          );
          dynamicBox.hidden = count === 0 && !q;
          setActive(0);
        } catch {
          /* sin red: siguen disponibles los accesos rápidos locales */
        }
      }, 180);
    });
  }

  // Estado de carga en formularios.
  document.addEventListener("submit", (event) => {
    if (event.defaultPrevented) return;
    const form = event.target;
    const button = form.querySelector?.('button[type="submit"]');
    if (!button || button.dataset.loading === "true") return;
    button.dataset.loading = "true";
    button.setAttribute("aria-busy", "true");
  });

  // Confirmación declarativa en formularios sensibles (compatible con CSP).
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

  // ---------------------------------------------------------------------
  // Cola offline: operaciones locales nunca confirmadas hasta validación del
  // servidor, estrictamente vinculadas al usuario autenticado (OFF-02).
  // ---------------------------------------------------------------------
  const QUEUE_KEY = "offline_queue";

  const currentUserId = () => (document.body?.dataset?.userId || "").trim();

  const readQueue = () => {
    try {
      const parsed = JSON.parse(localStorage.getItem(QUEUE_KEY) || "[]");
      return Array.isArray(parsed) ? parsed : [];
    } catch {
      return [];
    }
  };

  const readOwnQueue = () => {
    const uid = currentUserId();
    if (!uid) return [];
    return readQueue().filter((item) => item && item.userId === uid);
  };

  const writeQueue = (queue) => {
    try {
      if (!queue.length) {
        localStorage.removeItem(QUEUE_KEY);
      } else {
        localStorage.setItem(QUEUE_KEY, JSON.stringify(queue));
      }
    } catch {
      /* sin almacenamiento */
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
    const queue = readOwnQueue();
    if (!queue.length && navigator.onLine) {
      element.hidden = true;
      return;
    }
    element.hidden = false;
    element.textContent = "";
    const text = document.createElement("span");
    if (queue.length) {
      text.textContent = `${queue.length} operación(es) en cola local (sin confirmar por el servidor). `;
      const retry = document.createElement("button");
      retry.type = "button";
      retry.className = "button button--secondary button--small";
      retry.textContent = "Sincronizar ahora";
      retry.addEventListener("click", () => processQueue());
      element.append(text, retry);
    } else {
      text.textContent = "Sin conexión a internet. Las operaciones financieras quedarán en cola local.";
      element.append(text);
    }
  };

  const processQueue = async () => {
    if (!navigator.onLine) return;
    const uid = currentUserId();
    if (!uid) return;
    const now = Date.now();
    const MAX_AGE_MS = 7 * 24 * 60 * 60 * 1000;
    const queue = readQueue();
    const remaining = [];
    let expiredOwn = 0;
    let ownTotal = 0;
    let ownSynced = 0;
    let ownRemaining = 0;
    let sessionLost = false;

    for (const item of queue) {
      if (!item || typeof item !== "object") continue;
      const isExpired = Boolean(
        item.queuedAt && now - Date.parse(item.queuedAt) > MAX_AGE_MS,
      );
      // Descartar ítems heredados sin propietario o caducados (>7 días).
      if (!item.userId) continue;
      if (isExpired) {
        if (item.userId === uid) expiredOwn += 1;
        continue;
      }
      // Nunca sincronizar ítems de otro usuario bajo la sesión actual (OFF-02).
      if (item.userId !== uid) {
        remaining.push(item);
        continue;
      }
      ownTotal += 1;
      if (sessionLost) {
        remaining.push(item);
        ownRemaining += 1;
        continue;
      }
      try {
        const response = await fetch(item.endpoint, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(item.payload),
        });
        const type = response.headers.get("content-type") || "";
        if (response.ok && type.includes("application/json")) {
          ownSynced += 1;
          continue;
        }
        if (
          response.status === 401 ||
          response.status === 403 ||
          (response.ok && type.includes("text/html"))
        ) {
          sessionLost = true;
          remaining.push(item);
          ownRemaining += 1;
          continue;
        }
        if (response.status >= 400 && response.status < 500) {
          const data = await response.json().catch(() => ({}));
          window.alert(
            `No se pudo sincronizar "${item.title}": ${data.error || response.status}`,
          );
          continue;
        }
        remaining.push(item);
        ownRemaining += 1;
      } catch {
        remaining.push(item);
        ownRemaining += 1;
      }
    }
    writeQueue(remaining);
    banner();
    if (expiredOwn) {
      window.alert(
        `${expiredOwn} operación(es) en cola caducaron (más de 7 días) y se descartaron.`,
      );
    }
    if (sessionLost) {
      window.alert(
        "Tu sesión expiró: inicia sesión de nuevo para sincronizar las operaciones pendientes.",
      );
    } else if (ownTotal && ownSynced && !ownRemaining) {
      window.location.reload();
    }
  };

  document.addEventListener(
    "submit",
    (event) => {
      const form = event.target.closest?.('form[action="/logout"]');
      if (!form) return;
      const uid = currentUserId();
      const own = readOwnQueue();
      if (
        own.length &&
        !window.confirm(
          `Tienes ${own.length} operación(es) sin sincronizar. Si cierras sesión se descartarán. ¿Continuar?`,
        )
      ) {
        event.preventDefault();
        return;
      }
      const others = uid
        ? readQueue().filter((item) => item && item.userId && item.userId !== uid)
        : [];
      writeQueue(others);
    },
    true,
  );

  document.addEventListener(
    "submit",
    (event) => {
      const form = event.target.closest("form[data-offline-queue]");
      if (!form || navigator.onLine) return;
      const uid = currentUserId();
      if (!uid) return;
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
        userId: uid,
      });
      writeQueue(queue);
      banner();
      form.reset();
      window.alert(
        "Sin conexión: la operación quedó guardada en cola local y se confirmará cuando el servidor la valide.",
      );
    },
    true,
  );

  // API interna para pruebas automatizadas (node --test).
  if (typeof globalThis !== "undefined") {
    globalThis.__loanOfflineQueue = {
      QUEUE_KEY,
      currentUserId,
      readQueue,
      readOwnQueue,
      writeQueue,
      processQueue,
      banner,
    };
  }

  window.addEventListener("online", () => {
    banner();
    processQueue();
  });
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

// Diálogos genéricos: [data-dialog-open="id"] abre, [data-dialog-close] cierra,
// clic en el fondo o Esc también cierran. El foco vuelve al disparador.
(() => {
  document.addEventListener("click", (event) => {
    const opener = event.target.closest("[data-dialog-open]");
    if (opener) {
      const dialog = document.getElementById(opener.dataset.dialogOpen);
      if (dialog && typeof dialog.showModal === "function" && !dialog.open) {
        event.preventDefault();
        dialog._opener = opener;
        dialog.showModal();
        document.documentElement.classList.add("has-dialog");
      }
      return;
    }
    const closer = event.target.closest("[data-dialog-close]");
    if (closer) {
      const dialog = closer.closest("dialog");
      if (dialog) dialog.close();
      return;
    }
    if (event.target instanceof HTMLDialogElement && event.target.matches(".sheet-dialog")) {
      event.target.close();
    }
  });
  document.addEventListener(
    "close",
    (event) => {
      const dialog = event.target;
      if (!(dialog instanceof HTMLDialogElement) || !dialog.matches(".sheet-dialog")) return;
      document.documentElement.classList.remove("has-dialog");
      if (dialog._opener) dialog._opener.focus();
    },
    true,
  );
})();
