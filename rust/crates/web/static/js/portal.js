/* Interacción nativa y accesible del Portal PWA del cliente:
 * - Navegación por pestañas WAI-ARIA (clic, tacto y flechas ←/→/Home/End)
 * - Sincronización de pestaña en URL (?tab=...) sin recargar
 * - Preselección del préstamo al abrir el formulario de comprobante
 * - Botón nativo de instalación PWA (beforeinstallprompt) */
(() => {
  "use strict";

  const root = document.querySelector("[data-portal-tabs]");
  if (!root) return;

  const tabs = [...document.querySelectorAll("[data-portal-tab]")];
  const panels = [...root.querySelectorAll("[data-portal-panel]")];
  const validNames = new Set(tabs.map((tab) => tab.dataset.portalTab));

  const activateTab = (name, { moveFocus = false, updateUrl = true } = {}) => {
    if (!validNames.has(name)) return;
    for (const tab of tabs) {
      const selected = tab.dataset.portalTab === name;
      tab.setAttribute("aria-selected", selected ? "true" : "false");
      tab.tabIndex = selected ? 0 : -1;
      if (selected && moveFocus) {
        tab.focus();
      }
    }
    for (const panel of panels) {
      panel.hidden = panel.dataset.portalPanel !== name;
    }
    if (updateUrl && window.history && typeof window.history.replaceState === "function") {
      try {
        const url = new URL(window.location.href);
        if (name === "inicio") {
          url.searchParams.delete("tab");
        } else {
          url.searchParams.set("tab", name);
        }
        window.history.replaceState(null, "", url.pathname + url.search);
      } catch {
        /* sin historial */
      }
    }
    window.scrollTo({ top: 0, behavior: "auto" });
  };

  // Clic en pestañas inferiores o accesos rápidos ([data-portal-go]).
  document.addEventListener("click", (event) => {
    const tabBtn = event.target.closest("[data-portal-tab]");
    if (tabBtn) {
      activateTab(tabBtn.dataset.portalTab);
      return;
    }
    const goBtn = event.target.closest("[data-portal-go]");
    if (goBtn) {
      activateTab(goBtn.dataset.portalGo);
      return;
    }
    // Preseleccionar el crédito exacto cuando se abre el modal de comprobante.
    const proofTrigger = event.target.closest("[data-proof-loan]");
    if (proofTrigger) {
      const select = document.getElementById("proof-loan-select");
      if (select) {
        select.value = proofTrigger.dataset.proofLoan || "";
      }
    }
  });

  // Teclado WAI-ARIA Tablist: ArrowLeft, ArrowRight, Home, End.
  const tablist = document.querySelector(".portal-tabbar__list");
  if (tablist) {
    tablist.addEventListener("keydown", (event) => {
      const current = event.target.closest("[data-portal-tab]");
      if (!current) return;
      const idx = tabs.indexOf(current);
      if (idx === -1) return;
      let nextIdx = -1;
      if (event.key === "ArrowRight") nextIdx = (idx + 1) % tabs.length;
      else if (event.key === "ArrowLeft") nextIdx = (idx - 1 + tabs.length) % tabs.length;
      else if (event.key === "Home") nextIdx = 0;
      else if (event.key === "End") nextIdx = tabs.length - 1;
      if (nextIdx >= 0) {
        event.preventDefault();
        activateTab(tabs[nextIdx].dataset.portalTab, { moveFocus: true });
      }
    });
  }

  // Instalación nativa PWA (Chrome/Android/Edge).
  let deferredInstall = null;
  const installBtn = document.querySelector("[data-pwa-install]");
  window.addEventListener("beforeinstallprompt", (event) => {
    event.preventDefault();
    deferredInstall = event;
    if (installBtn) {
      installBtn.hidden = false;
    }
  });
  if (installBtn) {
    installBtn.addEventListener("click", async () => {
      if (!deferredInstall) return;
      deferredInstall.prompt();
      try {
        await deferredInstall.userChoice;
      } catch {
        /* usuario canceló */
      }
      deferredInstall = null;
      installBtn.hidden = true;
    });
  }
  window.addEventListener("appinstalled", () => {
    if (installBtn) installBtn.hidden = true;
    deferredInstall = null;
  });
})();
