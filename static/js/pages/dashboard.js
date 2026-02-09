document.addEventListener("DOMContentLoaded", function () {
    const buscarInput = document.getElementById('buscar');
    // Solo enfocar en escritorio para evitar que se despliegue el teclado o haya saltos en móvil
    if (buscarInput && !buscarInput.value && window.matchMedia("(min-width: 769px)").matches) {
        buscarInput.focus({ preventScroll: true });
    }

    // Scroll horizontal en la tabla con la rueda del mouse (Solo Header)
    const tableHeader = document.querySelector('.tabla-contenedor thead');
    const tableContainer = document.querySelector('.tabla-contenedor');

    if (tableHeader && tableContainer) {
        tableHeader.addEventListener('wheel', (evt) => {
            if (evt.deltaY !== 0) {
                evt.preventDefault();
                tableContainer.scrollLeft += evt.deltaY;
            }
        });
    }

    // --- AJAX FILTERING ---
    const filterForm = document.getElementById('filtros-form');
    const tableSection = document.querySelector('.table-section');
    const mobileSection = document.querySelector('.mobile-loans-list');

    // Function to update table content via AJAX
    async function updateTable(url) {
        // AbortController para timeout de 15 segundos
        const controller = new AbortController();
        const timeoutId = setTimeout(() => controller.abort(), 15000);

        try {
            // Show loading state
            if (tableSection) tableSection.style.opacity = '0.5';
            if (mobileSection) mobileSection.style.opacity = '0.5';

            const response = await fetch(url, { signal: controller.signal });
            clearTimeout(timeoutId);

            if (!response.ok) throw new Error('Network response was not ok');

            const html = await response.text();
            const parser = new DOMParser();
            const doc = parser.parseFromString(html, 'text/html');

            // 1. Replace Table Content (Desktop)
            const newTableSection = doc.querySelector('.table-section');
            if (tableSection && newTableSection) {
                // nosemgrep: javascript.browser.security.improper-innerhtml
                tableSection.innerHTML = newTableSection.innerHTML;
            }

            // 2. Replace Mobile List Content
            const newMobileSection = doc.querySelector('.mobile-loans-list');
            const currentMobileSection = document.querySelector('.mobile-loans-list');
            
            // Mobile update debugging removed

            if (currentMobileSection && newMobileSection) {
                // nosemgrep: javascript.browser.security.improper-innerhtml
                currentMobileSection.innerHTML = newMobileSection.innerHTML;
                
                // Force container visibility
                currentMobileSection.style.opacity = '1';
                currentMobileSection.style.display = 'block'; // Ensure it's not hidden
                
                // Force immediate visibility of children to prevent "blank" state
                // This acts as a fallback if GSAP is missing or fails
                const newCards = currentMobileSection.querySelectorAll('.loan-mobile-card');
                newCards.forEach(card => {
                    card.style.opacity = '1';
                    card.style.visibility = 'visible';
                });

                // Re-trigger premium animations if available
                if (window.GSAPPremium && typeof window.GSAPPremium.animateMobileCards === 'function') {
                    // Slight delay to allow DOM paint, then animate
                    setTimeout(() => {
                        window.GSAPPremium.animateMobileCards();
                    }, 50);
                }
            } else {
                console.error('Mobile Search Error: Could not find sections to update', {
                    new: newMobileSection,
                    current: currentMobileSection
                });
            }

            // 3. Replace Filter Actions (to show/hide Clear button)
            const currentActions = document.querySelector('.filter-actions-container');
            const newActions = doc.querySelector('.filter-actions-container');
            if (currentActions && newActions) {
                // nosemgrep: javascript.browser.security.improper-innerhtml
                currentActions.innerHTML = newActions.innerHTML;
            }

            // Update URL without reload
            window.history.pushState({}, '', url);

            // Re-attach event listeners
            attachPaginationListeners();

        } catch (error) {
            clearTimeout(timeoutId);
            if (error.name === 'AbortError') {
                console.warn('Request timeout - redirecting to page');
            } else {
                console.error('Error fetching data:', error);
            }
            // Fallback: Reload page if AJAX fails or times out
            window.location.href = url;
        } finally {
            // Restore opacity
            if (tableSection) tableSection.style.opacity = '1';
            if (mobileSection) mobileSection.style.opacity = '1';
        }
    }

    // Handle Form Submit
    if (filterForm) {
        filterForm.addEventListener('submit', function (e) {
            e.preventDefault();
            const formData = new FormData(filterForm);
            const params = new URLSearchParams(formData);

            // Filter out empty params to keep URL clean
            const cleanParams = new URLSearchParams();
            for (const [key, value] of params.entries()) {
                if (value) cleanParams.append(key, value);
            }

            const url = `${window.location.origin}${window.location.pathname}?${cleanParams.toString()}`;
            updateTable(url);
        });
    }

    // --- SEARCH & FILTER SYNC (Redesigned) ---
    // --- SEARCH & FILTER SYNC (Redesigned) ---
    // Helper to get fresh elements (handles DOM replacements)
    const getElements = () => ({
        mobileSearch: document.getElementById('mobile-search-input'),
        desktopSearch: document.getElementById('buscar'),
        filterForm: document.getElementById('filtros-form')
    });

    // 1. Search Debounce (Both Mobile AND Desktop)
    let debounceTimer;
    
    function handleSearchInput(e, isMobile) {
        const val = e.target.value;
        const els = getElements();
        
        // Sync values
        if (isMobile && els.desktopSearch) {
            els.desktopSearch.value = val;
        } else if (!isMobile && els.mobileSearch) {
            els.mobileSearch.value = val;
        }

        clearTimeout(debounceTimer);
        debounceTimer = setTimeout(() => {
            triggerFilterUpdate();
        }, 400);
    }

    // Attach listener to BODY to handle replaced elements (event delegation)
    document.body.addEventListener('input', (e) => {
        if (e.target.id === 'mobile-search-input') {
            handleSearchInput(e, true);
        } else if (e.target.id === 'buscar') {
            handleSearchInput(e, false);
        }
    });

    // 2. Mobile Drawer Controls (Auto-Filter)
    const mobileControls = {
        'mobile-filtro': 'filtro',
        'mobile-frecuencia': 'frecuencia',
        'mobile-fecha-inicio': 'fecha_inicio',
        'mobile-fecha-fin': 'fecha_fin'
    };

    Object.keys(mobileControls).forEach(mobileId => {
        const mobileEl = document.getElementById(mobileId);
        if (mobileEl) {
            mobileEl.addEventListener('change', () => {
                const targetName = mobileControls[mobileId];
                // Find desktop input by name
                const desktopEl = filterForm.querySelector(`[name="${targetName}"]`);
                if (desktopEl) {
                    desktopEl.value = mobileEl.value;
                    triggerFilterUpdate();
                }
            });
        }
    });

    // 3. Desktop Controls (Auto-Filter) - Estado, Frecuencia, Fechas
    const desktopControls = ['filtro', 'frecuencia', 'fecha_inicio', 'fecha_fin'];
    
    desktopControls.forEach(name => {
        const el = filterForm?.querySelector(`[name="${name}"]`);
        if (el) {
            el.addEventListener('change', () => {
                // Sync to mobile if exists
                const mobileId = Object.keys(mobileControls).find(k => mobileControls[k] === name);
                if (mobileId) {
                    const mobileEl = document.getElementById(mobileId);
                    if (mobileEl) mobileEl.value = el.value;
                }
                triggerFilterUpdate();
            });
        }
    });

    // Helper to submit the desktop form via AJAX
    function triggerFilterUpdate() {
        const formData = new FormData(filterForm);
        const params = new URLSearchParams(formData);
        const cleanParams = new URLSearchParams();
        for (const [key, value] of params.entries()) {
            if (value) cleanParams.append(key, value);
        }
        const url = `${window.location.origin}${window.location.pathname}?${cleanParams.toString()}`;
        updateTable(url);
    }

    // 3. Drawer Toggle Logic
    const drawerToggle = document.getElementById('mobile-filter-toggle');
    const drawer = document.getElementById('mobile-filters-drawer');
    const drawerCloseBtn = document.querySelector('.drawer-close');

    // Debug log removed

    // Move drawer to body to ensure fixed positioning works correctly (avoids transform contexts)
    if (drawer && drawer.parentNode !== document.body) {
        // Moving drawer to body root
        document.body.appendChild(drawer);
    }

    function closeDrawer() {
        // Closing Drawer
        if (drawer) {
            drawer.style.display = 'none';
            document.body.classList.remove('no-scroll');
        }
    }

    function openDrawer() {
        // Opening Drawer
        if (drawer) {
            drawer.style.display = 'flex'; // Use flex for centering overlay
            document.body.classList.add('no-scroll');
        }
    }

    if (drawerToggle && drawer) {
        drawerToggle.addEventListener('click', openDrawer);

        // Close on backdrop click
        drawer.addEventListener('click', (e) => {
            if (e.target === drawer) {
                closeDrawer();
            }
        });

        // Close button listener
        if (drawerCloseBtn) {
            drawerCloseBtn.onclick = closeDrawer; // Override existing onclick attribute
        }
    }

    // 4. Clear Filters
    const clearBtn = document.getElementById('mobile-clear-filters');
    if (clearBtn) {
        clearBtn.addEventListener('click', () => {
            // Reset mobile inputs
            document.querySelectorAll('.mobile-control').forEach(el => el.value = '');
            if (mobileSearchInput) mobileSearchInput.value = '';

            // Reset desktop inputs
            if (filterForm) filterForm.reset();

            // Create default URL (no params)
            const url = window.location.pathname;
            updateTable(url);

            closeDrawer();
        });
    }

    // Desktop Toggle (Legacy support if needed)
    const toggleBtns = document.querySelectorAll('.filtros-toggle.desktop-only-view');
    toggleBtns.forEach(btn => {
        btn.addEventListener('click', function () {
            const isExpanded = this.getAttribute('aria-expanded') === 'true';
            this.setAttribute('aria-expanded', !isExpanded);
            filterForm.classList.toggle('expanded');
        });
    });

    // Handle Pagination Clicks
    function attachPaginationListeners() {
        const paginationLinks = document.querySelectorAll('.pagination-container a, .mobile-pagination a');
        paginationLinks.forEach(link => {
            link.addEventListener('click', function (e) {
                e.preventDefault();
                const url = this.getAttribute('href');
                updateTable(url);
                // Scroll to top of results on mobile
                if (window.innerWidth < 1024) {
                    const scrollTarget = filterForm || tableSection;
                    if (scrollTarget) scrollTarget.scrollIntoView({ behavior: 'smooth' });
                }
            });
        });
    }

    // Initial attachment
    attachPaginationListeners();

    // Handle Browser Back/Forward
    window.addEventListener('popstate', function () {
        window.location.reload();
    });
});

// Mobile Action Menu Toggles (Global)
function toggleLoanActions(loanId) {
    const actionsMenu = document.getElementById(`actions-${loanId}`);
    if (!actionsMenu) return;

    // Close all other menus
    document.querySelectorAll('.loan-mobile-actions-menu').forEach(menu => {
        if (menu.id !== `actions-${loanId}`) {
            menu.classList.remove('show');
        }
    });

    const isShowing = actionsMenu.classList.contains('show');
    actionsMenu.classList.toggle('show');

    // Close menu on click outside
    if (!isShowing) {
        const closeMenu = (e) => {
            if (!actionsMenu.contains(e.target) && !e.target.closest('.loan-mobile-more-btn')) {
                actionsMenu.classList.remove('show');
                document.removeEventListener('click', closeMenu);
            }
        };
        setTimeout(() => document.addEventListener('click', closeMenu), 10);
    }
}

