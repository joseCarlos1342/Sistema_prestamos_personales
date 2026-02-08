// Sidebar Logic
document.addEventListener('DOMContentLoaded', () => {
    const toggleBtn = document.getElementById('sidebar-toggle');
    const sidebar = document.querySelector('.desktop-sidebar');
    const wrapper = document.querySelector('.app-wrapper');

    if (toggleBtn && sidebar && wrapper) {
        // Restaurar estado guardado del sidebar
        const isCollapsed = localStorage.getItem('sidebar-collapsed') === 'true';

        if (isCollapsed) {
            sidebar.classList.add('collapsed');
            wrapper.classList.add('sidebar-collapsed');
        } else {
            sidebar.classList.remove('collapsed');
            wrapper.classList.remove('sidebar-collapsed');
        }

        toggleBtn.addEventListener('click', () => {
            sidebar.classList.toggle('collapsed');
            wrapper.classList.toggle('sidebar-collapsed');
            localStorage.setItem('sidebar-collapsed', sidebar.classList.contains('collapsed'));
        });
    }
});

// Scroll Control
(function () {
    let pageIsReady = false;
    let scrollBlocked = false;
    const isMobile = window.matchMedia("(max-width: 768px)").matches;
    const hasAutofocus = document.querySelector("[autofocus]") !== null && !isMobile;

    if (hasAutofocus) {
        scrollBlocked = true;
        function preventScrolling(e) {
            if (scrollBlocked && !pageIsReady) {
                e.preventDefault();
                return false;
            }
        }
        document.addEventListener("scroll", preventScrolling, { passive: false });
        document.addEventListener("wheel", preventScrolling, { passive: false });
        document.addEventListener("touchmove", preventScrolling, { passive: false });
    }

    function releaseScroll() {
        pageIsReady = true;
        scrollBlocked = false;
        if (document.documentElement) {
            document.documentElement.classList.remove("loading");
            document.documentElement.classList.add("is-loaded");
        }
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", function () {
            setTimeout(releaseScroll, hasAutofocus ? 100 : 0);
        });
    } else {
        setTimeout(releaseScroll, hasAutofocus ? 100 : 0);
    }
})();

document.addEventListener("DOMContentLoaded", function () {
    const autofocusElements = document.querySelectorAll("[autofocus]");
    const isMobile = window.matchMedia("(max-width: 768px)").matches;

    if (autofocusElements.length > 0 && !isMobile) {
        setTimeout(() => {
            autofocusElements.forEach((element) => {
                try {
                    element.focus({ preventScroll: true });
                } catch (e) {
                    const scrollPos = { x: window.scrollX, y: window.scrollY };
                    element.focus();
                    window.scrollTo(scrollPos.x, scrollPos.y);
                }
            });
        }, 50);
    }

    const navLinksMobile = document.querySelector(".nav-links-mobile");
    const navExpandBtn = document.querySelector(".nav-expand-btn");
    const navLinksExpanded = document.querySelector(".nav-links-expanded");
    const currentPath = window.location.pathname;

    document.querySelectorAll(".nav-link").forEach((link, index) => {
        try {
            if (!link.href || link.href === '#' || link.href === '') return;
            const linkPath = new URL(link.href).pathname;
            if (linkPath === currentPath) {
                link.setAttribute("aria-current", "page");
                link.classList.add("active");
            }
        } catch (e) {
            console.warn('[UI] Error parsing nav link href:', e.message);
        }
        // Usar clase CSS en lugar de inline styles
        link.classList.add("nav-link-interactive");
        link.addEventListener("click", function (e) {
            if (link.href && link.href !== "#") {
                if (window.Loading) window.Loading.showNavigation();
                window.location.href = link.href;
            }
        });
        link.addEventListener("keydown", function (e) {
            if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                if (link.href && link.href !== "#") {
                    if (window.Loading) window.Loading.showNavigation();
                    window.location.href = link.href;
                }
            }
        });
    });

    if (navExpandBtn && navLinksExpanded) {
        // Usar clase CSS en lugar de inline styles
        navExpandBtn.classList.add("nav-link-interactive");

        navExpandBtn.addEventListener("click", function (e) {
            e.preventDefault();
            e.stopPropagation();
            const isExpanded = navExpandBtn.getAttribute("aria-expanded") === "true";
            navExpandBtn.setAttribute("aria-expanded", !isExpanded);
            navLinksExpanded.classList.toggle("expanded");
            const arrow = navExpandBtn.querySelector(".expand-arrow");
            if (arrow) arrow.style.transform = isExpanded ? "rotate(0deg)" : "rotate(180deg)";
        });

        navExpandBtn.addEventListener("keydown", function (e) {
            if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                navExpandBtn.click();
            }
        });
    }

    const navToggle = document.querySelector(".nav-more-trigger") || document.querySelector(".nav-toggle");
    const navBackdrop = document.querySelector(".nav-backdrop");
    const navClose = document.querySelector(".nav-links-mobile .nav-close");

    if (navToggle && navLinksMobile && navBackdrop) {
        function setBodyScrollLock(lock) {
            try {
                if (lock) {
                    const header = document.querySelector("header");
                    if (header) {
                        let headerHeight = Math.min(40, Math.max(30, header.offsetHeight));
                        document.documentElement.style.setProperty("--header-height", `${headerHeight}px`);
                    }
                    const scrollY = window.scrollY;
                    document.body.dataset.scrollY = scrollY;
                    document.body.classList.add("menu-open");
                    document.body.style.position = "fixed";
                    document.body.style.top = `-${scrollY}px`;
                    document.body.style.width = "100%";
                } else {
                    const scrollY = parseInt(document.body.dataset.scrollY || "0", 10);
                    document.body.classList.remove("menu-open");
                    document.body.style.removeProperty("position");
                    document.body.style.removeProperty("top");
                    document.body.style.removeProperty("width");
                    delete document.body.dataset.scrollY;
                    window.scrollTo(0, scrollY);
                }
            } catch (err) {
                // Error tolerado, pero loggeado para debugging
                console.warn('[UI] setBodyScrollLock error:', err.message);
            }
        }

        navToggle.addEventListener("click", function (e) {
            e.preventDefault();
            e.stopPropagation();
            const isExpanded = navToggle.getAttribute("aria-expanded") === "true";
            navToggle.setAttribute("aria-expanded", !isExpanded);
            navToggle.classList.toggle("active");
            navLinksMobile.classList.toggle("active");
            navBackdrop.classList.toggle("active");
            setBodyScrollLock(!isExpanded);

            if (!isExpanded) {
                navLinksMobile.style.display = "flex";
                const links = navLinksMobile.querySelectorAll(".nav-link");
                links.forEach((link, index) => {
                    link.style.animationDelay = `${(index + 1) * 0.05}s`;
                });
            } else {
                setTimeout(() => {
                    if (!navLinksMobile.classList.contains("active")) {
                        navLinksMobile.style.display = "none";
                    }
                }, 300);
            }
        });

        navLinksMobile.addEventListener("click", function (e) {
            if (e.target.classList.contains("nav-link")) {
                e.target.setAttribute("aria-current", "page");
                setTimeout(() => {
                    navToggle.classList.remove("active");
                    navLinksMobile.classList.remove("active");
                    navBackdrop.classList.remove("active");
                    navToggle.setAttribute("aria-expanded", "false");
                    setBodyScrollLock(false);
                }, 200);
            }
        });

        if (navClose) {
            navClose.addEventListener("click", function (e) {
                e.preventDefault();
                e.stopPropagation();
                navToggle.classList.remove("active");
                navLinksMobile.classList.remove("active");
                navBackdrop.classList.remove("active");
                navToggle.setAttribute("aria-expanded", "false");
                setBodyScrollLock(false);
                setTimeout(() => {
                    if (!navLinksMobile.classList.contains("active")) navLinksMobile.style.display = "none";
                }, 300);
            });
        }

        navBackdrop.addEventListener("click", function (e) {
            e.preventDefault();
            e.stopPropagation();
            navToggle.classList.remove("active");
            navLinksMobile.classList.remove("active");
            navBackdrop.classList.remove("active");
            navToggle.setAttribute("aria-expanded", "false");
            setBodyScrollLock(false);
        });

        document.addEventListener("keydown", function (e) {
            if (e.key === "Escape" && navToggle.classList.contains("active")) {
                navToggle.classList.remove("active");
                navLinksMobile.classList.remove("active");
                navBackdrop.classList.remove("active");
                navToggle.setAttribute("aria-expanded", "false");
                setBodyScrollLock(false);
            }
        });
    }

    const themeToggleButton = document.getElementById("theme-toggle-floating");
    const mobileThemeToggle = document.getElementById("mobile-theme-toggle");

    function initThemeSystem() {
        function updateThemeUI(theme) {
            const isDark = theme === 'dark';
            if (themeToggleButton) {
                themeToggleButton.setAttribute("data-theme", theme);
                const icon = themeToggleButton.querySelector(".theme-icon");
                if (icon) icon.textContent = isDark ? "☀️" : "🌙";
            }
            // Update modern mobile switch
            if (mobileThemeToggle) {
                mobileThemeToggle.setAttribute("aria-checked", isDark ? "true" : "false");
            }
        }

        function applyTheme(theme) {
            const root = document.documentElement;
            root.setAttribute("data-theme", theme);
            if (theme === "dark") root.classList.add("dark-theme");
            else root.classList.remove("dark-theme");
            localStorage.setItem("theme-preference", theme);
            updateThemeUI(theme);
        }

        function handleThemeToggle() {
            const currentTheme = document.documentElement.getAttribute("data-theme") || "light";
            const newTheme = currentTheme === "light" ? "dark" : "light";
            document.documentElement.classList.add("theme-changing");
            applyTheme(newTheme);
            setTimeout(() => {
                document.documentElement.classList.remove("theme-changing");
            }, 300);
        }

        const savedTheme = localStorage.getItem("theme-preference");
        const systemTheme = window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
        const initialTheme = savedTheme || systemTheme;

        updateThemeUI(initialTheme);
        if (!savedTheme && document.documentElement.getAttribute("data-theme") !== initialTheme) {
            applyTheme(initialTheme);
        }

        if (themeToggleButton) {
            themeToggleButton.addEventListener("click", (e) => {
                e.preventDefault();
                handleThemeToggle();
            });
        }
        // Modern mobile theme toggle (button style)
        if (mobileThemeToggle) {
            mobileThemeToggle.addEventListener("click", (e) => {
                e.preventDefault();
                handleThemeToggle();
            });
        }
    }

    initThemeSystem();
});

// Mobile Filter Logic
const toggleBtnFilter = document.querySelector(".filtros-toggle");
if (toggleBtnFilter) {
    toggleBtnFilter.addEventListener("click", function () {
        const isExpanded = toggleBtnFilter.getAttribute("aria-expanded") === "true";
        toggleBtnFilter.setAttribute("aria-expanded", !isExpanded);

        const filtroGrid = document.querySelector(".filtro-grid");
        const filtroForm = document.querySelector(".filtro-container .filtro-form") || document.querySelector(".filtro-form");

        if (filtroGrid) filtroGrid.classList.toggle("expanded");
        if (filtroForm) filtroForm.classList.toggle("expanded");

        // Actualizar texto del botón de forma segura (sin innerHTML)
        const toggleIcon = toggleBtnFilter.querySelector('.toggle-icon');
        if (!isExpanded) {
            if (toggleIcon) toggleIcon.textContent = '▲';
            // Actualizar texto sin el icono
            const textNode = toggleBtnFilter.firstChild;
            if (textNode && textNode.nodeType === Node.TEXT_NODE) {
                textNode.textContent = '🔍 Ocultar filtros ';
            }
        } else {
            if (toggleIcon) toggleIcon.textContent = '▼';
            const textNode = toggleBtnFilter.firstChild;
            if (textNode && textNode.nodeType === Node.TEXT_NODE) {
                textNode.textContent = '🔍 Filtros ';
            }
        }
    });
}

// Global Datepicker Initialization (Shadcn Style)
document.addEventListener("DOMContentLoaded", function () {
    const dateInputs = document.querySelectorAll(".datepicker-shadcn");
    if (dateInputs.length > 0 && typeof flatpickr !== 'undefined') {
        flatpickr(".datepicker-shadcn", {
            locale: "es",
            dateFormat: "Y-m-d",
            altInput: true,
            altFormat: "F j, Y",
            allowInput: true,
            monthSelectorType: 'dropdown',
            yearSelectorType: 'dropdown',
            animate: true,
            disableMobile: true,
            onReady: function (selectedDates, dateStr, instance) {
                instance.calendarContainer.classList.add("animate");
                
                // Add close button to calendar (mobile friendly)
                const closeBtn = document.createElement("button");
                closeBtn.type = "button";
                closeBtn.className = "flatpickr-close-btn";
                closeBtn.setAttribute("aria-label", "Cerrar calendario");
                closeBtn.innerHTML = '<span class="material-symbols-outlined">close</span>';
                closeBtn.addEventListener("click", function(e) {
                    e.preventDefault();
                    e.stopPropagation();
                    instance.close();
                });
                
                // Insert at top of calendar
                instance.calendarContainer.insertBefore(closeBtn, instance.calendarContainer.firstChild);
            }
        });
    }
});

