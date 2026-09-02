document.addEventListener("DOMContentLoaded", () => {
  const filterForm = document.getElementById("filtros-form");
  const filterRoot = document.querySelector(".portfolio-home");
  const mobileSearch = document.getElementById("mobile-search-input");
  const desktopSearch = document.getElementById("buscar");
  const drawer = document.getElementById("mobile-filters-drawer");
  const drawerToggle = document.getElementById("mobile-filter-toggle");
  const drawerClose = drawer?.querySelector(".drawer-close");
  let debounceTimer;
  let lastFocusedElement;
  let activeController;
  let requestSequence = 0;

  const get = (id) => document.getElementById(id);

  const buildFilterUrl = () => {
    if (!filterForm) return window.location.pathname;

    const params = new URLSearchParams();
    for (const [key, value] of new FormData(filterForm).entries()) {
      if (typeof value === "string" && value) params.set(key, value);
    }

    const query = params.toString();
    return query ? `${window.location.pathname}?${query}` : window.location.pathname;
  };

  const setLoadingState = (isLoading) => {
    [
      document.querySelector(".portfolio-results"),
      document.querySelector(".portfolio-mobile-results"),
    ].forEach((section) => {
      if (section) section.setAttribute("aria-busy", String(isLoading));
    });
  };

  const updateSummaryCopy = (doc) => {
    const currentCount = filterRoot?.querySelector(".results-count");
    const nextCount = doc.querySelector(".results-count");
    const currentState = filterRoot?.querySelector(".results-state");
    const nextState = doc.querySelector(".results-state");

    if (currentCount && nextCount) currentCount.textContent = nextCount.textContent;
    if (currentState && nextState) currentState.textContent = nextState.textContent;
  };

  const updateSections = async (url) => {
    const currentTable = document.querySelector(".portfolio-results");
    const currentMobile = document.querySelector(".portfolio-mobile-results");
    if (!currentTable && !currentMobile) return;

    const requestId = ++requestSequence;
    activeController?.abort();
    const controller = new AbortController();
    activeController = controller;
    let timedOut = false;
    const timeoutId = window.setTimeout(() => {
      timedOut = true;
      controller.abort();
    }, 15000);
    setLoadingState(true);

    try {
      const response = await fetch(url, {
        signal: controller.signal,
        headers: { "X-Requested-With": "XMLHttpRequest" },
      });
      if (!response.ok) throw new Error("No se pudo actualizar la cartera");
      if (requestId !== requestSequence) return;

      const html = await response.text();
      if (requestId !== requestSequence) return;
      const doc = new DOMParser().parseFromString(html, "text/html");
      const nextTable = doc.querySelector(".portfolio-results");
      const nextMobile = doc.querySelector(".portfolio-mobile-results");

      if (currentTable && nextTable) currentTable.innerHTML = nextTable.innerHTML;
      if (currentMobile && nextMobile) {
        currentMobile.innerHTML = nextMobile.innerHTML;
      }

      const nextActions = doc.querySelector(".filter-actions-container");
      const currentActions = document.querySelector(".filter-actions-container");
      if (currentActions && nextActions) currentActions.innerHTML = nextActions.innerHTML;

      updateSummaryCopy(doc);
      window.history.pushState({}, "", url);
      syncFilterControls();
    } catch (error) {
      if ((error.name !== "AbortError" || timedOut) && requestId === requestSequence) {
        window.location.assign(url);
      }
    } finally {
      window.clearTimeout(timeoutId);
      if (requestId === requestSequence) {
        activeController = undefined;
        setLoadingState(false);
      }
    }
  };

  const submitFilters = () => updateSections(buildFilterUrl());

  const syncFilterControls = () => {
    if (!filterForm) return;
    const values = new FormData(filterForm);
    const syncMap = {
      filtro: "mobile-filtro",
      frecuencia: "mobile-frecuencia",
      fecha_inicio: "mobile-fecha-inicio",
      fecha_fin: "mobile-fecha-fin",
    };

    Object.entries(syncMap).forEach(([name, id]) => {
      const element = get(id);
      if (element) element.value = values.get(name) || "";
    });
    if (mobileSearch && desktopSearch) mobileSearch.value = desktopSearch.value;
  };

  const openDrawer = () => {
    if (!drawer || !drawerToggle) return;
    lastFocusedElement = document.activeElement;
    drawer.hidden = false;
    drawerToggle.setAttribute("aria-expanded", "true");
    document.body.classList.add("no-scroll");
    drawerClose?.focus();
  };

  const closeDrawer = () => {
    if (!drawer || !drawerToggle) return;
    drawer.hidden = true;
    drawerToggle.setAttribute("aria-expanded", "false");
    document.body.classList.remove("no-scroll");
    if (lastFocusedElement instanceof HTMLElement) lastFocusedElement.focus();
  };

  const closeActionMenus = (except) => {
    document.querySelectorAll(".loan-actions-menu:not([hidden])").forEach((menu) => {
      if (menu !== except) {
        menu.hidden = true;
        const trigger = document.querySelector(`[aria-controls="${menu.id}"]`);
        trigger?.setAttribute("aria-expanded", "false");
      }
    });
  };

  filterForm?.addEventListener("submit", (event) => {
    event.preventDefault();
    submitFilters();
  });

  document.addEventListener("input", (event) => {
    if (!(event.target instanceof HTMLInputElement)) return;
    const isMobile = event.target.id === "mobile-search-input";
    const isDesktop = event.target.id === "buscar";
    if (!isMobile && !isDesktop) return;

    if (isMobile && desktopSearch) desktopSearch.value = event.target.value;
    if (isDesktop && mobileSearch) mobileSearch.value = event.target.value;

    window.clearTimeout(debounceTimer);
    debounceTimer = window.setTimeout(submitFilters, 450);
  });

  document.addEventListener("change", (event) => {
    if (!(event.target instanceof HTMLSelectElement || event.target instanceof HTMLInputElement)) return;
    const mobileMap = {
      "mobile-filtro": "filtro",
      "mobile-frecuencia": "frecuencia",
      "mobile-fecha-inicio": "fecha_inicio",
      "mobile-fecha-fin": "fecha_fin",
    };
    const desktopMap = {
      filtro: "mobile-filtro",
      frecuencia: "mobile-frecuencia",
      fecha_inicio: "mobile-fecha-inicio",
      fecha_fin: "mobile-fecha-fin",
    };

    if (mobileMap[event.target.id]) {
      const desktopField = filterForm?.elements.namedItem(mobileMap[event.target.id]);
      if (desktopField && "value" in desktopField) desktopField.value = event.target.value;
      submitFilters();
      return;
    }

    if (desktopMap[event.target.id]) {
      const mobileField = get(desktopMap[event.target.id]);
      if (mobileField) mobileField.value = event.target.value;
      submitFilters();
    }
  });

  drawerToggle?.addEventListener("click", openDrawer);
  drawerClose?.addEventListener("click", closeDrawer);
  drawer?.addEventListener("click", (event) => {
    if (event.target === drawer) closeDrawer();
  });

  get("mobile-clear-filters")?.addEventListener("click", () => {
    filterForm?.reset();
    if (mobileSearch) mobileSearch.value = "";
    if (desktopSearch) desktopSearch.value = "";
    syncFilterControls();
    closeDrawer();
    updateSections(window.location.pathname);
  });

  document.addEventListener("click", (event) => {
    if (!(event.target instanceof Element)) return;
    const toggle = event.target.closest("[data-actions-toggle]");
    if (toggle) {
      const menu = get(toggle.getAttribute("data-actions-toggle"));
      if (!menu) return;
      const shouldOpen = menu.hidden;
      closeActionMenus(menu);
      menu.hidden = !shouldOpen;
      toggle.setAttribute("aria-expanded", String(shouldOpen));
      return;
    }

    if (!event.target.closest(".loan-actions-menu")) closeActionMenus();

    const paginationLink = event.target.closest(".pagination-container a, .mobile-pagination a");
    if (paginationLink) {
      event.preventDefault();
      updateSections(paginationLink.href);
      document.querySelector(".portfolio-explorer")?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  });

  document.addEventListener("keydown", (event) => {
    if (drawer && !drawer.hidden && event.key === "Tab") {
      const focusable = drawer.querySelectorAll(
        'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled])',
      );
      const first = focusable[0];
      const last = focusable[focusable.length - 1];

      if (first && last) {
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first.focus();
        }
      }
    }

    if (event.key === "Escape") {
      if (drawer && !drawer.hidden) closeDrawer();
      closeActionMenus();
    }
  });

  window.addEventListener("popstate", () => window.location.reload());
  syncFilterControls();
});
