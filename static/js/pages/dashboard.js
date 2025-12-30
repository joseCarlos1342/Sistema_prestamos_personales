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

    // Function to update table content via AJAX
    async function updateTable(url) {
        // AbortController para timeout de 15 segundos
        const controller = new AbortController();
        const timeoutId = setTimeout(() => controller.abort(), 15000);

        try {
            // Show loading state
            if (tableSection) tableSection.style.opacity = '0.5';

            const response = await fetch(url, { signal: controller.signal });
            clearTimeout(timeoutId);

            if (!response.ok) throw new Error('Network response was not ok');

            const html = await response.text();
            const parser = new DOMParser();
            const doc = parser.parseFromString(html, 'text/html');

            // 1. Replace Table Content
            const newTableSection = doc.querySelector('.table-section');
            if (tableSection && newTableSection) {
                tableSection.innerHTML = newTableSection.innerHTML;
            }

            // 2. Replace Filter Actions (to show/hide Clear button)
            const currentActions = document.querySelector('.filter-actions-container');
            const newActions = doc.querySelector('.filter-actions-container');
            if (currentActions && newActions) {
                currentActions.innerHTML = newActions.innerHTML;
            }

            // Update URL without reload
            window.history.pushState({}, '', url);

            // Re-attach event listeners to new pagination links if they exist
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

            const url = `${window.location.pathname}?${cleanParams.toString()}`;
            updateTable(url);
        });
    }

    // Handle Pagination Clicks (Delegation not needed if we re-attach, but delegation is safer)
    function attachPaginationListeners() {
        const paginationLinks = document.querySelectorAll('.pagination-container a');
        paginationLinks.forEach(link => {
            link.addEventListener('click', function (e) {
                e.preventDefault();
                const url = this.getAttribute('href');
                updateTable(url);
                // Scroll to top of table on mobile for better UX
                if (window.innerWidth < 1024 && tableSection) {
                    tableSection.scrollIntoView({ behavior: 'smooth' });
                }
            });
        });
    }

    // Initial attachment
    attachPaginationListeners();

    // Handle Browser Back/Forward
    window.addEventListener('popstate', function () {
        // When user goes back, just reload to ensure correct state (simplest approach)
        window.location.reload();
    });
});
